"""群聊 HTTP 契约及单聊/群聊双向访问边界。"""
import asyncio
from copy import deepcopy
import unittest
from unittest.mock import patch

from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import BaseModel
from application.factory import create_app
from application.session_routes import GroupSessionAPIRouter
from core.config import settings
from core.database import get_db
from core.locking import get_session_lock
from core.models import Session, ChatMessage, MessageRole
from tests.support.group import session_service as fixtures


class GroupSessionRoutesTests(unittest.TestCase):
    def setUp(self):
        fixtures.GroupSessionFixture.setUp(self)
        self.app = create_app()
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.payload = {"title": "  group  ", "user_nickname": "user", "shared_setting": "  ", "members": [
            {"character_id": 1, "origin": {"mode": "single_snapshot", "session_id": 10}},
            {"character_id": 2, "origin": {"mode": "card"}},
        ]}

    def test_create_list_detail_and_delete_roundtrip(self):
        response = self.client.post("/group-sessions", json=self.payload)
        self.assertEqual(200, response.status_code, response.text)
        group = response.json()
        group_id = group["session_id"]
        self.assertEqual("group", group["title"])
        self.assertIsNone(group["shared_setting"])
        self.assertFalse(group["can_generate"])
        self.assertEqual(2, group["members"][0]["origin"]["inherited_memory_count"])
        self.assertEqual(10, group["members"][0]["origin"]["source_session_id"])
        self.assertEqual(group, self.client.get(f"/group-sessions/{group_id}").json())
        page = self.client.get("/group-sessions?limit=1&offset=0").json()
        self.assertEqual([group], page["sessions"])
        self.assertEqual(1, page["total"])
        self.assertEqual(1, self.client.get("/sessions/recent").json()["total"])
        self.assertEqual(409, self.client.get(f"/sessions/{group_id}").status_code)
        deleted = self.client.post(f"/group-sessions/{group_id}/delete")
        self.assertEqual(200, deleted.status_code, deleted.text)
        self.assertEqual(2, deleted.json()["members_deleted"])
        self.assertEqual(404, self.client.get(f"/group-sessions/{group_id}").status_code)
        self.assertIsNotNone(self.db.get(Session, 10))

    def test_group_targets_reject_single_and_snapshot_sources_reject_group(self):
        self.assertEqual(409, self.client.get("/group-sessions/10").status_code)
        self.assertEqual(409, self.client.post("/group-sessions/10/delete").status_code)
        group_id = self.client.post("/group-sessions", json=self.payload).json()["session_id"]
        payload = deepcopy(self.payload)
        payload["members"][0]["origin"]["session_id"] = group_id
        result = self.client.post("/group-sessions", json=payload)
        self.assertEqual(409, result.status_code, result.text)
        self.assertEqual(1, self.client.get("/group-sessions").json()["total"])

    def test_request_constraints_fail_before_partial_creation(self):
        cases = []
        for change in (
            {"title": " "}, {"user_nickname": "x" * 51}, {"shared_setting": "x" * 20001},
            {"members": self.payload["members"][:1]}, {"members": self.payload["members"] * 2},
            {"members": [self.payload["members"][0]] * 2}, {"persona_id": 999},
        ):
            cases.append({**self.payload, **change})
        for origin in ({"mode": "card", "session_id": 10}, {"mode": "single_snapshot"},
                       {"mode": "other"}, {"mode": "single_snapshot", "session_id": True},
                       {"mode": "single_snapshot", "source_session_id": 10}):
            payload = deepcopy(self.payload)
            payload["members"][0]["origin"] = origin
            cases.append(payload)
        for payload in cases:
            with self.subTest(payload=str(payload)[:120]):
                result = self.client.post("/group-sessions", json=payload)
                self.assertEqual(422, result.status_code, result.text)
        self.assertEqual(0, self.client.get("/group-sessions").json()["total"])
        self.assertEqual(422, self.client.get("/group-sessions?limit=101").status_code)
        self.assertEqual(422, self.client.get("/group-sessions?offset=-1").status_code)

    def test_missing_resources_and_mismatched_source_character(self):
        for character_id, source_id, status in ((999, 10, 404), (1, 999, 404), (3, 10, 422)):
            payload = deepcopy(self.payload)
            payload["members"][0]["character_id"] = character_id
            payload["members"][0]["origin"]["session_id"] = source_id
            result = self.client.post("/group-sessions", json=payload)
            self.assertEqual(status, result.status_code, result.text)
        self.assertEqual(404, self.client.get("/group-sessions/999").status_code)
        self.assertEqual(404, self.client.post("/group-sessions/999/delete").status_code)

    def test_key_is_required_in_header_for_every_group_route(self):
        with patch.object(settings, "ACCESS_API_KEY", "fixture-key"):
            for method, path in (("GET", "/group-sessions"), ("POST", "/group-sessions"),
                                 ("GET", "/group-sessions/10/rounds"),
                                 ("GET", "/group-sessions/10"), ("POST", "/group-sessions/10/delete")):
                response = self.client.request(method, path, json=self.payload if path == "/group-sessions" and method == "POST" else None)
                self.assertEqual(403, response.status_code, response.text)
            self.assertEqual(200, self.client.get("/group-sessions", headers={"X-API-Key": "fixture-key"}).status_code)

    def test_busy_source_and_group_delete_return_conflict(self):
        source_lock = get_session_lock(10)
        asyncio.run(source_lock.acquire())
        try:
            result = self.client.post("/group-sessions", json=self.payload)
            self.assertEqual(409, result.status_code, result.text)
        finally:
            source_lock.release()
        group_id = self.client.post("/group-sessions", json=self.payload).json()["session_id"]
        lock = get_session_lock(group_id)
        asyncio.run(lock.acquire())
        try:
            self.assertEqual(409, self.client.post(f"/group-sessions/{group_id}/delete").status_code)
        finally:
            lock.release()

    def test_new_group_routes_enforce_policy_on_typed_nested_resources(self):
        group_id = self.client.post("/group-sessions", json=self.payload).json()["session_id"]
        self.db.add(ChatMessage(id=100, session_id=group_id, role=MessageRole.user, content="group"))
        self.db.commit()
        class Payload(BaseModel):
            message_id: int
        router = GroupSessionAPIRouter()
        called = []
        @router.post("/probe")
        def probe(request: Payload, db=Depends(get_db)):
            called.append(request.message_id)
            return {}
        self.app.include_router(router)
        self.assertEqual(409, self.client.post("/probe", json={"message_id": 1}).status_code)
        self.assertEqual([], called)
        self.assertEqual(200, self.client.post("/probe", json={"message_id": 100}).status_code)

    def test_readonly_round_history_paginates_selected_candidates_and_keeps_failed_prefix(self):
        from datetime import datetime
        from core.models import GroupRound, GroupRoundCandidate, GroupContentItem
        from services.conversation.group import history_service as history
        group = self.client.post("/group-sessions", json=self.payload).json()
        sid = group["session_id"]
        a, b = [member["persona_id"] for member in group["members"]]
        target = asyncio.run(history.prepare_group_round(sid, "private user", (a,), self.db))
        saved = asyncio.run(history.append_group_utterance(sid, target["candidate_id"], a, "public reply", (b,), 1, self.db))
        asyncio.run(history.finish_group_round(sid, target["candidate_id"], saved["revision"], self.db))
        self.db.get(GroupRound, target["round_id"]).confirmed_at = datetime.utcnow()
        sibling = GroupRoundCandidate(round_id=target["round_id"], session_id=sid, version=2)
        self.db.add(sibling)
        self.db.flush()
        self.db.add(GroupContentItem(candidate_id=sibling.id, session_id=sid, sequence=1,
            kind="utterance", speaker_persona_id=b, content="unselected"))
        self.db.commit()
        second = asyncio.run(history.prepare_group_round(sid, "second", (a, b), self.db))
        saved = asyncio.run(history.append_group_utterance(sid, second["candidate_id"], b, "prefix", (), 1, self.db))
        asyncio.run(history.finish_group_round(sid, second["candidate_id"], saved["revision"], self.db, failed=True))
        result = self.client.get(f"/group-sessions/{sid}/rounds?limit=1").json()
        self.assertEqual((2, True), (result["total"], result["has_more"]))
        self.assertEqual("failed", result["rounds"][0]["status"])
        self.assertEqual("prefix", result["rounds"][0]["utterances"][0]["content"])
        earlier = self.client.get(f"/group-sessions/{sid}/rounds?limit=1&offset=1").json()["rounds"][0]
        self.assertTrue(earlier["confirmed"])
        self.assertEqual("private user", earlier["user_content"])
        self.assertEqual(["public reply"], [row["content"] for row in earlier["utterances"]])
        self.assertNotIn("role_state_patch", str(earlier))
        self.assertNotIn("decision", str(earlier))

    def test_readonly_round_history_rejects_single_missing_and_invalid_pagination(self):
        self.assertEqual(409, self.client.get("/group-sessions/10/rounds").status_code)
        self.assertEqual(404, self.client.get("/group-sessions/999/rounds").status_code)
        sid = self.client.post("/group-sessions", json=self.payload).json()["session_id"]
        self.assertEqual([], self.client.get(f"/group-sessions/{sid}/rounds").json()["rounds"])
        self.assertEqual(422, self.client.get(f"/group-sessions/{sid}/rounds?limit=101").status_code)
        self.assertEqual(422, self.client.get(f"/group-sessions/{sid}/rounds?offset=-1").status_code)

    def test_group_list_and_detail_include_last_message_and_refresh_updated_at(self):
        from datetime import datetime, timedelta
        from services.conversation.group import history_service as history
        first = self.client.post("/group-sessions", json=self.payload).json()
        second = self.client.post("/group-sessions", json={**self.payload, "title": "second"}).json()
        sid1, sid2 = first["session_id"], second["session_id"]
        self.assertIsNone(first["last_message"])
        old_time = datetime(2025, 1, 1, 10, 0, 0)
        self.db.get(Session, sid1).updated_at = old_time
        self.db.get(Session, sid2).updated_at = old_time + timedelta(hours=1)
        self.db.commit()
        a, b = [member["persona_id"] for member in first["members"]]
        target = asyncio.run(history.prepare_group_round(sid1, "hello everyone", (a, b), self.db))
        after_prepare = self.client.get(f"/group-sessions/{sid1}").json()
        self.assertEqual("user", after_prepare["last_message"]["role"])
        self.assertIsNone(after_prepare["last_message"]["speaker_name"])
        self.assertEqual("hello everyone", after_prepare["last_message"]["content"])
        saved = asyncio.run(history.append_group_utterance(sid1, target["candidate_id"], b, "nice to meet you", (a, b), 1, self.db))
        asyncio.run(history.finish_group_round(sid1, target["candidate_id"], saved["revision"], self.db))
        listed = self.client.get("/group-sessions").json()["sessions"]
        self.assertEqual([sid1, sid2], [item["session_id"] for item in listed])
        self.assertEqual("assistant", listed[0]["last_message"]["role"])
        self.assertEqual(first["members"][1]["character"]["name"], listed[0]["last_message"]["speaker_name"])
        self.assertEqual("nice to meet you", listed[0]["last_message"]["content"])
        self.assertIsNone(listed[1]["last_message"])
        self.assertEqual(listed[0], self.client.get(f"/group-sessions/{sid1}").json())

    def test_rename_group_session_updates_title_and_enforces_boundaries(self):
        created = self.client.post("/group-sessions", json=self.payload).json()
        gid = created["session_id"]

        renamed = self.client.put(f"/group-sessions/{gid}/title", json={"title": "  深夜酒馆  "})
        self.assertEqual(200, renamed.status_code, renamed.text)
        self.assertEqual("深夜酒馆", renamed.json()["title"])
        self.assertEqual("深夜酒馆", self.client.get(f"/group-sessions/{gid}").json()["title"])
        self.assertEqual("深夜酒馆", self.client.get("/group-sessions").json()["sessions"][0]["title"])

        self.assertEqual(404, self.client.put("/group-sessions/999999/title", json={"title": "不存在"}).status_code)
        self.assertEqual(409, self.client.put("/group-sessions/10/title", json={"title": "单聊禁止"}).status_code)
        for bad in ({"title": "   "}, {"title": "a" * 51}, {"title": "ok", "extra": 1}):
            self.assertEqual(422, self.client.put(f"/group-sessions/{gid}/title", json=bad).status_code)

        lock = get_session_lock(gid)
        asyncio.run(lock.acquire())
        try:
            self.assertEqual(409, self.client.put(f"/group-sessions/{gid}/title", json={"title": "锁定冲突"}).status_code)
        finally:
            lock.release()
