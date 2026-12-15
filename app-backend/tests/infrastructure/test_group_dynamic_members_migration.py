"""验证群聊动态成员与扩容迁移保留关联表完整性并安全约束降级。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
import core.database as database


OLD = "e2f3a4b5c6d7"
HEAD = "f6a7b8c9d0e1"


class GroupDynamicMembersMigrationTests(unittest.TestCase):
    def test_upgrade_preserves_relations_constraints_and_guards_downgrade(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = create_engine("sqlite:///" + (Path(directory) / "group_dynamic_members.db").as_posix())

            @event.listens_for(engine, "connect")
            def enable_foreign_keys(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")

            config = Config()
            config.set_main_option("script_location", str(Path(__file__).resolve().parents[2] / "alembic"))
            try:
                with patch.object(database, "engine", engine):
                    command.upgrade(config, OLD)
                    with engine.begin() as db:
                        db.exec_driver_sql(
                            "INSERT INTO characters(id,name,description,first_mes) "
                            "VALUES(1,'A','card','hi'),(2,'B','card','hi'),(3,'C','card','hi'),(4,'D','card','hi'),(5,'E','card','hi')"
                        )
                        db.exec_driver_sql(
                            "INSERT INTO sessions(id,kind,title) VALUES(1,'single','single_story'),(10,'group','group_story')"
                        )
                        db.exec_driver_sql(
                            "INSERT INTO session_personas(id,session_id,character_id,member_slot) "
                            "VALUES(100,1,1,0),(101,10,1,1),(102,10,2,2)"
                        )
                        db.exec_driver_sql(
                            "INSERT INTO group_persona_origins(persona_id,mode,captured_at,initial_state_json,content_fingerprint) "
                            "VALUES(101,'card',CURRENT_TIMESTAMP,'{}','fp-1'),(102,'card',CURRENT_TIMESTAMP,'{}','fp-2')"
                        )
                        db.exec_driver_sql("INSERT INTO group_rounds(id,session_id,round_index,user_content) VALUES(1,10,1,'hello')")
                        db.exec_driver_sql(
                            "INSERT INTO group_round_candidates(id,round_id,session_id,version,status,checkpoint,call_snapshot_json) "
                            "VALUES(1,1,10,1,'awaiting_confirmation','done','{}')"
                        )
                        db.exec_driver_sql(
                            "INSERT INTO group_content_items(id,candidate_id,session_id,sequence,kind,speaker_persona_id,content) "
                            "VALUES(1,1,10,1,'utterance',101,'reply')"
                        )
                        db.exec_driver_sql(
                            "INSERT INTO group_content_visibility(item_id,recipient_persona_id,session_id,decision,policy_version) "
                            "VALUES(1,101,10,'visible',1),(1,102,10,'visible',1)"
                        )
                        db.exec_driver_sql(
                            "INSERT INTO group_dispatches(id,candidate_id,session_id,sequence,speaker_persona_id,reason_code,expected_revision,result_revision) "
                            "VALUES(1,1,10,1,101,'direct_response',0,1)"
                        )
                        db.exec_driver_sql(
                            "INSERT INTO group_memory_captures(id,session_id,round_id,candidate_id,persona_id) "
                            "VALUES(1,10,1,1,101)"
                        )
                        db.exec_driver_sql(
                            "INSERT INTO group_recall_cards(id,persona_id,capture_id,slot) VALUES(1,101,1,0)"
                        )
                        db.exec_driver_sql(
                            "INSERT INTO group_member_insights(id,capture_id,kind,target_persona_id,content,ref,quote) "
                            "VALUES(1,1,'member',102,'impression','1:0','reply')"
                        )

                    command.upgrade(config, HEAD)
                    inspector = inspect(engine)
                    persona_cols = {c["name"] for c in inspector.get_columns("session_personas")}
                    self.assertTrue({"is_muted", "left_at"} <= persona_cols)
                    indexes = {idx["name"] for idx in inspector.get_indexes("session_personas")}
                    self.assertIn("uq_personas_session_id_id", indexes)
                    with engine.connect() as db:
                        self.assertEqual([], db.exec_driver_sql("PRAGMA foreign_key_check").all())
                        self.assertEqual(
                            (0, None),
                            tuple(db.exec_driver_sql("SELECT is_muted, left_at FROM session_personas WHERE id=101").one()),
                        )

                    with engine.begin() as db:
                        db.exec_driver_sql(
                            "INSERT INTO session_personas(id,session_id,character_id,member_slot,is_muted,left_at) "
                            "VALUES(104,10,4,4,1,NULL),(105,10,5,5,0,CURRENT_TIMESTAMP)"
                        )

                    for bad_sql in (
                        "UPDATE session_personas SET is_muted=1 WHERE id=100",
                        "UPDATE session_personas SET left_at=CURRENT_TIMESTAMP WHERE id=100",
                    ):
                        with self.subTest(bad_sql=bad_sql):
                            with self.assertRaises(IntegrityError):
                                with engine.begin() as db:
                                    db.exec_driver_sql(bad_sql)

                    with self.assertRaisesRegex(RuntimeError, "拒绝降级"):
                        command.downgrade(config, OLD)

                    with engine.begin() as db:
                        db.exec_driver_sql("DELETE FROM session_personas WHERE id IN (104, 105)")

                    command.downgrade(config, OLD)
                    inspector = inspect(engine)
                    persona_cols = {c["name"] for c in inspector.get_columns("session_personas")}
                    self.assertFalse({"is_muted", "left_at"} & persona_cols)
                    with engine.connect() as db:
                        self.assertEqual([], db.exec_driver_sql("PRAGMA foreign_key_check").all())
                        self.assertEqual(3, db.exec_driver_sql("SELECT COUNT(*) FROM session_personas").scalar())
                        self.assertEqual(1, db.exec_driver_sql("SELECT COUNT(*) FROM group_member_insights").scalar())
            finally:
                engine.dispose()
