"""验证 llm_usage_logs 线性迁移建表、索引、读写与安全降级。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, inspect
import core.database as database


OLD = "f6a7b8c9d0e1"
HEAD = "a1b2c3d4e5f7"


class LlmUsageMigrationTests(unittest.TestCase):
    def test_upgrade_creates_table_indexes_and_downgrade_cleans_up(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = create_engine("sqlite:///" + (Path(directory) / "llm_usage.db").as_posix())

            @event.listens_for(engine, "connect")
            def enable_foreign_keys(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")

            config = Config()
            config.set_main_option("script_location", str(Path(__file__).resolve().parents[2] / "alembic"))
            try:
                with patch.object(database, "engine", engine):
                    command.upgrade(config, OLD)
                    self.assertNotIn("llm_usage_logs", inspect(engine).get_table_names())

                    command.upgrade(config, HEAD)
                    inspector = inspect(engine)
                    self.assertIn("llm_usage_logs", inspector.get_table_names())

                    cols = {col["name"] for col in inspector.get_columns("llm_usage_logs")}
                    self.assertTrue(
                        {
                            "id",
                            "created_at",
                            "task_type",
                            "model",
                            "session_id",
                            "prompt_tokens",
                            "cached_tokens",
                            "completion_tokens",
                            "reasoning_tokens",
                            "total_tokens",
                            "latency_ms",
                            "is_stream",
                            "usage_source",
                        }
                        <= cols
                    )
                    indexes = {idx["name"] for idx in inspector.get_indexes("llm_usage_logs")}
                    self.assertTrue(
                        {
                            "ix_llm_usage_logs_created_at",
                            "ix_llm_usage_logs_task_type_created_at",
                            "ix_llm_usage_logs_model_created_at",
                        }
                        <= indexes
                    )

                    with engine.begin() as db:
                        db.exec_driver_sql(
                            "INSERT INTO llm_usage_logs(task_type, model, prompt_tokens, cached_tokens, completion_tokens, total_tokens) "
                            "VALUES('chat', 'demo-model', 1200, 800, 150, 1350)"
                        )
                    with engine.connect() as db:
                        self.assertEqual([], db.exec_driver_sql("PRAGMA foreign_key_check").all())
                        row = db.exec_driver_sql(
                            "SELECT task_type, model, prompt_tokens, cached_tokens, usage_source FROM llm_usage_logs"
                        ).one()
                        self.assertEqual(("chat", "demo-model", 1200, 800, "reported"), tuple(row))

                    command.upgrade(config, "b7c8d9e0f1a3")
                    self.assertIn("turn_status", {col["name"] for col in inspect(engine).get_columns("chat_messages")})
                    command.downgrade(config, HEAD)
                    self.assertNotIn("turn_status", {col["name"] for col in inspect(engine).get_columns("chat_messages")})
                    command.downgrade(config, OLD)
                    self.assertNotIn("llm_usage_logs", inspect(engine).get_table_names())
                    with engine.connect() as db:
                        self.assertEqual([], db.exec_driver_sql("PRAGMA foreign_key_check").all())
            finally:
                engine.dispose()


if __name__ == "__main__":
    unittest.main()
