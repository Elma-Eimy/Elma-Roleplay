from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.models import (
    Base,
    Character,
    ChatMessage,
    MessageRole,
    OutboxJob,
    Session,
    SessionPersona,
)
from services import character_service
from services.conversation import message_service
from services.conversation.session_service import get_candidates_by_parent


ROOT = Path(__file__).resolve().parents[2]


class RouterServiceBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine)
        self.db = self.SessionLocal()

        self.character = Character(
            name="Boundary Test",
            description="test",
            first_mes="hello",
        )
        self.session = Session(title="test")
        self.db.add_all([self.character, self.session])
        self.db.flush()
        self.persona = SessionPersona(
            session_id=self.session.id,
            character_id=self.character.id,
            affection_score=10,
        )
        self.db.add(self.persona)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _add_candidates(self):
        user = ChatMessage(
            session_id=self.session.id,
            role=MessageRole.user,
            content="question",
        )
        self.db.add(user)
        self.db.flush()
        first = ChatMessage(
            session_id=self.session.id,
            role=MessageRole.assistant,
            content="first",
            parent_id=user.id,
            is_active=True,
            affection_change=2,
            emotion_tag="calm",
        )
        second = ChatMessage(
            session_id=self.session.id,
            role=MessageRole.assistant,
            content="second",
            parent_id=user.id,
            is_active=False,
            affection_change=5,
            emotion_tag="happy",
        )
        self.db.add_all([first, second])
        self.db.commit()
        return user, first, second

    def test_core_package_import_has_no_database_side_effect(self):
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys, core; "
                "assert 'core.database' not in sys.modules; "
                "assert 'core.config' not in sys.modules",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_switch_candidate_is_atomic_domain_operation(self):
        _, first, second = self._add_candidates()

        result = message_service.switch_candidate(second.id, self.db)

        self.db.refresh(first)
        self.db.refresh(second)
        self.db.refresh(self.persona)
        self.assertFalse(first.is_active)
        self.assertTrue(second.is_active)
        self.assertEqual(13, self.persona.affection_score)
        self.assertEqual("happy", self.persona.current_mood)
        self.assertEqual(second.id, result["message_id"])

    def test_switch_candidate_rejects_a_turn_confirmed_by_next_user_message(self):
        _, _, second = self._add_candidates()
        self.db.add(
            ChatMessage(
                session_id=self.session.id,
                role=MessageRole.user,
                content="next turn confirms the previous candidate",
                is_active=True,
            )
        )
        self.db.commit()

        with self.assertRaises(message_service.CandidateValidationError):
            message_service.switch_candidate(second.id, self.db)

    def test_history_candidates_are_loaded_as_one_grouped_batch(self):
        user, first, second = self._add_candidates()

        grouped = get_candidates_by_parent(
            self.session.id, [user.id], self.db
        )

        self.assertEqual([first.id, second.id], [m.id for m in grouped[user.id]])

    def test_message_edit_queues_old_audio_cleanup(self):
        message = ChatMessage(
            session_id=self.session.id,
            role=MessageRole.assistant,
            content="old",
            audio_path="cache/old.mp3",
        )
        self.db.add(message)
        self.db.commit()

        message_service.update_message(message.id, "new", self.db)

        job = self.db.query(OutboxJob).one()
        self.assertEqual("delete_audio", job.task_type)
        self.assertEqual(["cache/old.mp3"], json.loads(job.payload)["file_paths"])
        self.assertIsNone(message.audio_path)

    def test_character_service_owns_create_and_update_mapping(self):
        data = {
            "name": "Created Through Service",
            "avatar_path": "assets/avatars/before.png",
            "description": "before",
            "first_mes": "hello",
            "tags": ["test"],
            "extensions": {"source": "unit"},
        }

        created = character_service.create_character(data, self.db)
        character_id = created["character_id"]
        data["name"] = "Updated Through Service"
        data["avatar_path"] = "assets/avatars/after.png"
        data["description"] = "after"
        updated = character_service.update_character(character_id, data, self.db)

        character = self.db.get(Character, character_id)
        self.assertEqual("Updated Through Service", updated["name"])
        self.assertEqual("after", character.description)
        self.assertEqual(["test"], json.loads(character.tags))
        cleanup_job = self.db.query(OutboxJob).one()
        self.assertEqual("delete_avatar", cleanup_job.task_type)
        self.assertEqual(
            "assets/avatars/before.png",
            json.loads(cleanup_job.payload)["file_path"],
        )

    def test_duplicate_name_creates_independent_character_without_overwriting(self):
        response = character_service.create_character({
            "name": self.character.name,
            "description": "alternate author edition",
            "first_mes": "new start",
        }, self.db)
        self.assertTrue(response["created"])
        self.assertNotEqual(response["character_id"], self.character.id)
        self.db.refresh(self.character)
        self.assertEqual(self.character.description, "test")
        created = self.db.get(Character, response["character_id"])
        self.assertEqual("alternate author edition", created.description)

    def test_list_characters_exposes_creator_and_handles_missing_or_malformed_extensions(self):
        from routers.characters import list_characters

        created = character_service.create_character({
            "name": "Creator Card",
            "description": "desc",
            "first_mes": "hi",
            "extensions": {"ai_roleplay_card": {"creator": "  Author A  "}},
        }, self.db)
        broken = Character(
            name="Broken Extensions",
            description="desc",
            first_mes="hi",
            extensions="{bad json",
        )
        self.db.add(broken)
        self.db.commit()

        items = {item["id"]: item for item in list_characters(limit=None, offset=None, db=self.db)["characters"]}
        self.assertEqual("", items[self.character.id]["creator"])
        self.assertEqual("Author A", items[created["character_id"]]["creator"])
        self.assertEqual("", items[broken.id]["creator"])

    def test_imported_creator_metadata_is_persisted_with_extensions(self):
        from services.parse import _extract_v2_data
        data = _extract_v2_data({"spec": "chara_card_v2", "data": {
            "name": "Imported author card", "creator": "Author", "character_version": "main",
            "alternate_greetings": ["Second start"], "extensions": {"vendor": {"custom": True}},
        }})
        response = character_service.create_character(data, self.db)
        self.assertTrue(response["created"])
        record = self.db.get(Character, response["character_id"])
        extensions = json.loads(record.extensions)
        self.assertEqual(extensions["ai_roleplay_card"]["creator"], "Author")
        self.assertEqual(extensions["alternate_greetings"], ["Second start"])
        self.assertTrue(extensions["vendor"]["custom"])

    def test_character_delete_commits_sql_and_cleanup_jobs_together(self):
        self.character.avatar_path = "assets/avatars/character.png"
        message = ChatMessage(
            session_id=self.session.id,
            role=MessageRole.assistant,
            content="reply",
            audio_path="cache/reply.mp3",
        )
        self.db.add(message)
        self.db.commit()
        character_id = self.character.id
        session_id = self.session.id

        result = character_service.delete_character_service(character_id, self.db)

        self.assertIsNone(self.db.get(Character, character_id))
        self.assertIsNone(self.db.get(Session, session_id))
        jobs = self.db.query(OutboxJob).order_by(OutboxJob.id).all()
        self.assertEqual(
            ["delete_vector_collection", "delete_avatar", "delete_audio"],
            [job.task_type for job in jobs],
        )
        self.assertEqual(
            "assets/avatars/character.png",
            json.loads(jobs[1].payload)["file_path"],
        )
        self.assertEqual([session_id], result["session_ids"])

    def test_models_package_reexports_all_tables_and_enums(self):
        import core.models as models

        expected = {
            "Base", "Character", "CharacterPackageImport", "CharacterPortrait", "CharacterTranslation",
            "ChatMessage", "ContextCheckpoint", "GraphEntity", "GraphRelation",
            "GroupContentItem", "GroupContentUnit", "GroupContentVisibility", "GroupDirectorStep",
            "GroupDispatch", "GroupInheritedMemorySnapshot", "GroupMemberInsight", "GroupMemoryCapture",
            "GroupPersonaOrigin", "GroupRecallCard", "GroupRound", "GroupRoundCandidate",
            "GroupRoundOperation", "GroupUnitVisibility", "Lorebook", "MemoryChunk",
            "MemoryConsolidation", "MemoryConsolidationScan", "MemoryConsolidationScope",
            "MemoryConsolidationSource", "MemoryEventBuffer", "MemoryExtractionJob",
            "MemoryType", "MessageRole", "OutboxJob", "OutboxJobStatus",
            "Session", "SessionPersona", "_install_group_recall_triggers", "character_lorebooks",
        }
        self.assertTrue(expected.issubset(set(models.__all__)))
        for name in expected:
            self.assertTrue(hasattr(models, name), name)
        self.assertIn("group_recall_cards", models.Base.metadata.tables)
        self.assertIn("character_lorebooks", models.Base.metadata.tables)

    def test_sessions_subrouters_preserve_single_boundary_and_compat_exports(self):
        from application.session_routes import SingleChatRoute
        from routers import session_consolidations, session_memories, session_messages, sessions

        for subrouter in (session_messages.router, session_memories.router, session_consolidations.router):
            self.assertIs(subrouter.route_class, SingleChatRoute)
        for name in (
            "update_message", "delete_message",
            "get_memory_processing_status", "trigger_memory_summary", "trigger_cognition_update",
            "get_session_memories", "create_session_memory", "update_session_memory", "delete_session_memory",
            "list_memory_consolidations", "preview_memory_consolidation",
            "apply_memory_consolidation", "review_memory_consolidation_group", "undo_memory_consolidation",
        ):
            self.assertTrue(hasattr(sessions, name), name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
