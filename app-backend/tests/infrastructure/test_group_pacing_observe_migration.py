"""验证群聊节奏档位与旁观模式迁移保留旧数据、校验约束并可逆降级。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
import core.database as database


class GroupPacingObserveMigrationTests(unittest.TestCase):
    def test_upgrade_defaults_constraints_and_downgrade(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = create_engine("sqlite:///" + (Path(directory) / "group_pacing.db").as_posix())

            @event.listens_for(engine, "connect")
            def enable_foreign_keys(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")

            config = Config()
            config.set_main_option("script_location", str(Path(__file__).resolve().parents[2] / "alembic"))
            try:
                with patch.object(database, "engine", engine):
                    command.upgrade(config, "c0d1e2f3a4b5")
                    with engine.begin() as db:
                        db.exec_driver_sql("INSERT INTO characters(id,name,description,first_mes) VALUES(1,'A','card','hi'),(2,'B','card','yo')")
                        db.exec_driver_sql("INSERT INTO sessions(id,kind,title) VALUES(10,'group','story')")
                        db.exec_driver_sql("INSERT INTO session_personas(id,session_id,character_id,member_slot) VALUES(101,10,1,1),(102,10,2,2)")
                        db.exec_driver_sql("INSERT INTO group_rounds(id,session_id,round_index,user_content) VALUES(1,10,1,'hello')")
                    command.upgrade(config, "head")
                    inspector = inspect(engine)
                    self.assertIn("group_pacing", {c["name"] for c in inspector.get_columns("sessions")})
                    self.assertIn("user_mode", {c["name"] for c in inspector.get_columns("group_rounds")})
                    with engine.connect() as db:
                        self.assertEqual("balanced", db.exec_driver_sql("SELECT group_pacing FROM sessions WHERE id=10").scalar())
                        self.assertEqual("message", db.exec_driver_sql("SELECT user_mode FROM group_rounds WHERE id=1").scalar())
                        self.assertEqual([], db.exec_driver_sql("PRAGMA foreign_key_check").all())
                    for sql in (
                        "UPDATE sessions SET group_pacing='chaos' WHERE id=10",
                        "UPDATE group_rounds SET user_mode='auto' WHERE id=1",
                    ):
                        with self.subTest(sql=sql), self.assertRaises(IntegrityError):
                            with engine.begin() as db:
                                db.exec_driver_sql(sql)
                    command.downgrade(config, "c0d1e2f3a4b5")
                    inspector = inspect(engine)
                    self.assertNotIn("group_pacing", {c["name"] for c in inspector.get_columns("sessions")})
                    self.assertNotIn("user_mode", {c["name"] for c in inspector.get_columns("group_rounds")})
                    with engine.connect() as db:
                        self.assertEqual("hello", db.exec_driver_sql("SELECT user_content FROM group_rounds WHERE id=1").scalar())
            finally:
                engine.dispose()
