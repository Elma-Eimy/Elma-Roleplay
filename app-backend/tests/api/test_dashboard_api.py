"""验证 Token 账本 Dashboard HTTP 接口鉴权、聚合输出与参数校验。"""

from datetime import datetime
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from application.factory import create_app
from core.config import settings
from core.database import get_db
from core.models import Base, LlmUsageLog


class DashboardApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        app = create_app()

        def override_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        self.client = TestClient(app)

    def test_token_usage_endpoint_auth_aggregate_and_validation(self):
        with self.SessionLocal() as db:
            db.add(
                LlmUsageLog(
                    created_at=datetime.utcnow(),
                    task_type="chat",
                    model="demo-chat",
                    prompt_tokens=2000,
                    cached_tokens=1400,
                    completion_tokens=300,
                    reasoning_tokens=50,
                    total_tokens=2300,
                    latency_ms=1100,
                    is_stream=True,
                    usage_source="reported",
                )
            )
            db.commit()

        with patch.object(settings, "ACCESS_API_KEY", "secret-token"):
            denied = self.client.get("/utils/dashboard/token-usage")
            self.assertEqual(403, denied.status_code)

            ok = self.client.get(
                "/utils/dashboard/token-usage?days=7&tz_offset_minutes=480",
                headers={"X-API-Key": "secret-token"},
            )
            self.assertEqual(200, ok.status_code)
            body = ok.json()
            self.assertEqual(1, body["summary"]["total_calls"])
            self.assertEqual(2300, body["summary"]["total_tokens"])
            self.assertEqual(0.7, body["summary"]["cache_hit_rate"])
            self.assertEqual("chat", body["by_task"][0]["task_type"])
            self.assertEqual("demo-chat", body["by_model"][0]["model"])

            bad_days = self.client.get(
                "/utils/dashboard/token-usage?days=999",
                headers={"X-API-Key": "secret-token"},
            )
            self.assertEqual(400, bad_days.status_code)

            bad_task = self.client.get(
                "/utils/dashboard/token-usage?task_type=unknown_kind",
                headers={"X-API-Key": "secret-token"},
            )
            self.assertEqual(400, bad_task.status_code)

            from datetime import timedelta
            today_str = body["range"]["today"]
            self.assertEqual(today_str, body["range"]["earliest_date"])

            cursor_ok = self.client.get(
                f"/utils/dashboard/token-usage?days=7&tz_offset_minutes=480&end_date={today_str}",
                headers={"X-API-Key": "secret-token"},
            )
            self.assertEqual(200, cursor_ok.status_code)
            self.assertEqual(today_str, cursor_ok.json()["range"]["end_date"])
            self.assertEqual(today_str, cursor_ok.json()["range"]["earliest_date"])

            bad_end_fmt = self.client.get(
                "/utils/dashboard/token-usage?days=7&end_date=2026/12/20",
                headers={"X-API-Key": "secret-token"},
            )
            self.assertEqual(400, bad_end_fmt.status_code)
            for params in ("days=30&end_date=0001-01-01", "days=1&end_date=0001-01-02&tz_offset_minutes=480",
                           "days=7&end_date=20261201"):
                response = self.client.get("/utils/dashboard/token-usage?" + params,
                                           headers={"X-API-Key": "secret-token"})
                self.assertEqual(400, response.status_code, params)

            future_str = (datetime.fromisoformat(today_str).date() + timedelta(days=2)).isoformat()
            future_end = self.client.get(
                f"/utils/dashboard/token-usage?days=7&tz_offset_minutes=480&end_date={future_str}",
                headers={"X-API-Key": "secret-token"},
            )
            self.assertEqual(400, future_end.status_code)


if __name__ == "__main__":
    unittest.main()
