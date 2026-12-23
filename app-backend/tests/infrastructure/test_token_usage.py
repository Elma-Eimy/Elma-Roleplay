"""验证 Token 与 Prompt Caching 采集、流式降级兼容、异常隔离与聚合统计。"""

from datetime import datetime, timedelta
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import core.database as database
from core.models import Base, Character, LlmUsageLog, Session
from services.infrastructure.llm_provider import OpenAICompatibleProvider
from services.infrastructure.token_usage import (
    extract_usage,
    record_llm_usage,
    usage_context,
)
from services.infrastructure.usage_dashboard_service import get_token_usage_dashboard


class FakeBadRequestError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class TokenUsageTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

    def test_extract_usage_supports_multiple_provider_shapes_and_clamps_cache(self):
        openai_style = SimpleNamespace(
            usage=SimpleNamespace(
                prompt_tokens=1000,
                completion_tokens=200,
                total_tokens=1200,
                prompt_tokens_details=SimpleNamespace(cached_tokens=750),
                completion_tokens_details=SimpleNamespace(reasoning_tokens=80),
            )
        )
        self.assertEqual(
            {
                "prompt_tokens": 1000,
                "cached_tokens": 750,
                "completion_tokens": 200,
                "reasoning_tokens": 80,
                "total_tokens": 1200,
            },
            extract_usage(openai_style),
        )

        deepseek_style = {
            "usage": {
                "prompt_tokens": 500,
                "completion_tokens": 120,
                "prompt_cache_hit_tokens": 410,
            }
        }
        self.assertEqual(
            {
                "prompt_tokens": 500,
                "cached_tokens": 410,
                "completion_tokens": 120,
                "reasoning_tokens": 0,
                "total_tokens": 620,
            },
            extract_usage(deepseek_style),
        )

        anthropic_native = {
            "usage": {
                "input_tokens": 300,
                "output_tokens": 50,
                "cache_read_input_tokens": 999,
            }
        }
        self.assertEqual(
            {
                "prompt_tokens": 1299,
                "cached_tokens": 999,
                "completion_tokens": 50,
                "reasoning_tokens": 0,
                "total_tokens": 1349,
            },
            extract_usage(anthropic_native),
        )
        anthropic_native["usage"]["cache_creation_input_tokens"] = 101
        self.assertEqual(1450, extract_usage(anthropic_native)["total_tokens"])
        anthropic_native["usage"]["prompt_tokens"] = 1400
        self.assertEqual(1450, extract_usage(anthropic_native)["total_tokens"])
        self.assertIsNone(extract_usage(SimpleNamespace(usage=None)))

    def test_record_failure_is_isolated_and_never_raises(self):
        def broken_factory():
            raise RuntimeError("db down")

        ok = record_llm_usage(
            model="demo",
            usage={"prompt_tokens": 10, "cached_tokens": 0, "completion_tokens": 5, "reasoning_tokens": 0, "total_tokens": 15},
            session_factory=broken_factory,
        )
        self.assertFalse(ok)

    def test_all_time_range_includes_old_calls_but_bounds_trend_and_recent(self):
        now = datetime(2026, 12, 17, 10)
        with self.SessionLocal() as db:
            for i in range(20):
                db.add(LlmUsageLog(
                    created_at=datetime(2025, 1, 1, 15, 59, 59, 999999) if not i else now,
                    model="test", task_type="chat", total_tokens=i + 1,
                ))
            db.commit()
            data = get_token_usage_dashboard(db, days=0, tz_offset_minutes=480, now_utc=now)
            self.assertEqual("2025-01-01", data["range"]["start_date"])
            self.assertEqual(365, len(data["daily_trend"]))
            self.assertEqual(2, data["summary"]["active_days"])
            self.assertEqual(210, data["summary"]["total_tokens"])
            self.assertEqual(209, data["daily_trend"][-1]["total_tokens"])
            self.assertEqual(list(range(20, 5, -1)), [row["total_tokens"] for row in data["recent_calls"]])

    def test_sync_provider_records_usage_with_context(self):
        provider = OpenAICompatibleProvider()
        fake_response = SimpleNamespace(
            usage=SimpleNamespace(
                prompt_tokens=800,
                completion_tokens=150,
                total_tokens=950,
                prompt_tokens_details=SimpleNamespace(cached_tokens=600),
            ),
            choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))],
        )
        sync_client = MagicMock()
        sync_client.chat.completions.create.return_value = fake_response
        provider._sync_client = sync_client

        with patch.object(database, "SessionLocal", self.SessionLocal):
            with usage_context("memory", 12):
                res = provider.generate(model="deepseek-chat", messages=[{"role": "user", "content": "hi"}])
        self.assertIs(res, fake_response)

        with self.SessionLocal() as db:
            rows = db.query(LlmUsageLog).all()
            self.assertEqual(1, len(rows))
            self.assertEqual("memory", rows[0].task_type)
            self.assertEqual(12, rows[0].session_id)
            self.assertEqual("deepseek-chat", rows[0].model)
            self.assertEqual(800, rows[0].prompt_tokens)
            self.assertEqual(600, rows[0].cached_tokens)
            self.assertEqual(150, rows[0].completion_tokens)
            self.assertEqual("reported", rows[0].usage_source)

            dash = get_token_usage_dashboard(db, days=1, tz_offset_minutes=0, now_utc=datetime.utcnow())
            self.assertEqual(1, dash["summary"]["total_calls"])
            self.assertEqual("memory", dash["recent_calls"][0]["task_type"])

    def test_dashboard_aggregation_timezones_filters_and_deleted_session(self):
        now = datetime(2026, 12, 16, 10, 0, 0)  # UTC 10:00 -> UTC+8 18:00
        with self.SessionLocal() as db:
            char = Character(id=1, name="Luna", description="desc", first_mes="hi")
            sess = Session(id=5, title="雨夜长谈", kind="single")
            db.add_all([char, sess])
            db.flush()

            db.add_all(
                [
                    # 2026-12-16 UTC 17:00? No, 2026-12-15 20:00 UTC -> UTC+8 2026-12-16 04:00 (今日)
                    LlmUsageLog(
                        created_at=datetime(2026, 12, 15, 20, 0, 0),
                        task_type="chat",
                        model="gemini-2.5-pro",
                        session_id=5,
                        prompt_tokens=2000,
                        cached_tokens=1500,
                        completion_tokens=300,
                        reasoning_tokens=100,
                        total_tokens=2300,
                        latency_ms=1800,
                        is_stream=True,
                        usage_source="reported",
                    ),
                    # 已删除的故事会话 (session_id=999 不存在) -> 账本保留，session_title 为 None
                    LlmUsageLog(
                        created_at=datetime(2026, 12, 14, 10, 0, 0),
                        task_type="memory",
                        model="deepseek-chat",
                        session_id=999,
                        prompt_tokens=1000,
                        cached_tokens=200,
                        completion_tokens=100,
                        reasoning_tokens=0,
                        total_tokens=1100,
                        latency_ms=900,
                        is_stream=False,
                        usage_source="reported",
                    ),
                    # 上一个 7 天周期内的记录 (10 天前)
                    LlmUsageLog(
                        created_at=datetime(2026, 12, 6, 8, 0, 0),
                        task_type="chat",
                        model="gemini-2.5-pro",
                        session_id=5,
                        prompt_tokens=1000,
                        cached_tokens=400,
                        completion_tokens=200,
                        reasoning_tokens=0,
                        total_tokens=1200,
                        latency_ms=1200,
                        is_stream=True,
                        usage_source="reported",
                    ),
                    # 无 usage 返回记录
                    LlmUsageLog(
                        created_at=datetime(2026, 12, 16, 9, 0, 0),
                        task_type="translation",
                        model="gemini-2.5-flash",
                        session_id=None,
                        prompt_tokens=0,
                        cached_tokens=0,
                        completion_tokens=0,
                        reasoning_tokens=0,
                        total_tokens=0,
                        latency_ms=None,
                        is_stream=False,
                        usage_source="unavailable",
                    ),
                ]
            )
            db.commit()

            data = get_token_usage_dashboard(db, days=7, tz_offset_minutes=480, now_utc=now)
            self.assertEqual("2026-12-10", data["range"]["start_date"])
            self.assertEqual("2026-12-16", data["range"]["end_date"])
            self.assertEqual(7, len(data["daily_trend"]))
            self.assertEqual(3, data["summary"]["total_calls"])
            self.assertEqual(2, data["summary"]["reported_calls"])
            self.assertEqual(3400, data["summary"]["total_tokens"])
            self.assertEqual(1700, data["summary"]["cached_tokens"])
            self.assertEqual(round(1700 / 3000, 4), data["summary"]["cache_hit_rate"])
            self.assertEqual(1350, data["summary"]["avg_latency_ms"])
            self.assertEqual(2, data["summary"]["active_days"])
            self.assertEqual("2026-12-16", data["summary"]["peak_day"]["date"])

            # 2026-12-15 20:00 UTC 在 UTC+8 归入 2026-12-16
            dec16 = data["daily_trend"][-1]
            self.assertEqual("2026-12-16", dec16["date"])
            self.assertEqual(2, dec16["calls"])
            self.assertEqual(2300, dec16["total_tokens"])

            self.assertEqual(1, data["previous_summary"]["total_calls"])
            self.assertEqual(1200, data["previous_summary"]["total_tokens"])

            # 按任务筛选
            filtered = get_token_usage_dashboard(db, days=0, tz_offset_minutes=480, task_type="memory", now_utc=now)
            self.assertIsNone(filtered["previous_summary"])
            self.assertEqual(1, filtered["summary"]["total_calls"])
            self.assertEqual(999, filtered["recent_calls"][0]["session_id"])
            self.assertIsNone(filtered["recent_calls"][0]["session_title"])

            # 空库查询
            empty = get_token_usage_dashboard(db, days=7, tz_offset_minutes=0, model="nonexistent", now_utc=now)
            self.assertEqual(0, empty["summary"]["total_calls"])
            self.assertIsNone(empty["summary"]["peak_day"])
            self.assertEqual(7, len(empty["daily_trend"]))
            self.assertIsNone(empty["range"]["earliest_date"])
            self.assertEqual("2026-12-16", empty["range"]["today"])

            # 游标 end_date 历史窗口查询与元数据校验
            from datetime import date
            self.assertEqual("2026-12-06", data["range"]["earliest_date"])
            self.assertEqual("2026-12-16", data["range"]["today"])

            hist = get_token_usage_dashboard(
                db, days=7, tz_offset_minutes=480, end_date=date(2026, 12, 9), now_utc=now
            )
            self.assertEqual("2026-12-03", hist["range"]["start_date"])
            self.assertEqual("2026-12-09", hist["range"]["end_date"])
            self.assertEqual("2026-12-06", hist["range"]["earliest_date"])
            self.assertEqual("2026-12-16", hist["range"]["today"])
            self.assertEqual(1, hist["summary"]["total_calls"])
            self.assertEqual(1200, hist["summary"]["total_tokens"])
            self.assertEqual(0, hist["previous_summary"]["total_calls"])

            with self.assertRaises(ValueError):
                get_token_usage_dashboard(
                    db, days=7, tz_offset_minutes=480, end_date=date(2026, 12, 17), now_utc=now
                )


class AsyncTokenUsageTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

    async def test_stream_captures_usage_and_falls_back_when_stream_options_rejected(self):
        provider = OpenAICompatibleProvider()
        chunks = [
            SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="你好"))], usage=None),
            SimpleNamespace(
                choices=[],
                usage=SimpleNamespace(
                    prompt_tokens=1500,
                    completion_tokens=240,
                    total_tokens=1740,
                    prompt_tokens_details=SimpleNamespace(cached_tokens=1100),
                ),
            ),
        ]

        async def fake_stream():
            for item in chunks:
                yield item

        calls = []

        async def fake_create(**kwargs):
            calls.append(kwargs)
            if "stream_options" in kwargs:
                raise FakeBadRequestError("Extra inputs are not permitted: stream_options")
            return fake_stream()

        provider._async_client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=AsyncMock(side_effect=fake_create)))
        )

        with patch.object(database, "SessionLocal", self.SessionLocal):
            with usage_context("chat", 77):
                stream = await provider.generate_stream_async(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": "hi"}],
                )
            received = [item async for item in stream]

        self.assertEqual(2, len(received))
        self.assertEqual(2, len(calls))
        self.assertIn("stream_options", calls[0])
        self.assertNotIn("stream_options", calls[1])

        with self.SessionLocal() as db:
            rows = db.query(LlmUsageLog).all()
            self.assertEqual(1, len(rows))
            self.assertEqual("chat", rows[0].task_type)
            self.assertEqual(77, rows[0].session_id)
            self.assertTrue(rows[0].is_stream)
            self.assertEqual(1500, rows[0].prompt_tokens)
            self.assertEqual(1100, rows[0].cached_tokens)
            self.assertEqual(240, rows[0].completion_tokens)

    async def test_aborted_or_closed_stream_without_usage_does_not_write_dirty_row(self):
        provider = OpenAICompatibleProvider()

        async def failing_stream():
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="hi"))], usage=None)
            raise RuntimeError("network drop")

        async def cancellable_stream():
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="hi"))], usage=None)
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="there"))], usage=None)

        create_mock = AsyncMock(side_effect=[failing_stream(), cancellable_stream()])
        provider._async_client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create_mock))
        )

        with patch.object(database, "SessionLocal", self.SessionLocal):
            with usage_context("chat", 88):
                stream_fail = await provider.generate_stream_async(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": "hi"}],
                )
                with self.assertRaises(RuntimeError):
                    async for _ in stream_fail:
                        pass

                stream_early = await provider.generate_stream_async(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": "hi"}],
                )
                _ = await stream_early.__anext__()
                await stream_early.aclose()

        with self.SessionLocal() as db:
            self.assertEqual(0, db.query(LlmUsageLog).count())


if __name__ == "__main__":
    unittest.main()
