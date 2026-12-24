"""公开回合确认、成员证据过滤、持久任务重试和删除竞态。"""
from tests.support.group.memory_capture import GroupCaptureFixture
import asyncio
import json
import unittest
from datetime import datetime

from application.group_runtime import group_runtime
from core.models import GroupMemberInsight, GroupMemoryCapture, GroupRoundCandidate
from services.memory.group_member_insights import validated_insights
from services.memory.group_memory_capture import process_one_capture
from services.conversation.group import session_service as groups
from tests.support.group import background as fixtures


class GroupCaptureTests(GroupCaptureFixture, unittest.TestCase):
    def test_only_confirmed_selected_evidence_and_silent_listeners(self):
        self.confirm()
        seen = {}
        def extract(evidence):
            seen[evidence["persona_id"]] = [row["text"] for row in evidence["records"]]
            row = evidence["records"][0]
            return {"insights": [], "cards": [{"ref": row["ref"], "quote": row["text"], "content": "铜铃在大厅。",
                               "memory_type": "fact", "temporal_status": "current"}]}
        self.assertTrue(self.process(extract))
        self.assertTrue(self.process(extract))
        self.assertFalse(self.process(extract))
        self.assertEqual(["铜铃放在大厅。", "甲另有密信。", "已采用对白"], seen[self.ids[0]])
        self.assertEqual(["铜铃放在大厅。", "已采用对白"], seen[self.ids[1]])
        self.db.expire_all()
        for job in self.db.query(GroupMemoryCapture):
            self.assertEqual(1, len(json.loads(job.cards_json)))
            self.assertEqual(1, job.attempts)

    def test_invalid_evidence_retries_and_delete_cannot_restore_results(self):
        self.confirm()
        def invalid(evidence, correction=None):
            return {"insights": [], "cards": [{"ref": "foreign", "quote": "秘密", "content": "杜撰",
                               "memory_type": "fact", "temporal_status": "unknown"}]}
        self.assertTrue(self.process(invalid))
        job = self.db.query(GroupMemoryCapture).filter_by(error_code="extraction_failed").one()
        self.assertIsNone(job.cards_json)
        job.run_after = datetime(2000, 1, 1)
        self.db.commit()
        self.assertTrue(self.process(lambda _: {"insights": [], "cards": []}))
        self.db.refresh(job)
        self.assertEqual((2, "[]", None), (job.attempts, job.cards_json, job.error_code))
        def delete_while_running(_):
            asyncio.run(groups.delete_group_session(self.sid, self.db))
            return {"insights": [], "cards": []}
        self.assertTrue(self.process(delete_while_running))
        self.assertEqual(0, self.db.query(GroupMemoryCapture).count())

    def test_expired_attempt_cannot_replace_newer_cards(self):
        self.confirm()

        def late_result(evidence):
            with self.sessions() as other:
                job = other.query(GroupMemoryCapture).filter_by(persona_id=evidence["persona_id"]).one()
                job.run_after = datetime(2000, 1, 1)
                other.commit()
                self.assertTrue(process_one_capture(other, extract=lambda _: {"insights": [], "cards": []}))
            row = evidence["records"][0]
            return {"insights": [{"target": "self", "ref": row["ref"], "quote": row["text"], "content": "过期印象"}],
                    "cards": [{"ref": row["ref"], "quote": row["text"], "content": "过期回应",
                               "memory_type": "fact", "temporal_status": "unknown"}]}

        self.assertTrue(self.process(late_result))
        job = self.db.query(GroupMemoryCapture).filter_by(attempts=2).one()
        self.assertEqual("[]", job.cards_json)
        self.assertEqual(0, self.db.query(GroupMemberInsight).count())

    def test_correction_reuses_personal_evidence_and_saves_only_revised_result(self):
        self.confirm()
        attempts = []
        def extract(evidence, correction=None):
            attempts.append(evidence)
            row = evidence["records"][0]
            if correction:
                previous, reason = correction
                self.assertEqual("不存在的原文", previous["insights"][0]["quote"])
                self.assertIn("第 1 条", reason)
            return {"cards": [], "insights": [{"target": "self", "ref": row["ref"],
                    "quote": row["text"] if correction else "不存在的原文", "content": "我记下了铜铃的位置"}]}
        self.assertTrue(self.process(extract))
        self.assertEqual(2, len(attempts))
        self.assertEqual(attempts[0], attempts[1])
        saved = self.db.query(GroupMemberInsight).one()
        self.assertEqual("铜铃放在大厅。", saved.quote)

    def test_confirmed_growth_reaches_only_owners_later_candidate(self):
        from services.memory.group_member_insights import member_insights
        from core.models import GroupRound
        self.confirm()
        # 上一轮已经确认，正在等待重试的下一轮候选先于提纯结果创建。
        original = self.db.query(GroupRoundCandidate).order_by(GroupRoundCandidate.id.desc()).first()
        def extract(evidence):
            private = evidence["persona_id"] == self.ids[0]
            record = evidence["records"][1 if private else -1]
            return {"cards": [], "insights": [{
                "ref": record["ref"], "quote": record["text"],
                "target": "self" if private else self.ids[0],
                "content": "我要藏好密信" if private else "我对说话人仍有戒心"}]}
        self.assertTrue(self.process(extract))
        self.assertTrue(self.process(extract))
        self.assertEqual([], member_insights(self.ids[0], self.db.get(GroupRound, original.round_id), original, self.db))
        model = fixtures.Model(self.ids, steps=3)
        async def generate(owner):
            receipt = await self.submit(self.sid, owner, model, kind="regenerate", max_steps=3)
            await self.drain(owner)
            candidate = self.db.get(GroupRoundCandidate, receipt["accepted"]["candidate_id"])
            self.assertEqual("awaiting_confirmation", candidate.status)
        with group_runtime(self.engine) as owner:
            asyncio.run(generate(owner))
        prompts = [json.dumps(params["messages"], ensure_ascii=False)
                   for stage, params in model.calls if stage == "role_generation"]
        self.assertEqual(3, len(prompts))
        self.assertIn("我要藏好密信", prompts[0])
        self.assertNotIn("说话人仍有戒心", prompts[0])
        self.assertIn("我对说话人仍有戒心", prompts[1])
        self.assertNotIn("我要藏好密信", prompts[1])
        self.assertNotIn("本人在群聊中形成的认识", prompts[2])
        for stage, params in model.calls:
            if stage != "role_generation":
                self.assertNotIn("我对说话人仍有戒心", str(params))
        asyncio.run(groups.delete_group_session(self.sid, self.db))
        self.assertEqual(0, self.db.query(GroupMemberInsight).count())

    def test_invalid_relationship_after_correction_preserves_verified_results(self):
        self.confirm()
        def extract(evidence, correction=None):
            row = evidence["records"][0]
            source = {"ref": row["ref"], "quote": row["text"], "content": "记住铜铃的位置"}
            return {"cards": [dict(source, memory_type="fact", temporal_status="current")],
                    "insights": [dict(source, target="self"), dict(source, target=9999)]}
        self.assertTrue(self.process(extract))
        finished = self.db.query(GroupMemoryCapture).filter_by(error_code="insights_filtered").one()
        self.assertEqual(1, len(json.loads(finished.cards_json)))
        insight = self.db.query(GroupMemberInsight).filter_by(capture_id=finished.id).one()
        self.assertEqual("cognition", insight.kind)

    def test_relationship_requires_direct_evidence_from_its_target(self):
        evidence = {"persona_id": 7, "records": [
            {"ref": "1:0", "kind": "speech", "speaker_id": None, "text": "我会留下"},
            {"ref": "2:0", "kind": "action", "speaker_id": 9, "text": "推开了门"}]}
        def impression(target, index):
            record = evidence["records"][index]
            return dict(target=target, ref=record["ref"], content="我开始相信对方", quote=record["text"])
        rows = validated_insights([impression("user", 0), impression("9", 1)], evidence)
        self.assertEqual([("user", None), ("member", 9)], [(r["kind"], r["target_persona_id"]) for r in rows])
        for target, index in (("user", 1), (9, 0), (7, 1), (77, 1)):
            with self.subTest(target=target, index=index), self.assertRaises(ValueError):
                validated_insights([impression(target, index)], evidence)
        evidence["records"][0]["kind"] = "fact"
        with self.assertRaises(ValueError):
            validated_insights([impression("user", 0)], evidence)


