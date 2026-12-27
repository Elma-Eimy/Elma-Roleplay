"""聊天回合 prepare/complete/abort 生命周期的离线回归测试。"""

import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from core.models import (
    Base,
    Character,
    ChatMessage,
    MessageRole,
    Session,
    SessionPersona,
)
from services.conversation import chat_turn_service, message_service


class ChatTurnServiceTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        self.engine = engine
        self.db = sessionmaker(bind=engine)()

        character = Character(
            name="测试角色",
            description="测试设定",
            personality="平静",
            first_mes="你好",
        )
        session = Session(title="测试会话")
        self.db.add_all([character, session])
        self.db.flush()
        persona = SessionPersona(
            session_id=session.id,
            character_id=character.id,
            affection_score=0,
            current_mood="平静",
        )
        self.db.add(persona)
        self.db.commit()

        self.session_id = session.id
        self.persona_id = persona.id

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _two_candidates(self):
        first = chat_turn_service.prepare_chat_turn(self.session_id, self.db, user_message="问题")
        uid = first.user_message.id
        a = chat_turn_service.complete_chat_turn(first, "A", "", "开心", 1, self.db)
        another = chat_turn_service.prepare_chat_turn(self.session_id, self.db, is_regenerate=True)
        b = chat_turn_service.complete_chat_turn(another, "B", "", "惊讶", 2, self.db)
        return uid, a.assistant_message_id, b.assistant_message_id

    def _assert_active(self, uid, expected, score, mood):
        with sessionmaker(bind=self.engine)() as read:
            active = read.query(ChatMessage).filter_by(
                session_id=self.session_id, parent_id=uid, is_active=True,
            ).all()
            self.assertEqual([expected], [row.id for row in active])
            persona = read.get(SessionPersona, self.persona_id)
            self.assertEqual((score, mood), (persona.affection_score, persona.current_mood))

    def test_repeat_switch_keeps_one_active_candidate_and_still_checks_confirmation(self):
        uid, a, b = self._two_candidates()
        for target, score, mood in ((b, 2, "惊讶"), (a, 1, "开心"), (a, 1, "开心")):
            result = message_service.switch_candidate(target, self.db)
            self.assertTrue(result["is_active"])
            self._assert_active(uid, target, score, mood)
        chat_turn_service.prepare_chat_turn(self.session_id, self.db, user_message="确认上一轮")
        with self.assertRaises(message_service.CandidateValidationError):
            message_service.switch_candidate(a, self.db)
        self._assert_active(uid, a, 1, "开心")

    def test_switch_during_regeneration_conflicts_and_preserves_the_generating_turn(self):
        from fastapi import HTTPException
        from core.locking import is_session_locked
        from routers import chat
        from schemas import ChatRequest, SwitchCandidateRequest

        uid, a, b = self._two_candidates()

        async def generate(**kwargs):
            with sessionmaker(bind=self.engine)() as other:
                with self.assertRaises(HTTPException) as error:
                    await chat.switch_candidate(SwitchCandidateRequest(message_id=a), db=other)
                self.assertEqual(409, error.exception.status_code)
            self.assertTrue(is_session_locked(self.session_id))
            self._assert_active(uid, b, 2, "惊讶")
            return {"reply": "C", "affection_change": 3, "emotion_tag": "期待"}

        async def scenario():
            with patch.object(chat.context_assembler, "assemble_prompt_context", new=AsyncMock(return_value=[])), \
                    patch.object(chat.chat_engine, "generate_reply", new=generate), \
                    patch.object(chat, "schedule_post_turn_maintenance"):
                result = await chat.chat(ChatRequest(
                    session_id=self.session_id, user_message="", is_regenerate=True,
                ), None, self.db)
            self._assert_active(uid, result["assistant_message_id"], 3, "期待")
            await chat.switch_candidate(SwitchCandidateRequest(message_id=a), db=self.db)
            self.assertFalse(is_session_locked(self.session_id))
            self._assert_active(uid, a, 1, "开心")

        asyncio.run(scenario())

    def test_late_regeneration_cannot_overwrite_a_changed_selection(self):
        uid, a, _ = self._two_candidates()
        turn = chat_turn_service.prepare_chat_turn(self.session_id, self.db, is_regenerate=True)
        with sessionmaker(bind=self.engine)() as other:
            message_service.switch_candidate(a, other)
        with self.assertRaises(ValueError):
            chat_turn_service.complete_chat_turn(turn, "迟到回复", "", "期待", 3, self.db)
        self._assert_active(uid, a, 1, "开心")
        self.assertEqual(2, self.db.query(ChatMessage).filter_by(parent_id=uid).count())

    def test_regeneration_uses_same_status_after_clamping_switch_and_abort(self):
        from services.conversation import context_assembler as assembler
        from services.conversation.message_service import switch_candidate, delete_message

        db = self.db
        persona = db.get(SessionPersona, self.persona_id)
        persona.affection_score = 99
        db.commit()
        first = chat_turn_service.prepare_chat_turn(self.session_id, db, user_message="你好")
        a = chat_turn_service.complete_chat_turn(first, "旧回复", "", "开心", 3, db)
        self.assertEqual(100, persona.affection_score)

        def regenerate():
            turn = chat_turn_service.prepare_chat_turn(self.session_id, db, is_regenerate=True)
            with patch.object(assembler, "retrieve_joint_memories", return_value=[]):
                messages = asyncio.run(assembler.assemble_prompt_context(
                    self.session_id, turn.character, persona, turn.user_message, turn.old_reply,
                    db, compress_context=True))
            status = next(m["content"] for m in messages if "<current_status>" in m["content"])
            self.assertIn("总体好感度: 99", status)
            self.assertIn("主导心情: 平静", status)
            self.assertNotIn("旧回复", str(messages))
            return turn

        b = chat_turn_service.complete_chat_turn(regenerate(), "另一个", "", "惊讶", -2, db)
        self.assertEqual(97, persona.affection_score)
        switch_candidate(a.assistant_message_id, db)
        chat_turn_service.abort_chat_turn(regenerate(), db)
        self.assertEqual((100, "开心"), (persona.affection_score, persona.current_mood))
        delete_message(a.assistant_message_id, db)
        self.assertEqual((97, "惊讶"), (persona.affection_score, persona.current_mood))
        delete_message(b.assistant_message_id, db)
        self.assertEqual((99, "平静"), (persona.affection_score, persona.current_mood))

    def test_legacy_regeneration_uses_previous_active_mood_and_backfills_on_success(self):
        from services.conversation.turn_status import turn_status
        db = self.db
        for mood, active in [("高兴", True), ("失望", False)]:
            db.add(ChatMessage(session_id=self.session_id, role=MessageRole.assistant,
                               content="过去", emotion_tag=mood, is_active=active))
        user = ChatMessage(session_id=self.session_id, role=MessageRole.user, content="你好")
        db.add(user)
        db.flush()
        old = ChatMessage(session_id=self.session_id, parent_id=user.id, role=MessageRole.assistant,
                          content="旧回复", emotion_tag="惊讶", affection_change=3)
        db.add(old)
        persona = db.get(SessionPersona, self.persona_id)
        persona.affection_score, persona.current_mood = 53, "惊讶"
        db.commit()
        expected = {"score": 50, "mood": "高兴"}
        self.assertEqual(expected, turn_status(user, persona, old, db))
        self.assertIsNone(user.turn_status)
        turn = chat_turn_service.prepare_chat_turn(self.session_id, db, is_regenerate=True)
        chat_turn_service.complete_chat_turn(turn, "新回复", "", "平静", -1, db)
        self.assertEqual(expected, user.turn_status)
        self.assertEqual(49, persona.affection_score)

    def test_prepare_and_abort_remove_new_user_message(self):
        turn = chat_turn_service.prepare_chat_turn(
            session_id=self.session_id,
            user_message="这条消息随后失败",
            is_regenerate=False,
            db=self.db,
        )
        message_id = turn.user_message.id
        self.assertIsNotNone(self.db.get(ChatMessage, message_id))

        removed = chat_turn_service.abort_chat_turn(turn, self.db)

        self.assertTrue(removed)
        self.assertIsNone(self.db.get(ChatMessage, message_id))

    def test_regenerate_abort_preserves_existing_turn(self):
        user_message = ChatMessage(
            session_id=self.session_id,
            role=MessageRole.user,
            content="原用户消息",
            is_active=True,
        )
        self.db.add(user_message)
        self.db.flush()
        assistant_message = ChatMessage(
            session_id=self.session_id,
            role=MessageRole.assistant,
            content="原回复",
            parent_id=user_message.id,
            is_active=True,
        )
        self.db.add(assistant_message)
        self.db.commit()

        turn = chat_turn_service.prepare_chat_turn(
            session_id=self.session_id,
            is_regenerate=True,
            db=self.db,
        )
        removed = chat_turn_service.abort_chat_turn(turn, self.db)

        self.assertFalse(removed)
        self.assertIsNotNone(self.db.get(ChatMessage, user_message.id))
        self.assertIsNotNone(self.db.get(ChatMessage, assistant_message.id))

    def test_complete_delegates_one_consistent_turn_payload(self):
        turn = chat_turn_service.prepare_chat_turn(
            session_id=self.session_id,
            user_message="用户消息",
            db=self.db,
        )
        candidates = [{"id": 8, "content": "回复"}]

        with patch.object(
            chat_turn_service.session_service,
            "save_chat_response",
            return_value=(8, 12, candidates),
        ) as save_mock:
            completed = chat_turn_service.complete_chat_turn(
                turn=turn,
                reply_text="回复",
                reasoning_content="",
                emotion_tag="开心",
                affection_change=2,
                db=self.db,
            )

        self.assertEqual(8, completed.assistant_message_id)
        self.assertEqual(12, completed.affection_score)
        self.assertEqual(candidates, completed.candidates)
        self.assertEqual(turn.user_message.id, save_mock.call_args.kwargs["user_msg_id"])
        self.assertFalse(save_mock.call_args.kwargs["is_regenerate"])

    def test_complete_persists_reply_and_persona_state_atomically(self):
        turn = chat_turn_service.prepare_chat_turn(
            session_id=self.session_id,
            user_message="用户消息",
            db=self.db,
        )

        completed = chat_turn_service.complete_chat_turn(
            turn=turn,
            reply_text="真实回复",
            reasoning_content="测试思考",
            emotion_tag="开心",
            affection_change=3,
            db=self.db,
            role_state_patch={"scene": "客厅", "characters": {turn.character.name: {"attitude": "愿意交托原件"}}},
        )

        reply = self.db.get(ChatMessage, completed.assistant_message_id)
        persona = self.db.get(SessionPersona, self.persona_id)
        self.assertEqual("真实回复", reply.content)
        from services.conversation.role_state_service import get_state
        self.assertEqual("客厅", get_state(self.session_id, self.db)["state"]["scene"])
        self.assertEqual(turn.user_message.id, reply.parent_id)
        self.assertEqual(3, completed.affection_score)
        self.assertEqual(3, persona.affection_score)
        self.assertEqual("开心", persona.current_mood)
        self.assertEqual(1, len(completed.candidates))

    def test_prepare_reports_domain_error_without_http_dependency(self):
        with self.assertRaises(chat_turn_service.ChatTurnError) as raised:
            chat_turn_service.prepare_chat_turn(
                session_id=999999,
                user_message="不存在",
                db=self.db,
            )

        self.assertEqual(404, raised.exception.status_code)
        self.assertEqual("Session not found", raised.exception.detail)


if __name__ == "__main__":
    unittest.main()
