"""群聊运行中编辑共同设定、成员暂离（静音）、动态增减与 2–5 人扩容回归测试。"""

import asyncio
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import text

from application.factory import create_app
from core.database import get_db
from core.models import (
    Character,
    CharacterPortrait,
    GroupContentItem,
    GroupContentVisibility,
    GroupInheritedMemorySnapshot,
    GroupRecallCard,
    GroupRound,
    GroupRoundCandidate,
    GroupRoundOperation,
    Session,
    SessionPersona,
)
from services.conversation.group import (
    call_snapshot,
    context_compression,
    context_service,
    director_service,
    history_service,
    operation_service,
    query_service,
    role_state_service,
    session_service as service,
    unit_protocol,
    unit_service,
)
from services.conversation.group.session_service import GroupMember, GroupSessionDraft
from services.conversation.session_access import SessionKindConflict
from services.media.group_portraits import update_group_portrait
from tests.support.group import operations as op_fixtures, session_service as session_fixtures


class GroupDynamicMembersTests(unittest.TestCase):
    def setUp(self):
        session_fixtures.GroupSessionFixture.setUp(self)
        self.db.add_all([
            Character(id=4, name="actor4", description="fixture", scenario="town", first_mes="hi 4"),
            Character(id=5, name="actor5", description="fixture", scenario="town", first_mes="hi 5"),
            Character(id=6, name="actor6", description="fixture", scenario="town", first_mes="hi 6"),
            CharacterPortrait(id=1001, character_id=1, name="A1", image_path="a1.png"),
            CharacterPortrait(id=4001, character_id=4, name="D1", image_path="d1.png"),
        ])
        self.db.commit()
        self.app = create_app()
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def _create_group(self, size=2, *, shared_setting="初始酒馆场景"):
        draft = GroupSessionDraft(
            members=tuple(GroupMember(i) for i in range(1, size + 1)),
            shared_setting=shared_setting,
        )
        return asyncio.run(service.create_group_session(draft, self.db))

    def test_capacity_expanded_to_two_through_five_and_rejects_six(self):
        for size in (4, 5):
            created = self._create_group(size=size)
            self.assertEqual(size, len(created["members"]))
            self.assertEqual(list(range(1, size + 1)), [m["slot"] for m in created["members"]])
            self.assertTrue(all(m["is_muted"] is False and m["left_at"] is None for m in created["members"]))
            pids = tuple(m["persona_id"] for m in created["members"])
            prepared = asyncio.run(history_service.prepare_group_round(created["session_id"], "大家好", pids, self.db))
            ctx = director_service.build_director_context(
                created["session_id"],
                self.db,
                candidate_id=prepared["candidate_id"],
                expected_revision=1,
                reply_target=True,
            )
            self.assertEqual(pids, ctx.eligible_ids)
            raw_vis = json.dumps({
                "recipients": [{"persona_id": pid, "decision": "visible"} for pid in pids]
            })
            self.assertEqual(pids, director_service.parse_visibility(raw_vis, pids).visible_to)
            raw_unit_vis = json.dumps({
                "units": [
                    {
                        "unit_index": 0,
                        "recipients": [{"persona_id": pid, "decision": "visible"} for pid in pids],
                    }
                ]
            })
            plan = unit_protocol.parse_unit_visibility(
                raw_unit_vis,
                (unit_protocol.ContentUnit("speech", "你好"),),
                pids,
                pids[0],
            )
            self.assertEqual((pids,), plan.audiences)

        with self.assertRaises(service.GroupSessionValidationError):
            self._create_group(size=6)

    def test_runtime_shared_setting_update_and_conflict_guard(self):
        created = self._create_group(size=2, shared_setting="旧场景：边境酒馆")
        sid = created["session_id"]
        pids = tuple(m["persona_id"] for m in created["members"])
        origin_before = self.db.get(SessionPersona, pids[0]).group_origin.initial_state_json

        updated = self.client.put(
            f"/group-sessions/{sid}/shared-setting",
            json={"shared_setting": "  新场景：暴雪山屋  "},
        )
        self.assertEqual(200, updated.status_code, updated.text)
        self.assertEqual("新场景：暴雪山屋", updated.json()["shared_setting"])
        self.assertEqual(0, self.db.get(Session, sid).group_revision)
        self.assertEqual(origin_before, self.db.get(SessionPersona, pids[0]).group_origin.initial_state_json)

        prepared = asyncio.run(history_service.prepare_group_round(sid, "看看窗外", pids, self.db))
        ctx = director_service.build_director_context(
            sid, self.db, candidate_id=prepared["candidate_id"], expected_revision=1, reply_target=True
        )
        self.assertIn("新场景：暴雪山屋", ctx.payload_json)
        member_ctx = context_service.build_member_context(
            sid, pids[0], prepared["candidate_id"], 1, self.db, preview=True
        )
        self.assertIn("新场景：暴雪山屋", member_ctx.messages_json)

        with patch("services.conversation.group.execution_scope.has_active_operation", return_value=True):
            busy = self.client.put(f"/group-sessions/{sid}/shared-setting", json={"shared_setting": "冲突"})
            self.assertEqual(409, busy.status_code)

    def test_member_mute_excludes_director_eligibility_and_blocks_all_muted_round(self):
        created = self._create_group(size=3)
        sid = created["session_id"]
        pids = tuple(m["persona_id"] for m in created["members"])

        mute_resp = self.client.put(f"/group-sessions/{sid}/members/{pids[1]}/mute", json={"is_muted": True})
        self.assertEqual(200, mute_resp.status_code, mute_resp.text)
        self.assertTrue(mute_resp.json()["is_muted"])

        prepared = asyncio.run(history_service.prepare_group_round(sid, "谁来回答我？", pids, self.db))
        ctx = director_service.build_director_context(
            sid, self.db, candidate_id=prepared["candidate_id"], expected_revision=1, reply_target=True
        )
        self.assertEqual((pids[0], pids[2]), ctx.eligible_ids)
        payload = json.loads(ctx.payload_json)
        self.assertEqual({}, payload["response_sources"][str(pids[1])])
        muted_entry = next(row for row in payload["members"] if row["persona_id"] == pids[1])
        self.assertTrue(muted_entry["is_muted"])
        messages = director_service.build_director_messages(ctx, "next_action", turn_policy=0)
        self.assertIn("is_muted=true", messages[0]["content"])

        # 即便触发 _trim_sources，静音成员也不能被加回 eligible_persona_ids
        trimmed_payload = json.loads(ctx.payload_json)
        director_service._trim_sources(trimmed_payload)
        self.assertEqual([pids[0], pids[2]], trimmed_payload["eligible_persona_ids"])

        # 在未确认失败候选上，全员静音阻止 send / regenerate / resume，且待发言者静音阻止 resume
        self.client.put(f"/group-sessions/{sid}/members/{pids[0]}/mute", json={"is_muted": True})
        self.client.put(f"/group-sessions/{sid}/members/{pids[2]}/mute", json={"is_muted": True})
        snap = call_snapshot.capture_group_calls(sid, self.db)
        encoded, fp = call_snapshot.persist_group_calls(snap, 4, set(pids))
        cand = self.db.get(GroupRoundCandidate, prepared["candidate_id"])
        item0 = self.db.query(GroupContentItem).filter_by(candidate_id=cand.id, sequence=0).one()
        unit_service._write_units(
            item0,
            unit_protocol.UnitPlan((unit_protocol.ContentUnit("user", start=0, end=len("谁来回答我？")),), (pids,)),
            set(pids),
            "谁来回答我？",
            self.db,
        )
        cand.protocol_version = 2
        cand.dispatch_version = 1
        cand.call_snapshot_json = encoded
        cand.provider_fingerprint = fp
        cand.checkpoint = "role_generation"
        cand.status = "failed"
        from core.models import GroupDispatch
        self.db.add(GroupDispatch(
            candidate_id=cand.id, session_id=sid, sequence=1, speaker_persona_id=pids[0],
            response_reference=f"item:{item0.id}", reason_code="direct_response",
            expected_revision=1, result_revision=2,
        ))
        cand.revision = 2
        self.db.commit()

        self.assertFalse(query_service.list_group_candidates(sid, prepared["round_id"], self.db)["candidates"][0]["can_resume"])
        with self.assertRaises(service.GroupSessionValidationError):
            asyncio.run(operation_service.accept_group_operation(
                sid, "00000000-0000-4000-8000-000000000010", "regenerate",
                self.db.get(Session, sid).group_revision, self.db,
                observed_round_id=prepared["round_id"], observed_candidate_id=cand.id,
                observed_candidate_revision=cand.revision, call_snapshot=snap,
            ))

        # 只恢复 pids[2]，但待发言者 pids[0] 仍静音 -> can_resume 仍为 False，resume 报 409/SessionKindConflict
        self.client.put(f"/group-sessions/{sid}/members/{pids[2]}/mute", json={"is_muted": False})
        self.assertFalse(query_service.list_group_candidates(sid, prepared["round_id"], self.db)["candidates"][0]["can_resume"])
        with self.assertRaises(SessionKindConflict):
            asyncio.run(operation_service.accept_group_operation(
                sid, "00000000-0000-4000-8000-000000000011", "resume",
                self.db.get(Session, sid).group_revision, self.db,
                observed_round_id=prepared["round_id"], observed_candidate_id=cand.id,
                observed_candidate_revision=cand.revision, target_candidate_id=cand.id,
                target_candidate_revision=cand.revision,
            ))

        # 恢复 pids[0] 后可恢复
        self.client.put(f"/group-sessions/{sid}/members/{pids[0]}/mute", json={"is_muted": False})
        self.assertTrue(query_service.list_group_candidates(sid, prepared["round_id"], self.db)["candidates"][0]["can_resume"])

    def test_add_archive_restore_members_preserve_history_portraits_and_compression_boundaries(self):
        created = self._create_group(size=2)
        sid = created["session_id"]
        pid1, pid2 = created["members"][0]["persona_id"], created["members"][1]["persona_id"]

        # 至少保留 2 名在场成员
        fail_leave = self.client.post(f"/group-sessions/{sid}/members/{pid2}/leave")
        self.assertEqual(422, fail_leave.status_code)

        # 第一轮对话与立绘快照（在扩容前发生）
        r1 = asyncio.run(history_service.prepare_group_round(sid, "第一轮", (pid1, pid2), self.db))
        asyncio.run(history_service.append_group_utterance(sid, r1["candidate_id"], pid1, "一轮发言", (pid1, pid2), 1, self.db))
        asyncio.run(history_service.finish_group_round(sid, r1["candidate_id"], 2, self.db))
        self.db.get(GroupRound, r1["round_id"]).confirmed_at = self.db.get(GroupRound, r1["round_id"]).created_at
        self.db.commit()

        # 加入第 3 名（single_snapshot）、第 4 名（card）、第 5 名（card），第 6 名被拒
        add3 = self.client.post(f"/group-sessions/{sid}/members", json={"character_id": 3, "origin": {"mode": "card"}})
        self.assertEqual(200, add3.status_code, add3.text)
        pid3 = add3.json()["members"][2]["persona_id"]
        self.assertEqual(3, add3.json()["members"][2]["slot"])
        self.assertIsNone(add3.json()["members"][2]["greeting_content"])

        # 已退场与加入之后，旧候选立绘与 candidate 详情不因新成员缺失键而报错
        cand_detail = query_service.get_group_candidate(sid, r1["round_id"], r1["candidate_id"], self.db)
        self.assertEqual(3, len(cand_detail["state_preview"]["members"]))
        self.assertEqual(3, len(query_service.get_group_portraits(sid, self.db)["members"]))

        # 新成员加入前的旧轮次不含新成员可见行，因此共享压缩自动跳过，防止泄露旧隐私历史
        snap_before_new = context_compression.group_context_snapshot(sid, 2, self.db)
        self.assertFalse(snap_before_new.eligible)

        # 扩容到 5 人，第 6 人拒绝
        self.assertEqual(200, self.client.post(f"/group-sessions/{sid}/members", json={"character_id": 4, "origin": {"mode": "card"}}).status_code)
        self.assertEqual(200, self.client.post(f"/group-sessions/{sid}/members", json={"character_id": 5, "origin": {"mode": "card"}}).status_code)
        add6 = self.client.post(f"/group-sessions/{sid}/members", json={"character_id": 6, "origin": {"mode": "card"}})
        self.assertEqual(422, add6.status_code)

        # 第 2 轮先做个失败候选，再令 pid3 退场，验证旧失败候选不可续接
        active_pids = tuple(director_service.guards.member_ids(sid, self.db))
        r2 = asyncio.run(history_service.prepare_group_round(sid, "第二轮", active_pids, self.db))
        call_snap = call_snapshot.capture_group_calls(sid, self.db)
        cand2 = self.db.get(GroupRoundCandidate, r2["candidate_id"])
        item2_0 = self.db.query(GroupContentItem).filter_by(candidate_id=cand2.id, sequence=0).one()
        unit_service._write_units(
            item2_0,
            unit_protocol.UnitPlan((unit_protocol.ContentUnit("user", start=0, end=len("第二轮")),), (active_pids,)),
            set(active_pids),
            "第二轮",
            self.db,
        )
        cand2.status = "failed"
        cand2.checkpoint = "next_action"
        cand2.dispatch_version = 1
        cand2.protocol_version = 2
        cand2.call_snapshot_json, cand2.provider_fingerprint = call_snapshot.persist_group_calls(
            call_snap, 4, set(active_pids)
        )
        self.db.commit()
        self.assertTrue(query_service.list_group_candidates(sid, r2["round_id"], self.db)["candidates"][0]["can_resume"])

        # 软退场 pid3
        leave3 = self.client.post(f"/group-sessions/{sid}/members/{pid3}/leave")
        self.assertEqual(200, leave3.status_code, leave3.text)
        m3 = next(m for m in leave3.json()["members"] if m["persona_id"] == pid3)
        self.assertIsNotNone(m3["left_at"])
        self.assertFalse(m3["is_muted"])
        # 成员变动后旧失败候选不可续接
        self.assertFalse(query_service.list_group_candidates(sid, r2["round_id"], self.db)["candidates"][0]["can_resume"])

        # 已退场成员不允许改立绘、状态、静音，也不允许通过 POST /members 重复新增
        self.assertEqual(422, self.client.put(f"/group-sessions/{sid}/members/{pid3}/mute", json={"is_muted": True}).status_code)
        self.assertEqual(422, self.client.post(f"/group-sessions/{sid}/members", json={"character_id": 3, "origin": {"mode": "card"}}).status_code)
        with self.assertRaises(service.GroupSessionValidationError):
            asyncio.run(update_group_portrait(sid, pid3, None, (self.db.get(Session, sid).group_revision, r2["round_id"], cand2.id, cand2.revision), self.db))
        with self.assertRaises(service.GroupSessionValidationError):
            asyncio.run(role_state_service.update_group_member_role_state(
                sid, pid3, {"characters": {"actor3": {"位置": "室外"}}},
                (self.db.get(Session, sid).group_revision, r2["round_id"], cand2.id, cand2.revision), self.db,
            ))

        # 已退场成员仍保留在导演 former_members 与历史记录中，并可读取个人历史
        r2_discard = self.db.get(GroupRound, r2["round_id"])
        r2_discard.discarded_at = r2_discard.created_at
        self.db.commit()
        ctx_idle = director_service.build_director_context(sid, self.db, reply_target=True)
        idle_payload = json.loads(ctx_idle.payload_json)
        self.assertEqual([pid3], [row["persona_id"] for row in idle_payload["former_members"]])
        self.assertNotIn(pid3, [row["persona_id"] for row in idle_payload["members"]])

        # 恢复 pid3，保留原 persona_id，且当空位已被第 6 个角色占满时拒绝恢复
        restore3 = self.client.post(f"/group-sessions/{sid}/members/{pid3}/restore")
        self.assertEqual(200, restore3.status_code, restore3.text)
        restored_m3 = next(m for m in restore3.json()["members"] if m["persona_id"] == pid3)
        self.assertIsNone(restored_m3["left_at"])

        # 再让 pid3 退场，加入 actor6 填满 5 人，然后尝试恢复 pid3 应报 422
        self.assertEqual(200, self.client.post(f"/group-sessions/{sid}/members/{pid3}/leave").status_code)
        add6_ok = self.client.post(f"/group-sessions/{sid}/members", json={"character_id": 6, "origin": {"mode": "card"}})
        self.assertEqual(200, add6_ok.status_code, add6_ok.text)
        # 槽位单调递增（跳过旧槽位 3，分配 slot 6）
        self.assertEqual(6, add6_ok.json()["members"][-1]["slot"])
        restore_full = self.client.post(f"/group-sessions/{sid}/members/{pid3}/restore")
        self.assertEqual(422, restore_full.status_code)
        self.assertEqual([], self.db.execute(text("PRAGMA foreign_key_check")).all())

    def test_add_member_single_snapshot_and_session_kind_isolation(self):
        created = self._create_group(size=2)
        sid = created["session_id"]
        pid1 = created["members"][0]["persona_id"]
        # 角色 1 已在群里，先让角色 1 不在场 -> 换成角色 2 & 3 创建再导入角色 1 的单聊 10
        created2 = asyncio.run(service.create_group_session(GroupSessionDraft((GroupMember(2), GroupMember(3))), self.db))
        sid2 = created2["session_id"]
        added = self.client.post(
            f"/group-sessions/{sid2}/members",
            json={"character_id": 1, "origin": {"mode": "single_snapshot", "session_id": 10}},
        )
        self.assertEqual(200, added.status_code, added.text)
        imported_member = added.json()["members"][-1]
        self.assertEqual("single_snapshot", imported_member["origin"]["mode"])
        self.assertEqual(2, imported_member["origin"]["inherited_memory_count"])
        self.assertEqual(37, imported_member["state"]["affection_score"])

        # 单聊 ID 隔离校验：所有新接口均返回 409
        self.assertEqual(409, self.client.put("/group-sessions/10/shared-setting", json={"shared_setting": "x"}).status_code)
        self.assertEqual(409, self.client.put("/group-sessions/10/members/100/mute", json={"is_muted": True}).status_code)
        self.assertEqual(409, self.client.post("/group-sessions/10/members", json={"character_id": 4, "origin": {"mode": "card"}}).status_code)
        self.assertEqual(409, self.client.post("/group-sessions/10/members/100/leave").status_code)
        self.assertEqual(409, self.client.post("/group-sessions/10/members/100/restore").status_code)
        # origin.session_id 传入群聊 ID 返回 409
        self.assertEqual(
            409,
            self.client.post(
                f"/group-sessions/{sid2}/members",
                json={"character_id": 4, "origin": {"mode": "single_snapshot", "session_id": sid}},
            ).status_code,
        )
        # 正常删除群聊不破坏原单聊
        self.assertEqual(200, self.client.post(f"/group-sessions/{sid2}/delete").status_code)
        self.assertIsNotNone(self.db.get(Session, 10))

    def test_archived_member_memories_readonly_finish_resume_and_history_warning_suppression(self):
        from core.models import GroupMemoryCapture
        created = self._create_group(size=3)
        sid = created["session_id"]
        pid1, pid2, pid3 = [m["persona_id"] for m in created["members"]]

        # 第一轮确认并给 pid3 生成一张群内本地记忆卡
        r1 = asyncio.run(history_service.prepare_group_round(sid, "第一轮", (pid1, pid2, pid3), self.db))
        asyncio.run(history_service.append_group_utterance(sid, r1["candidate_id"], pid1, "酒馆下雨", (pid1, pid2, pid3), 1, self.db))
        asyncio.run(history_service.finish_group_round(sid, r1["candidate_id"], 2, self.db))
        r1_row = self.db.get(GroupRound, r1["round_id"])
        r1_row.confirmed_at = r1_row.created_at
        cap = GroupMemoryCapture(
            session_id=sid,
            round_id=r1["round_id"],
            candidate_id=r1["candidate_id"],
            persona_id=pid3,
            cards_json=json.dumps([
                {"content": "旧事实", "memory_type": "fact", "temporal_status": "current", "ref": "1:0"}
            ], ensure_ascii=False),
        )
        self.db.add(cap)
        self.db.commit()
        card = self.db.query(GroupRecallCard).filter_by(capture_id=cap.id, slot=0).one()

        # pid3 退场后，群内本地记忆仅只读，编辑和删除均返回 409
        self.assertEqual(200, self.client.post(f"/group-sessions/{sid}/members/{pid3}/leave").status_code)
        edit_archived = self.client.put(f"/group-sessions/{sid}/members/{pid3}/memories/{card.id}", json={"content": "新内容"})
        self.assertEqual(409, edit_archived.status_code)
        self.assertIn("只读归档", edit_archived.json()["detail"])
        delete_archived = self.client.post(f"/group-sessions/{sid}/members/{pid3}/memories/{card.id}/delete")
        self.assertEqual(409, delete_archived.status_code)
        self.assertIn("只读归档", delete_archived.json()["detail"])
        # 恢复归队后重新允许编辑
        self.assertEqual(200, self.client.post(f"/group-sessions/{sid}/members/{pid3}/restore").status_code)
        self.assertEqual(
            200,
            self.client.put(f"/group-sessions/{sid}/members/{pid3}/memories/{card.id}", json={"content": "新内容"}).status_code,
        )

        # 新成员 actor4 中途加入后读取历史（包含入群前的第 1 轮），不应触发“缺失知情记录”误报警告
        add4 = self.client.post(f"/group-sessions/{sid}/members", json={"character_id": 4, "origin": {"mode": "card"}})
        self.assertEqual(200, add4.status_code, add4.text)
        pid4 = add4.json()["members"][-1]["persona_id"]
        active_pids = tuple(director_service.guards.member_ids(sid, self.db))
        snap = call_snapshot.capture_group_calls(sid, self.db)
        r2 = asyncio.run(history_service.prepare_group_round(sid, "第二轮", active_pids, self.db))
        cand2 = self.db.get(GroupRoundCandidate, r2["candidate_id"])
        item2_0 = self.db.query(GroupContentItem).filter_by(candidate_id=cand2.id, sequence=0).one()
        unit_service._write_units(
            item2_0,
            unit_protocol.UnitPlan((unit_protocol.ContentUnit("user", start=0, end=len("第二轮")),), (active_pids,)),
            set(active_pids),
            "第二轮",
            self.db,
        )
        cand2.protocol_version = 2
        cand2.dispatch_version = 1
        cand2.call_snapshot_json, cand2.provider_fingerprint = call_snapshot.persist_group_calls(
            snap, 4, set(active_pids)
        )
        self.db.commit()

        with patch("services.conversation.group.history_projection.logger.warning") as warn_mock:
            rows_for_4 = history_service.get_member_history(sid, pid4, cand2.id, 10, self.db)
            self.assertEqual(["第二轮"], [r.content for r in rows_for_4])
            warn_mock.assert_not_called()

        # checkpoint == "finish" 时即使全员暂离，依然允许 0 模型调用收尾恢复
        cand2.checkpoint = "finish"
        cand2.finish_reason = "wait_user"
        cand2.status = "failed"
        self.db.commit()
        for pid in active_pids:
            self.assertEqual(200, self.client.put(f"/group-sessions/{sid}/members/{pid}/mute", json={"is_muted": True}).status_code)
        self.assertTrue(query_service.list_group_candidates(sid, r2["round_id"], self.db)["candidates"][0]["can_resume"])
        resumed = asyncio.run(operation_service.accept_group_operation(
            sid,
            "00000000-0000-4000-8000-000000000099",
            "resume",
            self.db.get(Session, sid).group_revision,
            self.db,
            observed_round_id=r2["round_id"],
            observed_candidate_id=cand2.id,
            observed_candidate_revision=cand2.revision,
            target_candidate_id=cand2.id,
            target_candidate_revision=cand2.revision,
        ))
        self.assertEqual("resume", resumed["accepted"]["kind"])