class StructuredInsightTests(unittest.TestCase):
    def setUp(self):
        self.other = dict(ref="8:0:0", speaker_id=9, kind="speech", sequence=1, text="我照纸回你：不开。")
        self.owner = dict(ref="9:0", speaker_id=7, kind="thought", sequence=2, text="这次我认同他的判断。")
        self.evidence = dict(schema_version=2, persona_id=7, records=[self.other, self.owner],
                             perspective={"previous_insights": []})
        self.reaction = dict(ref=self.owner["ref"], quote=self.owner["text"])
        self.row = dict(target=9, ref=self.other["ref"], quote=self.other["text"], content="我认同他这次的判断。")

    def test_listener_cannot_adopt_another_speakers_view_as_their_own(self):
        self.evidence["records"] = [self.other]
        for row in (self.row, dict(self.row, target="self"), dict(self.row, reaction=self.reaction),
                    dict(self.row, reaction=dict(ref=self.other["ref"], quote=self.other["text"]))):
            with self.subTest(row=row), self.assertRaises(ValueError):
                validated_insights([row], self.evidence)

    def test_relation_needs_later_verbatim_owner_reaction_and_direct_target(self):
        row = dict(self.row, reaction=self.reaction)
        own = dict(target="self", content="我重新审视了开闸规程。", **self.reaction)
        rows = validated_insights([row, own], self.evidence)
        self.assertEqual(["member", "cognition"], [r["kind"] for r in rows])
        self.assertEqual(9, rows[0]["target_persona_id"])
        for invalid in (dict(row, target="user"), dict(row, reaction=dict(self.reaction, quote="他值得信赖")),
                        dict(row, reaction=dict(ref=self.other["ref"], quote=self.other["text"]))):
            with self.subTest(row=invalid), self.assertRaises(ValueError):
                validated_insights([invalid], self.evidence)
        self.owner["sequence"] = 0
        with self.assertRaises(ValueError):
            validated_insights([row], self.evidence)

    def test_previous_cognition_cannot_be_recycled_as_a_new_relationship(self):
        old = "他把刮法记成规程，愿意照做。"
        self.evidence["perspective"]["previous_insights"] = [dict(kind="cognition", content=old)]
        copied = dict(self.row, content=old)
        with self.assertRaises(ValueError):
            validated_insights([copied], self.evidence)
        revised = dict(copied, content=" 他把刮法记成规程, 愿意照做", reaction=self.reaction)
        real = dict(self.row, reaction=self.reaction)
        rows = validated_insights([revised, real], self.evidence, skip_invalid=True)
        self.assertEqual([real["content"]], [r["content"] for r in rows])
        self.evidence["perspective"]["previous_insights"] = [dict(kind="member", persona_id=8, content=real["content"])]
        self.assertEqual(rows, validated_insights([real], self.evidence))

    def test_member_can_evaluate_another_members_spoken_plan(self):
        self.other.update(kind="plan", assertion_kind="plan", text="我准备把样票章刻到摇柄上。")
        row = dict(self.row, quote=self.other["text"], reaction=self.reaction)
        self.assertEqual(9, validated_insights([row], self.evidence)[0]["target_persona_id"])
        self.other["speaker_id"] = None
        with self.assertRaises(ValueError):
            validated_insights([dict(row, target="user")], self.evidence)
        self.other.update(speaker_id=9, kind="thought")
        with self.assertRaises(ValueError):
            validated_insights([row], self.evidence)

    def test_same_turn_copy_and_unrelated_speaker_do_not_replace_valid_insight(self):
        third = dict(self.owner, ref="10:0", speaker_id=8)
        self.evidence["records"].append(third)
        wrong = dict(self.row, reaction=dict(self.reaction, ref=third["ref"]))
        real = dict(self.row, reaction=self.reaction)
        copied = dict(target="self", content=self.row["content"], **self.reaction)
        valid = validated_insights([real], self.evidence)
        self.assertEqual(valid, validated_insights([wrong, real, copied], self.evidence, skip_invalid=True))
