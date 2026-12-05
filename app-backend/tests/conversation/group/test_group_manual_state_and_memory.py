"""群聊成员角色状态手动修正与群内本地记忆编辑/删除回归；只用临时库与 Mock 向量集合。"""
import asyncio
from dataclasses import replace
from datetime import datetime
import json
import unittest
from unittest.mock import MagicMock, patch

from core.models import (
    GroupInheritedMemorySnapshot,
    GroupMemoryCapture,
    GroupRecallCard,
    GroupRound,
    GroupRoundCandidate,
    OutboxJob,
    SessionPersona,
)
from services.conversation.group import query_service as queries
from services.conversation.group.role_state_service import update_group_member_role_state
from services.conversation.group.session_service import GroupSessionNotFound, GroupSessionValidationError
from services.conversation.session_access import SessionKindConflict
from services.memory.group_memory_index import sync_group_card, unified_memories
from services.memory.group_memory_view import delete_member_memory, update_member_memory
from tests.support.group import operations as fixtures


class GroupManualStateTests(unittest.TestCase):
    group = fixtures.GroupOperationFixture.group
    command = fixtures.GroupOperationFixture.command
    calls = fixtures.GroupOperationFixture.calls
    settle = fixtures.GroupOperationFixture.settle

    def setUp(self):
        fixtures.GroupOperationFixture.setUp(self)
        self.sid, self.ids = self.group()

    def _expected(self):
        state = queries.get_group_portraits(self.sid, self.db)["current"]
        latest = state["latest"] or {}
        return (
            state["group_revision"],
            latest.get("round_id"),
            latest.get("candidate_id"),
            latest.get("candidate_revision"),
        )

    def _edit(self, persona_id, patch_data, expected=None):
        return asyncio.run(
            update_group_member_role_state(
                self.sid,
                persona_id,
                patch_data,
                expected if expected is not None else self._expected(),
                self.db,
            )
        )

    def test_pre_round_edit_updates_base_without_mutating_origin_and_replays_into_round(self):
        a = self.ids[0]
        member = self.db.get(SessionPersona, a)
        actor_name = member.character.name
        origin_json = member.group_origin.initial_state_json

        res = self._edit(
            a,
            {"scene": "酒馆门口", "characters": {actor_name: {"posture": "抱着手臂"}}},
        )
        self.assertEqual("酒馆门口", res["state"]["scene"])
        self.assertEqual("抱着手臂", res["state"]["characters"][actor_name]["posture"])
        self.assertEqual(1, res["group_revision"])
        self.assertIsNone(res["candidate_revision"])

        self.db.expire_all()
        member = self.db.get(SessionPersona, a)
        self.assertEqual(origin_json, member.group_origin.initial_state_json)
        self.assertEqual("酒馆门口", json.loads(member.role_state_base)["scene"])

        # 版本陈旧、字段非法与跨群成员校验
        with self.assertRaises(SessionKindConflict):
            self._edit(a, {"scene": "过期版本"}, expected=(0, None, None, None))
        with self.assertRaises(GroupSessionValidationError):
            self._edit(a, {"scene": "x" * 350})
        other_sid, other_ids = self.group()
        with self.assertRaises(GroupSessionNotFound):
            self._edit(other_ids[0], {"scene": "越界"})

        # 发起第 1 轮：生成中禁止修改，且起始基准重放进新候选状态预览
        r1 = self.command(self.sid)
        with self.assertRaises(SessionKindConflict):
            self._edit(a, {"scene": "生成中不可改"})
        self.settle(r1)
        preview = queries.get_group_candidate(self.sid, r1["accepted"]["round_id"], r1["accepted"]["candidate_id"], self.db)
        a_preview = next(m for m in preview["state_preview"]["members"] if m["persona_id"] == a)
        self.assertEqual("酒馆门口", a_preview["role_state"]["scene"])
        self.assertEqual("抱着手臂", a_preview["role_state"]["characters"][actor_name]["posture"])

    def test_candidate_manual_tombstones_sibling_switch_cross_round_and_discard(self):
        a = self.ids[0]
        actor_name = self.db.get(SessionPersona, a).character.name
        self._edit(a, {"scene": "酒馆门口", "characters": {actor_name: {"posture": "抱着手臂"}}})

        first = self.command(self.sid)
        self.settle(first)
        r1_id = first["accepted"]["round_id"]
        c1_id = first["accepted"]["candidate_id"]

        # 修改候选 1，并使用 null 清除 posture 墓碑
        edited = self._edit(
            a,
            {"scene": "屋顶钟楼", "characters": {actor_name: {"posture": None, "location": "窗沿"}}},
        )
        self.assertEqual("屋顶钟楼", edited["state"]["scene"])
        self.assertNotIn("posture", edited["state"]["characters"][actor_name])
        self.assertEqual("窗沿", edited["state"]["characters"][actor_name]["location"])

        # 重生成候选 2 不继承同轮候选 1 的人工修改
        second = self.command(self.sid, kind="regenerate", call_snapshot=replace(self.calls(self.ids), shared_chat=True))
        self.settle(second)
        c2_id = second["accepted"]["candidate_id"]
        self.command(self.sid, kind="select", target_candidate_id=c2_id,
                     target_candidate_revision=self.db.get(GroupRoundCandidate, c2_id).revision)
        c2_preview = queries.get_group_candidate(self.sid, r1_id, c2_id, self.db)
        c2_a = next(m for m in c2_preview["state_preview"]["members"] if m["persona_id"] == a)
        self.assertEqual("酒馆门口", c2_a["role_state"]["scene"])
        self.assertEqual("抱着手臂", c2_a["role_state"]["characters"][actor_name]["posture"])

        # 切回候选 1，再开启第 2 轮（确认第 1 轮），确认第 2 轮重放候选 1 的人工状态与清除墓碑
        self.command(self.sid, kind="select", target_candidate_id=c1_id,
                     target_candidate_revision=self.db.get(GroupRoundCandidate, c1_id).revision)
        r2 = self.command(self.sid)
        self.settle(r2)
        r2_preview = queries.get_group_candidate(self.sid, r2["accepted"]["round_id"], r2["accepted"]["candidate_id"], self.db)
        r2_a = next(m for m in r2_preview["state_preview"]["members"] if m["persona_id"] == a)
        self.assertEqual("屋顶钟楼", r2_a["role_state"]["scene"])
        self.assertNotIn("posture", r2_a["role_state"]["characters"][actor_name])
        self.assertEqual("窗沿", r2_a["role_state"]["characters"][actor_name]["location"])

        # 撤回第 2 轮后恢复至已确认的第 1 轮状态，此时最新轮已确认，不允许再改状态
        self.command(self.sid, kind="discard")
        r1_preview = queries.get_group_candidate(self.sid, r1_id, c1_id, self.db)
        a_view = next(m for m in r1_preview["state_preview"]["members"] if m["persona_id"] == a)
        self.assertEqual("屋顶钟楼", a_view["role_state"]["scene"])
        with self.assertRaises(SessionKindConflict):
            self._edit(a, {"scene": "已确认轮不可改"})


