"""旁观继续聊与软性聊天节奏档位的服务端端到端回归测试。"""

import asyncio
import json
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

from application.factory import create_app
from application.group_runtime import group_runtime
from core.database import get_db
from core.models import (
    GroupContentItem,
    GroupMemoryCapture,
    GroupPersonaOrigin,
    GroupRound,
    GroupRoundCandidate,
    Session,
)
from services.conversation.group.context_compression import group_compression_messages
from services.conversation.group.context_service import build_member_context
from services.conversation.group.director_service import build_director_context, build_director_messages
from services.conversation.group.history_service import list_group_rounds
from services.conversation.group.operation_service import GroupSessionValidationError
from services.conversation.group.session_service import get_group_session_detail
from services.conversation.session_access import SessionKindConflict
from services.memory.group_memory_capture import _evidence, enqueue_confirmed_group
from tests.support.group import background as fixtures


class GroupObserveAndPacingTests(unittest.TestCase):
    setUp = fixtures.GroupBackgroundFixture.setUp
    group = fixtures.GroupBackgroundFixture.group
    observed = fixtures.GroupBackgroundFixture.observed
    submit = fixtures.GroupBackgroundFixture.submit
    drain = fixtures.GroupBackgroundFixture.drain
    candidate = fixtures.GroupBackgroundFixture.candidate

    def _client(self):
        app = create_app()
        app.dependency_overrides[get_db] = lambda: self.db
        client = TestClient(app)
        self.addCleanup(client.close)
        return client

    def _add_opening(self, sid, text="众人在雨夜酒馆围炉夜谈。"):
        origin = (
            self.db.query(GroupPersonaOrigin)
            .filter(GroupPersonaOrigin.persona_id.in_(
                [row.id for row in self.db.get(Session, sid).personas]
            ))
            .first()
        )
        origin.greeting_content = text
        self.db.commit()

    def test_pacing_endpoint_validation_boundary_and_persistence(self):
        sid, _ = self.group()
        client = self._client()
        detail = client.get(f"/group-sessions/{sid}").json()
        self.assertEqual("balanced", detail["pacing"])

        updated = client.put(f"/group-sessions/{sid}/pacing", json={"pacing": "lively"})
        self.assertEqual(200, updated.status_code, updated.text)
        self.assertEqual("lively", updated.json()["pacing"])
        self.assertEqual("lively", get_group_session_detail(sid, self.db)["pacing"])
        self.assertEqual(detail["group_revision"], get_group_session_detail(sid, self.db)["group_revision"])

        self.assertEqual(409, client.put("/group-sessions/10/pacing", json={"pacing": "concise"}).status_code)
        self.assertEqual(404, client.put("/group-sessions/999/pacing", json={"pacing": "concise"}).status_code)
        self.assertEqual(422, client.put(f"/group-sessions/{sid}/pacing", json={"pacing": "unknown"}).status_code)
        self.assertEqual(422, client.put(f"/group-sessions/{sid}/pacing", json={"pacing": "concise", "extra": 1}).status_code)

        created = client.post(
            "/group-sessions",
            json={
                "title": "节奏测试",
                "user_nickname": "旅人",
                "pacing": "concise",
                "members": [
                    {"character_id": 1, "origin": {"mode": "card"}},
                    {"character_id": 2, "origin": {"mode": "card"}},
                ],
            },
        )
        self.assertEqual(200, created.status_code, created.text)
        self.assertEqual("concise", created.json()["pacing"])

    def test_pacing_freezes_in_snapshot_survives_resume_and_guides_director(self):
        sid, ids = self.group()
        client = self._client()
        self.assertEqual(200, client.put(f"/group-sessions/{sid}/pacing", json={"pacing": "concise"}).status_code)

        async def scenario(owner):
            model = fixtures.Model(ids, fail="role_generation", steps=2)
            receipt = await self.submit(sid, owner, model, user_content="聊聊今晚的计划")
            await self.drain(owner)
            row = self.candidate(receipt)
            self.assertEqual("failed", row.status)
            self.assertEqual("concise", json.loads(row.call_snapshot_json)["pacing"])

            first_next_action = next(params for stage, params in model.calls if stage == "next_action")
            self.assertIn("concise", first_next_action["messages"][0]["content"])
            self.assertEqual("concise", json.loads(first_next_action["messages"][1]["content"])["pacing"])

            # 切换群聊默认 pacing 为 lively，但续接失败候选应沿用冻结的 concise。
            self.assertEqual(200, client.put(f"/group-sessions/{sid}/pacing", json={"pacing": "lively"}).status_code)
            resumed_model = fixtures.Model(ids, steps=1)
            resumed = await self.submit(
                sid,
                owner,
                resumed_model,
                kind="resume",
                target_candidate_id=row.id,
                target_candidate_revision=row.revision,
            )
            await self.drain(owner)
            self.assertEqual("awaiting_confirmation", self.candidate(resumed).status)
            next_action_calls = [params for stage, params in resumed_model.calls if stage == "next_action"]
            self.assertTrue(next_action_calls)
            self.assertEqual("concise", json.loads(next_action_calls[0]["messages"][1]["content"])["pacing"])

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_balanced_pacing_omits_extra_director_payload_and_snapshot_key(self):
        sid, ids = self.group()

        async def scenario(owner):
            model = fixtures.Model(ids, steps=1)
            receipt = await self.submit(sid, owner, model, user_content="普通节奏测试")
            await self.drain(owner)
            row = self.candidate(receipt)
            self.assertNotIn("pacing", json.loads(row.call_snapshot_json))
            next_action_calls = [params for stage, params in model.calls if stage == "next_action"]
            payload = json.loads(next_action_calls[0]["messages"][1]["content"])
            self.assertNotIn("pacing", payload)
            self.assertNotIn("current_round_mode", payload)

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_balanced_resume_ignores_new_default_but_next_round_uses_it(self):
        sid, ids = self.group()
        client = self._client()

        async def scenario(owner):
            receipt = await self.submit(sid, owner, fixtures.Model(ids, fail="role_generation"))
            await self.drain(owner)
            candidate = self.candidate(receipt)
            self.assertEqual("failed", candidate.status)
            self.assertEqual(200, client.put(f"/group-sessions/{sid}/pacing", json={"pacing": "lively"}).status_code)
            resumed = fixtures.Model(ids)
            await self.submit(sid, owner, resumed, kind="resume", target_candidate_id=candidate.id,
                              target_candidate_revision=candidate.revision)
            await self.drain(owner)
            following = fixtures.Model(ids)
            await self.submit(sid, owner, following)
            await self.drain(owner)
            for model, expected in ((resumed, "balanced"), (following, "lively")):
                decisions = [json.loads(params["messages"][1]["content"]) for stage, params in model.calls
                             if stage == "next_action"]
                self.assertTrue(decisions)
                self.assertEqual({expected}, {d.get("pacing", "balanced") for d in decisions})

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_observe_round_rejected_without_history_or_opening_and_rejects_text(self):
        sid, ids = self.group()
        self.db.query(GroupPersonaOrigin).filter(GroupPersonaOrigin.persona_id.in_(ids)).update(
            {GroupPersonaOrigin.greeting_content: None}, synchronize_session=False
        )
        self.db.commit()
        client = self._client()
        bad_payload = {
            "client_request_id": str(uuid4()),
            "expected_group_revision": 0,
            "observed_round_id": None,
            "observed_candidate_id": None,
            "observed_candidate_revision": None,
            "mode": "observe",
            "user_content": "不该传字",
        }
        self.assertEqual(422, client.post(f"/group-sessions/{sid}/rounds", json=bad_payload).status_code)

        async def scenario(owner):
            with self.assertRaises(GroupSessionValidationError):
                await self.submit(sid, owner, fixtures.Model(ids), mode="observe", user_content="")

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_observe_round_from_opening_and_follow_up_history_flow(self):
        sid, ids = self.group()
        self._add_opening(sid, "夜雨敲窗，两人正各自擦拭武器。")

        async def scenario(owner):
            model1 = fixtures.Model(ids, steps=2, text="角色先开口")
            r1 = await self.submit(sid, owner, model1, mode="observe", user_content="")
            await self.drain(owner)
            c1 = self.candidate(r1)
            self.assertEqual("awaiting_confirmation", c1.status)
            self.assertEqual("wait_user", c1.finish_reason)

            rounds_page = list_group_rounds(sid, self.db)
            self.assertEqual("observe", rounds_page["rounds"][0]["user_mode"])
            self.assertEqual("", rounds_page["rounds"][0]["user_content"])

            # 检查导演提示词与角色上下文：无空 user 消息，有旁观状态说明。
            next_calls = [params for stage, params in model1.calls if stage == "next_action"]
            role_calls = [params for stage, params in model1.calls if stage == "role_generation"]
            self.assertIn("current_round_mode=observe", next_calls[0]["messages"][0]["content"])
            self.assertEqual("observe", json.loads(next_calls[0]["messages"][1]["content"])["current_round_mode"])
            first_role_msgs = role_calls[0]["messages"]
            self.assertFalse(any(msg["role"] == "user" and not msg["content"].strip() for msg in first_role_msgs))
            self.assertTrue(any("选择旁观，没有新发言" in msg["content"] for msg in first_role_msgs))
            self.assertFalse(any("安静听着" in msg["content"] or "静静看着" in msg["content"] for msg in first_role_msgs))

            # UUID 幂等与改 mode 冲突校验。
            same_id = str(uuid4())
            r2 = await self.submit(sid, owner, fixtures.Model(ids, steps=1, text="继续互怼"), request_id=same_id, mode="observe", user_content="")
            await self.drain(owner)
            with self.assertRaises(SessionKindConflict):
                await self.submit(sid, owner, fixtures.Model(ids), request_id=same_id, mode="message", user_content="插嘴")

            # 第二轮旁观成功确认了第一轮并入队记忆提纯，且 _evidence 与压缩消息均跳过空 user 项。
            round1 = self.db.get(GroupRound, r1["accepted"]["round_id"])
            self.assertIsNotNone(round1.confirmed_at)
            job = self.db.query(GroupMemoryCapture).filter_by(round_id=round1.id, persona_id=ids[0]).one()
            evidence = _evidence(job, self.db, raw=True)
            self.assertFalse(any(rec["text"] == "" for rec in evidence["records"]))
            self.assertEqual([], evidence["user_sources"])

            compressed_msgs = group_compression_messages(
                self.db.get(Session, sid),
                ["A", "B"],
                "",
                [
                    {"kind": "user", "content": "", "speaker_name": None},
                    {"kind": "utterance", "content": "角色先开口", "speaker_name": "A"},
                ],
            )
            compressed_payload = json.loads(compressed_msgs[1]["content"])
            self.assertEqual(1, len(compressed_payload["dialogue"]))
            self.assertEqual("member", compressed_payload["dialogue"][0]["role"])

            # 列表摘要：若某旁观轮次尚未产生发言则显示友好占位。
            round2 = self.db.get(GroupRound, r2["accepted"]["round_id"])
            self.db.query(GroupContentItem).filter_by(candidate_id=round2.selected_candidate_id, kind="utterance").delete()
            self.db.commit()
            detail = get_group_session_detail(sid, self.db)
            self.assertEqual("（旁观继续聊）", detail["last_message"]["content"])

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_observe_round_builds_prompt_preview_cleanly(self):
        sid, ids = self.group()
        self._add_opening(sid)

        async def scenario(owner):
            r1 = await self.submit(sid, owner, fixtures.Model(ids, steps=1), mode="observe", user_content="")
            await self.drain(owner)
            c1 = self.candidate(r1)
            ctx = build_member_context(sid, ids[0], c1.id, c1.revision, self.db, preview=True)
            msgs = json.loads(ctx.messages_json)
            self.assertFalse(any(msg["role"] == "user" and not msg["content"].strip() for msg in msgs))

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))
