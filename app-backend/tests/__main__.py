"""Run automatic regressions in an isolated backend copy: python -m tests."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import fnmatch
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


GROUPS = (
    "api", "conversation", "conversation/group", "conversation/prompting",
    "core", "infrastructure", "lorebook", "memory", "parsing", "tts",
)

SQLITE_TEST_HOOK = (
    "from sqlalchemy import event as _sqla_event; "
    "from sqlalchemy.engine import Engine as _SqlaEngine\n"
    "@_sqla_event.listens_for(_SqlaEngine, 'connect')\n"
    "def _apply_test_sqlite_pragmas(dbapi_conn, _):\n"
    "    if dbapi_conn.__class__.__module__.startswith('sqlite3'):\n"
    "        cur = dbapi_conn.cursor()\n"
    "        cur.execute('PRAGMA synchronous=OFF')\n"
    "        cur.execute('PRAGMA temp_store=MEMORY')\n"
    "        cur.close()\n"
)


def _discover_module_files(workspace: Path, start: str, pattern: str) -> list[tuple[str, int]]:
    root = workspace / start
    if not root.is_dir():
        return []
    found = []
    for current_dir, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            name for name in dirnames
            if name not in ("__pycache__", "manual") and (Path(current_dir) / name / "__init__.py").is_file()
        )
        dir_path = Path(current_dir)
        if not (dir_path / "__init__.py").is_file():
            continue
        rel_pkg = ".".join(dir_path.relative_to(workspace).parts)
        for filename in sorted(filenames):
            if filename.endswith(".py") and fnmatch.fnmatch(filename, pattern):
                module_path = dir_path / filename
                found.append((f"{rel_pkg}.{filename[:-3]}", module_path.stat().st_size))
    return found


def _shard_modules(modules: list[tuple[str, int]], workers: int) -> list[list[str]]:
    buckets: list[tuple[int, list[str]]] = [(0, []) for _ in range(workers)]
    for module_name, size in sorted(modules, key=lambda item: (-item[1], item[0])):
        idx = min(range(workers), key=lambda i: (buckets[i][0], len(buckets[i][1]), i))
        total_size, names = buckets[idx]
        buckets[idx] = (total_size + size, [*names, module_name])
    return [names for _, names in buckets if names]


def _run_worker(index: int, shard_modules: list[str], base_workspace: Path, worker_root: Path, env: dict) -> dict:
    worker_dir = worker_root / f"worker-{index}"
    shutil.copytree(base_workspace, worker_dir)
    result_path = worker_dir / "_worker_result.json"
    worker_script = (
        SQLITE_TEST_HOOK
        + "import io, json, sys, time, unittest\n"
        + "from pathlib import Path\n"
        + "modules = json.loads(sys.argv[1])\n"
        + "result_path = Path(sys.argv[2])\n"
        + "started = time.perf_counter()\n"
        + "suite = unittest.defaultTestLoader.loadTestsFromNames(modules)\n"
        + "buf = io.StringIO()\n"
        + "result = unittest.TextTestRunner(stream=buf, verbosity=2).run(suite)\n"
        + "elapsed = time.perf_counter() - started\n"
        + "payload = {'tests_run': result.testsRun, 'successful': result.wasSuccessful(), "
        + "'elapsed': elapsed, 'output': buf.getvalue()}\n"
        + "result_path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')\n"
        + "sys.exit(0 if result.wasSuccessful() else 1)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", worker_script, json.dumps(shard_modules), str(result_path)],
        cwd=worker_dir,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result_path.is_file():
        data = json.loads(result_path.read_text(encoding="utf-8"))
    else:
        data = {"tests_run": 0, "successful": False, "elapsed": 0.0, "output": ""}
    if proc.returncode != 0:
        data["successful"] = False
    data["index"] = index
    data["returncode"] = proc.returncode
    data["stderr"] = proc.stderr
    data["stdout"] = proc.stdout
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=GROUPS, help="Run one test domain or subgroup")
    parser.add_argument("--pattern", default="test_*.py", help="unittest filename pattern")
    parser.add_argument("-j", "--jobs", type=int, default=None, help="Parallel worker processes (default: auto)")
    args = parser.parse_args()
    if args.jobs is not None and args.jobs < 1:
        parser.error("--jobs must be >= 1")
    backend = Path(__file__).resolve().parents[1]
    env = dict(
        os.environ,
        CHAT_API_KEY="test-key",
        EMBEDDING_API_KEY="test-key",
        MIMO_API_KEY="test-key",
        ACCESS_API_KEY="",
        PYTHONIOENCODING="utf-8",
        ANONYMIZED_TELEMETRY="False",
    )
    with tempfile.TemporaryDirectory(prefix="ai-roleplay-tests-") as temporary:
        root = Path(temporary)
        workspace = root / "base"
        workspace.mkdir()
        for name in ("application", "core", "routers", "services", "scripts", "alembic", "tests"):
            shutil.copytree(
                backend / name,
                workspace / name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "manual"),
            )
        for name in ("main.py", "schemas.py", "alembic.ini"):
            shutil.copy2(backend / name, workspace / name)
        # 仅复制接口索引和固定领域契约，不带入 docs/local 或运行数据。
        from scripts.api_documentation import DOMAIN_DOCUMENTS
        docs = workspace / "project_docs"
        (docs / "docs" / "api").mkdir(parents=True)
        shutil.copy2(backend.parent / "API_TABLE.md", docs / "API_TABLE.md")
        for name in DOMAIN_DOCUMENTS:
            shutil.copy2(backend.parent / "docs" / "api" / name, docs / "docs" / "api" / name)
        config = {
            "llm": {
                "chat_base_url": "https://example.invalid/v1",
                "embedding_base_url": "https://example.invalid/v1",
            },
            "app": {"sqlite_db_path": "data/test.db", "chroma_db_path": "data/chroma", "group_turn_planning": False},
            "tts": {"cache_dir": "data/audio"},
        }
        # JSON is valid YAML. Do not copy the developer's config, secrets or data.
        (workspace / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
        (workspace / "data").mkdir()
        avatars = workspace / "assets" / "avatars"
        avatars.mkdir(parents=True)
        (avatars / "fixture.txt").write_text("test avatar", encoding="utf-8")
        migration_script = (
            SQLITE_TEST_HOOK
            + "from alembic.config import CommandLine\n"
            + "CommandLine().main(argv=['upgrade', 'head'])\n"
        )
        migration = subprocess.run(
            [sys.executable, "-c", migration_script],
            cwd=workspace,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if migration.returncode:
            print(migration.stdout + migration.stderr, file=sys.stderr)
            return migration.returncode

        start = "tests" if args.group is None else "tests/" + args.group
        modules = _discover_module_files(workspace, start, args.pattern)
        if not modules:
            print("No automatic tests matched the selection.", file=sys.stderr)
            return 1

        workers = args.jobs if args.jobs is not None else (min(4, os.cpu_count() or 1) if len(modules) >= 4 else 1)
        workers = min(workers, len(modules))

        if workers <= 1:
            # Detect empty selections so a misspelled filename cannot appear to pass.
            bootstrap = (
                SQLITE_TEST_HOOK
                + "import sys, unittest\n"
                + "suite = unittest.defaultTestLoader.discover(sys.argv[1], pattern=sys.argv[2], top_level_dir='.')\n"
                + "count = suite.countTestCases()\n"
                + "sys.exit('No automatic tests matched the selection.') if not count else None\n"
                + "result = unittest.TextTestRunner(verbosity=2).run(suite)\n"
                + "sys.exit(0 if count and result.wasSuccessful() else 1)\n"
            )
            return subprocess.run(
                [sys.executable, "-c", bootstrap, start, args.pattern],
                cwd=workspace,
                env=env,
            ).returncode

        shards = _shard_modules(modules, workers)
        started = time.perf_counter()
        results = []
        with ThreadPoolExecutor(max_workers=len(shards)) as pool:
            futures = [
                pool.submit(_run_worker, idx + 1, shard, workspace, root, env)
                for idx, shard in enumerate(shards)
            ]
            for future in as_completed(futures):
                data = future.result()
                results.append(data)
                status = "OK" if data["successful"] else "FAILED"
                print(
                    f"[worker {data['index']}/{len(shards)}] {data['tests_run']} tests "
                    f"in {data['elapsed']:.2f}s: {status}",
                    flush=True,
                )

        total_elapsed = time.perf_counter() - started
        total_tests = sum(item["tests_run"] for item in results)
        failed = [item for item in sorted(results, key=lambda row: row["index"]) if not item["successful"]]
        for item in failed:
            print(f"\n=== Worker {item['index']} Output (exit={item['returncode']}) ===", file=sys.stderr)
            if item["output"]:
                print(item["output"], file=sys.stderr)
            if item["stdout"]:
                print(item["stdout"], file=sys.stderr)
            if item["stderr"]:
                print(item["stderr"], file=sys.stderr)
        print(
            f"\nRan {total_tests} tests in {total_elapsed:.3f}s ({len(shards)} workers)\n"
            f"{'OK' if not failed else 'FAILED'}",
            flush=True,
        )
        return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
