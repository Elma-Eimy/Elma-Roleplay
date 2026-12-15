---
name: docs-maintenance
description: >-
  Use when updating project READMEs, syncing feature/architecture/API docs,
  closing out docs/plans or docs/testing history, updating changelogs, or
  auditing repository documentation consistency.
---

# Documentation Maintenance Guide

Follow these rules when updating repository documentation to keep responsibilities clear, prevent README bloat, and preserve cross-document links and anchors.

## 1. Document Roles and Anti-Bloat Rules

1. **Root [README.md](../../../README.md)**: Human-facing overview covering product features, architecture, directory layout, and quick setup. **Don't** put agent instructions at the top or pile up internal implementation notes.
2. **Component READMEs** ([app-backend/README.md](../../../app-backend/README.md), [app-frontend/README.md](../../../app-frontend/README.md)): Cover environment setup, configuration, run/build commands, and high-level capabilities. **Never** prepend or append ad-hoc patch/progress memos at the top or bottom.
3. **Single source of truth** (keep one authoritative doc per rule and link from elsewhere):
   - Module boundaries & call chains → `docs/architecture/`
   - Current product behaviour & business rules → `docs/features/`
   - HTTP contracts → [API_TABLE.md](../../../API_TABLE.md) + `docs/api/` (see [API maintenance guide](../../../docs/api/README.md))
   - Code/test lookup for contributors → [AGENT_ONBOARDING.md](../../../docs/guides/AGENT_ONBOARDING.md)
   - `docs/local/` holds git-ignored personal notes and local test dumps; **never** cite it as an authoritative contract.

## 2. Closing Out Plans and Test Reports

1. `docs/plans/` is only for unfinished work. Once a plan, refactor, or incident fix ships or gets superseded, add a clear status/archive banner at the top pointing to the live `features/`, `architecture/`, or `api/` docs.
2. `docs/testing/` preserves point-in-time test versions, numbers, and original failures; **don't** rewrite past failures into passes. Add dated follow-up notes and keep "verified evidence" vs. "remaining gaps" up to date in the index.
3. Whenever adding, renaming, or moving tracked docs, update [docs/README.md](../../../docs/README.md) and every relative link across the repository.

## 3. Changelog Rules

1. Add a dated entry (`## YYYY-MM-DD`) in reverse chronological order to `docs/changelog/YYYY-MM.md` with 1–2 concise bullets per logical change (create a new monthly file at month boundaries and update the archive list).
2. Add a matching one-line summary at the top of [CHANGELOG.md](../../../CHANGELOG.md) and **cap the recent table at 10 rows** by dropping the oldest row (full history stays in monthly files).

## 4. Anchor Protection and Verification

1. Before editing or renaming headings, search for `#anchor` references across tracked Markdown files (`tools/check_docs.py` checks file paths and case, not heading anchors). Preserve these heavily referenced Chinese anchors verbatim:
   - `app-backend/README.md#快速开始`
   - `app-frontend/README.md#快速开始`, `app-frontend/README.md#聊天背景`
   - `docs/architecture/BACKEND.md#后台任务`, `#日志与诊断`, `#会话类型隔离与迁移`
   - `docs/architecture/FRONTEND.md#流式聊天与会话隔离`
   - `docs/architecture/GROUP_CHAT.md#代码组织与维护入口`, `#业务调度与旧协议兼容`
   - `docs/features/CHARACTER_CARDS.md#charx-首版`, `#原文与中文阅读版本`
   - `docs/api/MEMORY_API.md#可预览的存量记忆整理`, `docs/api/GROUP_SESSIONS.md#成员记忆浏览`, `#成员角色状态修正`
2. Verify that config defaults, `SettingsUpdate` dynamic keys, directory trees, file paths, and test commands match the live codebase.
3. Stage new Markdown files (at least with `git add -N`) and run `python tools/check_docs.py` from the repo root (`0` errors required).
4. Whenever `API_TABLE.md` or `docs/api/*.md` changes, also run `.\venv\Scripts\python.exe -m tests --group api --pattern test_api_documentation.py` inside `app-backend/`.
