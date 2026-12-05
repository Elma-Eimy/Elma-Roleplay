"""验证群聊成员状态与记忆手工修正迁移保留旧数据并可逆降级。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, inspect
import core.database as database


OLD = "d1e2f3a4b5c6"
HEAD = "e2f3a4b5c6d7"


class GroupManualStateMemoryMigrationTests(unittest.TestCase):
    def test_upgrade_preserves_existing_data_and_allows_downgrade(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = create_engine("sqlite:///" + (Path(directory) / "group_manual_edits.db").as_posix())

            @event.listens_for(engine, "connect")
            def enable_foreign_keys(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")

            config = Config()
            config.set_main_option("script_location", str(Path(__file__).resolve().parents[2] / "alembic"))
            try:
                with patch.object(database, "engine", engine):
                    command.upgrade(config, OLD)
                    with engine.begin() as db:
                        db.exec_driver_sql("INSERT INTO characters(id,name,description,first_mes) VALUES(1,'A','card','hi')")
                        db.exec_driver_sql("INSERT INTO sessions(id,kind,title) VALUES(10,'group','story')")
                        db.exec_driver_sql("INSERT INTO session_personas(id,session_id,character_id,member_slot) VALUES(101,10,1,1)")
                        db.exec_driver_sql("INSERT INTO group_rounds(id,session_id,round_index,user_content) VALUES(1,10,1,'hello')")
                        db.exec_driver_sql(
                            "INSERT INTO group_round_candidates(id,round_id,session_id,version,status,checkpoint,call_snapshot_json) "
                            "VALUES(1,1,10,1,'awaiting_confirmation','done','{}')"
                        )
                        db.exec_driver_sql(
                            "INSERT INTO group_inherited_memory_snapshots("
                            "id,persona_id,content,memory_type,importance_score,temporal_status,source_memory_id,source_persona_id,captured_at,content_fingerprint) "
                            "VALUES(1,101,'继承记忆','fact',3.0,'current',1,100,CURRENT_TIMESTAMP,'fp-1')"
                        )
                    command.upgrade(config, HEAD)
                    inspector = inspect(engine)
                    self.assertIn("role_state_manual_json", {c["name"] for c in inspector.get_columns("group_round_candidates")})
                    card_cols = {c["name"] for c in inspector.get_columns("group_recall_cards")}
                    self.assertTrue({"manual_content", "deleted_at"} <= card_cols)
                    with engine.connect() as db:
                        self.assertIsNone(
                            db.exec_driver_sql("SELECT role_state_manual_json FROM group_round_candidates WHERE id=1").scalar(),
                        )
                        row = db.exec_driver_sql(
                            "SELECT snapshot_id, manual_content, deleted_at FROM group_recall_cards WHERE persona_id=101"
                        ).one()
                        self.assertEqual((1, None, None), tuple(row))
                        self.assertEqual([], db.exec_driver_sql("PRAGMA foreign_key_check").all())

                    command.downgrade(config, OLD)
                    inspector = inspect(engine)
                    self.assertNotIn("role_state_manual_json", {c["name"] for c in inspector.get_columns("group_round_candidates")})
                    card_cols = {c["name"] for c in inspector.get_columns("group_recall_cards")}
                    self.assertFalse({"manual_content", "deleted_at"} & card_cols)
                    with engine.connect() as db:
                        self.assertEqual(
                            1,
                            db.exec_driver_sql("SELECT snapshot_id FROM group_recall_cards WHERE persona_id=101").scalar(),
                        )
                        self.assertEqual(
                            "继承记忆",
                            db.exec_driver_sql("SELECT content FROM group_inherited_memory_snapshots WHERE id=1").scalar(),
                        )
                        self.assertEqual([], db.exec_driver_sql("PRAGMA foreign_key_check").all())
            finally:
                engine.dispose()