class GroupManualMemoryEditDeleteTests(unittest.TestCase):
    group = fixtures.GroupOperationFixture.group
    command = fixtures.GroupOperationFixture.command
    calls = fixtures.GroupOperationFixture.calls
    settle = fixtures.GroupOperationFixture.settle

    def setUp(self):
        fixtures.GroupOperationFixture.setUp(self)
        self.sid, self.ids = self.group()

    def _seed_cards(self):
        a, b = self.ids
        snap = GroupInheritedMemorySnapshot(
            persona_id=a,
            content="继承快照记忆",
            memory_type="fact",
            importance_score=3.0,
            temporal_status="current",
            source_memory_id=1,
            source_persona_id=100,
            captured_at=datetime.utcnow(),
            content_fingerprint="fp-snap-1",
        )
        self.db.add(snap)
        self.db.flush()
        inherited = self.db.query(GroupRecallCard).filter_by(snapshot_id=snap.id).one()

        r1 = GroupRound(session_id=self.sid, round_index=1, user_content="u1", confirmed_at=datetime.utcnow())
        self.db.add(r1)
        self.db.flush()
        c1 = GroupRoundCandidate(session_id=self.sid, round_id=r1.id, version=1, status="awaiting_confirmation", checkpoint="done")
        self.db.add(c1)
        self.db.flush()
        r1.selected_candidate_id = c1.id

        cap1 = GroupMemoryCapture(
            session_id=self.sid,
            round_id=r1.id,
            candidate_id=c1.id,
            persona_id=a,
            cards_json=json.dumps([{"content": "被替代旧卡 钥匙在抽屉", "memory_type": "fact", "temporal_status": "current"}], ensure_ascii=False),
        )
        self.db.add(cap1)
        self.db.flush()
        old_card = self.db.query(GroupRecallCard).filter_by(capture_id=cap1.id).one()

        r2 = GroupRound(session_id=self.sid, round_index=2, user_content="u2", confirmed_at=datetime.utcnow())
        self.db.add(r2)
        self.db.flush()
        c2 = GroupRoundCandidate(session_id=self.sid, round_id=r2.id, version=1, status="awaiting_confirmation", checkpoint="done")
        self.db.add(c2)
        self.db.flush()
        r2.selected_candidate_id = c2.id

        cap2 = GroupMemoryCapture(
            session_id=self.sid,
            round_id=r2.id,
            candidate_id=c2.id,
            persona_id=a,
            cards_json=json.dumps(
                [{"content": "旧卡正文 钥匙已交给青鹭", "memory_type": "fact", "temporal_status": "current", "replaces_id": old_card.id}],
                ensure_ascii=False,
            ),
        )
        cap_other = GroupMemoryCapture(
            session_id=self.sid,
            round_id=r2.id,
            candidate_id=c2.id,
            persona_id=b,
            cards_json=json.dumps([{"content": "乙的记忆", "memory_type": "fact", "temporal_status": "current"}], ensure_ascii=False),
        )
        r3 = GroupRound(session_id=self.sid, round_index=3, user_content="u3", confirmed_at=None)
        self.db.add_all([cap2, cap_other, r3])
        self.db.flush()
        c3 = GroupRoundCandidate(session_id=self.sid, round_id=r3.id, version=1, status="awaiting_confirmation", checkpoint="done")
        self.db.add(c3)
        self.db.flush()
        r3.selected_candidate_id = c3.id
        cap_unconfirmed = GroupMemoryCapture(
            session_id=self.sid,
            round_id=r3.id,
            candidate_id=c3.id,
            persona_id=a,
            cards_json=json.dumps([{"content": "未确认轮次记忆", "memory_type": "fact", "temporal_status": "current"}], ensure_ascii=False),
        )
        self.db.add(cap_unconfirmed)
        self.db.flush()

        active_card = self.db.query(GroupRecallCard).filter_by(capture_id=cap2.id).one()
        active_card.parts_json = json.dumps(
            [{"start": 0, "end": 12, "text": "旧卡正文 钥匙已交给青鹭", "kind": "statement"}],
            ensure_ascii=False,
        )
        active_card.indexed = True
        other_member_card = self.db.query(GroupRecallCard).filter_by(capture_id=cap_other.id).one()
        unconfirmed_card = self.db.query(GroupRecallCard).filter_by(capture_id=cap_unconfirmed.id).one()
        self.db.commit()

        # 清空触发器生成的初始 Outbox 任务，仅验证手工编辑与删除入队
        self.db.query(OutboxJob).delete()
        self.db.commit()
        return inherited, old_card, active_card, other_member_card, unconfirmed_card, cap2

    def test_edit_and_delete_local_card_preserves_parts_enqueues_outbox_and_guards_readonly(self):
        a, _b = self.ids
        inherited, old_card, active_card, other_member_card, unconfirmed_card, cap = self._seed_cards()
        orig_parts = active_card.parts_json
        orig_capture_cards = cap.cards_json

        # 校验只读保护与异常分支
        with self.assertRaises(GroupSessionValidationError):
            asyncio.run(update_member_memory(self.sid, a, active_card.id, "   ", self.db))
        for forbidden_id in (inherited.id, old_card.id, unconfirmed_card.id):
            with self.assertRaises(SessionKindConflict):
                asyncio.run(update_member_memory(self.sid, a, forbidden_id, "不可改", self.db))
            with self.assertRaises(SessionKindConflict):
                asyncio.run(delete_member_memory(self.sid, a, forbidden_id, self.db))
        with self.assertRaises(GroupSessionNotFound):
            asyncio.run(update_member_memory(self.sid, a, other_member_card.id, "他人卡片", self.db))

        # 活动操作期间禁止修改/删除
        busy = self.command(self.sid)
        with self.assertRaises(SessionKindConflict):
            asyncio.run(update_member_memory(self.sid, a, active_card.id, "忙碌拦截", self.db))
        self.settle(busy)
        self.command(self.sid, kind="discard")

        # 编辑有效本地卡片：保留 parts_json 与 cards_json，更新视图/召回并入队 sync_group_card
        updated = asyncio.run(update_member_memory(self.sid, a, active_card.id, "钥匙已转交给白露", self.db))
        self.assertEqual("钥匙已转交给白露", updated["memory"]["content"])
        self.assertFalse(updated["memory"]["indexed"])

        self.db.expire_all()
        refreshed = self.db.get(GroupRecallCard, active_card.id)
        self.assertEqual("钥匙已转交给白露", refreshed.manual_content)
        self.assertEqual(orig_parts, refreshed.parts_json)
        self.assertEqual(orig_capture_cards, self.db.get(GroupMemoryCapture, cap.id).cards_json)

        jobs = self.db.query(OutboxJob).filter_by(task_type="sync_group_card").all()
        self.assertEqual([{"id": active_card.id}], [json.loads(j.payload) for j in jobs])

        listed = queries.get_member_memories(self.sid, a, self.db, limit=20)
        active_item = next(item for item in listed["items"] if item["id"] == active_card.id)
        self.assertEqual("钥匙已转交给白露", active_item["content"])

        ceiling = self.db.query(GroupRecallCard.id).order_by(GroupRecallCard.id.desc()).first()[0]
        recalled = unified_memories(a, 5, ceiling, ["白露"], self.db, {}, facts=True)
        self.assertTrue(any(row["content"] == "钥匙已转交给白露" for row in recalled))

        # sync_group_card 同步 Chroma upsert 后置 indexed=True
        fake_collection = MagicMock()
        fake_client = MagicMock()
        fake_client.get_or_create_collection.return_value = fake_collection
        fake_client.get_collection.return_value = fake_collection
        with patch("services.infrastructure.clients.get_chroma_client", return_value=fake_client), \
             patch("services.infrastructure.clients.get_embedding_function", return_value=MagicMock()):
            sync_group_card(active_card.id, self.sessions)
        fake_collection.upsert.assert_called_once()
        self.assertEqual([f"gc_{active_card.id}"], fake_collection.upsert.call_args.kwargs["ids"])
        self.assertEqual(["钥匙已转交给白露"], fake_collection.upsert.call_args.kwargs["documents"])
        self.db.expire_all()
        self.assertTrue(self.db.get(GroupRecallCard, active_card.id).indexed)

        # 软删除并触发 Chroma 清理
        deleted = asyncio.run(delete_member_memory(self.sid, a, active_card.id, self.db))
        self.assertEqual({"deleted_memory_id": active_card.id, "persona_id": a}, deleted)
        self.db.expire_all()
        self.assertIsNotNone(self.db.get(GroupRecallCard, active_card.id).deleted_at)
        self.assertEqual(2, self.db.query(OutboxJob).filter_by(task_type="sync_group_card").count())
        self.assertEqual([], unified_memories(a, 5, ceiling, ["白露"], self.db, {}, facts=True))
        after_list = queries.get_member_memories(self.sid, a, self.db, limit=20)
        self.assertNotIn(active_card.id, [item["id"] for item in after_list["items"]])

        with patch("services.infrastructure.clients.get_chroma_client", return_value=fake_client), \
             patch("services.infrastructure.clients.get_embedding_function", return_value=MagicMock()):
            sync_group_card(active_card.id, self.sessions)
        fake_collection.delete.assert_called_once_with(ids=[f"gc_{active_card.id}"])

        with self.assertRaises(GroupSessionNotFound):
            asyncio.run(delete_member_memory(self.sid, a, active_card.id, self.db))

    def test_manual_edit_clears_prior_replaces_part_and_freezes_single_part(self):
        a = self.ids[0]
        r1 = GroupRound(session_id=self.sid, round_index=1, user_content="u1", confirmed_at=datetime.utcnow())
        self.db.add(r1)
        self.db.flush()
        c1 = GroupRoundCandidate(session_id=self.sid, round_id=r1.id, version=1, status="awaiting_confirmation", checkpoint="done")
        self.db.add(c1)
        self.db.flush()
        r1.selected_candidate_id = c1.id

        cap1 = GroupMemoryCapture(
            session_id=self.sid,
            round_id=r1.id,
            candidate_id=c1.id,
            persona_id=a,
            cards_json=json.dumps(
                [{"content": "旧的前半，未变后半", "memory_type": "fact", "temporal_status": "current", "claim_kind": "narration"}],
                ensure_ascii=False,
            ),
        )
        self.db.add(cap1)
        self.db.flush()
        card1 = self.db.query(GroupRecallCard).filter_by(capture_id=cap1.id).one()
        card1.parts_json = json.dumps([{"start": 0, "end": 5}, {"start": 5, "end": 10}])

        r2 = GroupRound(session_id=self.sid, round_index=2, user_content="u2", confirmed_at=datetime.utcnow())
        self.db.add(r2)
        self.db.flush()
        c2 = GroupRoundCandidate(session_id=self.sid, round_id=r2.id, version=1, status="awaiting_confirmation", checkpoint="done")
        self.db.add(c2)
        self.db.flush()
        r2.selected_candidate_id = c2.id

        cap2 = GroupMemoryCapture(
            session_id=self.sid,
            round_id=r2.id,
            candidate_id=c2.id,
            persona_id=a,
            cards_json=json.dumps(
                [{
                    "content": "新的前半段替代内容",
                    "memory_type": "fact",
                    "temporal_status": "current",
                    "claim_kind": "narration",
                    "replaces_part": {"card_id": card1.id, "start": 0, "end": 5, "mode": "correct"},
                }],
                ensure_ascii=False,
            ),
        )
        self.db.add(cap2)
        self.db.commit()

        # 手工改写为 5 字文本时，不应被原 [0,5] replaces_part 误判失效
        asyncio.run(update_member_memory(self.sid, a, card1.id, "新内容五字", self.db))
        listed = queries.get_member_memories(self.sid, a, self.db, limit=20)
        entry = next(item for item in listed["items"] if item["id"] == card1.id)
        self.assertFalse(entry["is_superseded"])
        self.assertEqual("新内容五字", entry["content"])

        ceiling = self.db.query(GroupRecallCard.id).order_by(GroupRecallCard.id.desc()).first()[0]
        recalled = unified_memories(a, 5, ceiling, ["新内容五字"], self.db, {}, include_ids=True, facts=True)
        hit = next(row for row in recalled if row["id"] == card1.id)
        self.assertEqual("新内容五字", hit["content"])
        self.assertTrue(hit["parts_frozen"])

        # 改写为多子句文本时，仍保持 parts_frozen=True，防止触发复合旧卡拆分锁死
        multi_clause = "钥匙在抽屉里，明天交给青鹭。"
        asyncio.run(update_member_memory(self.sid, a, card1.id, multi_clause, self.db))
        recalled2 = unified_memories(a, 5, ceiling, ["抽屉", "青鹭"], self.db, {}, include_ids=True, facts=True)
        hit2 = next(row for row in recalled2 if row["id"] == card1.id)
        self.assertEqual(multi_clause, hit2["content"])
        self.assertTrue(hit2["parts_frozen"])
