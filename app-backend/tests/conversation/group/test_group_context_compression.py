"""共同群聊滚动上下文压缩的覆盖、降级、私密隔离与级联清理回归测试。"""

import asyncio
from datetime import datetime
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.config import settings
from core.models import ContextCheckpoint, GroupContentUnit, GroupContentVisibility, GroupRound
from application.group_runtime import group_runtime
from services.conversation.group import background_service as background
from services.conversation.group import context_compression as compression
from services.conversation.group import context_service as context_svc
from services.conversation.group import director_service as director
from services.conversation.group import history_service as history
from services.conversation.group.query_service import compile_member_prompt
from services.conversation.group.session_service import delete_group_session
from services.conversation.group import session_service as groups
from scripts.group_chat_prototype.worker import _response
from tests.support.group import background as fixtures


def _summary_response(content="众人约定明早一起前往边境酒馆。", finish_reason="stop"):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish_reason)])


class GroupContextCompressionTests(unittest.TestCase):
    group = fixtures.GroupBackgroundFixture.group
    observed = fixtures.GroupBackgroundFixture.observed
    drain = fixtures.GroupBackgroundFixture.drain
    candidate = fixtures.GroupBackgroundFixture.candidate

    def setUp(self):
        fixtures.GroupBackgroundFixture.setUp(self)
        patcher = patch.object(settings, "APP_COMPRESSION_MIN_BATCH_MESSAGES", 4)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _run_rounds(self, sid, ids, total_rounds, *, start=1):
        async def model(stage, parameters):
            if stage == "next_action":
                payload = json.loads(parameters["messages"][1]["content"])
                if any(row["count"] > 0 for row in payload["current_turn_counts"]):
                    return _response('{"action":"end","reason_code":"wait_user"}')
                speaker = ids[0]
                basis = list(payload["response_sources"][str(speaker)])[-1]
                return _response(json.dumps({"action": "speak", "speaker_persona_id": speaker,
                    "reason_code": "direct_response", "basis": basis}))
            return _response("<reply>共同确认了下一步行动。</reply><status emotion=\"认真\" affection_change=\"1\"/>")

        async def scenario(owner):
            receipt = None
            for idx in range(start, start + total_rounds):
                seen, revision = self.observed(sid)
                receipt = await background.submit_group_operation(
                    sid, str(uuid4()), "send", revision, self.db,
                    runtime=owner, call_model=model, user_content=f"第{idx}轮用户输入", model="fixture", **seen,
                )
                await self.drain(owner)
            return receipt

        with group_runtime(self.engine) as owner:
            return asyncio.run(scenario(owner))

    def test_first_batch_keeps_all_visible_originals_until_summary_is_saved(self):
        sid, ids = self.group()
        with patch.object(settings, "APP_CONTEXT_HISTORY_LIMIT", 10), patch.object(
                settings, "APP_COMPRESSION_MIN_BATCH_MESSAGES", 12):
            self._run_rounds(sid, ids, 10)
            provider = SimpleNamespace(generate_async=AsyncMock(side_effect=RuntimeError("offline")))
            for turn in (10, 12):
                if turn == 12:
                    self._run_rounds(sid, ids, 2, start=11)
                asyncio.run(compression.maybe_compress_group_context(
                    sid, turn, self.db, history_limit=10, llm_provider=provider))
                prompt = json.dumps(compile_member_prompt(sid, ids[0], self.db)["messages"], ensure_ascii=False)
                for idx in range(1, turn + 1):
                    self.assertIn(f"第{idx}轮用户输入", prompt)
            provider.generate_async.assert_awaited_once()

    def test_join_and_return_keep_distinct_visible_prefixes_and_reuse_shared_checkpoints(self):
        sid, ids = self.group()
        def compress(turn, summary):
            provider = SimpleNamespace(generate_async=AsyncMock(return_value=_summary_response(summary)))
            saved = asyncio.run(compression.maybe_compress_group_context(
                sid, turn, self.db, history_limit=4, llm_provider=provider))
            self.assertEqual(summary, saved)
            return json.loads(provider.generate_async.await_args.kwargs["messages"][1]["content"])

        def prompt(pid):
            return json.dumps(compile_member_prompt(sid, pid, self.db)["messages"], ensure_ascii=False)

        with patch.object(settings, "APP_CONTEXT_HISTORY_LIMIT", 4):
            self._run_rounds(sid, ids, 5)
            compress(5, "仅两人可见的旧摘要")
            added = asyncio.run(groups.add_group_member(sid, groups.GroupMember(3), self.db))
            third = added["members"][-1]["persona_id"]
            self._run_rounds(sid, ids, 8, start=6)
            self.assertIn("仅两人可见的旧摘要", prompt(ids[0]))
            self.assertNotIn("仅两人可见的旧摘要", prompt(third))
            self.assertNotIn("第5轮用户输入", prompt(third))
            self.assertIn("第6轮用户输入", prompt(third))
            old = compress(13, "创始成员延续摘要")
            self.assertEqual("仅两人可见的旧摘要", old["previous_summary"])
            new = compress(13, "入群后公共摘要")
            self.assertFalse(new["previous_summary"])
            self.assertEqual("第6轮用户输入", new["dialogue"][0]["content"])
            self.assertEqual("入群后公共摘要", compression.read_group_context_summary(sid, 13, self.db))
            for pid in ids:
                self.assertIn("创始成员延续摘要", prompt(pid))
            self.assertNotIn("创始成员延续摘要", prompt(third))
            self.assertIn("入群后公共摘要", prompt(third))
            asyncio.run(groups.archive_group_member(sid, third, self.db))
            self._run_rounds(sid, ids, 2, start=14)
            asyncio.run(groups.restore_group_member(sid, third, self.db))
            self._run_rounds(sid, ids, 1, start=16)
            restored = prompt(third)
            self.assertIn("入群后公共摘要", restored)
            self.assertIn("第13轮用户输入", restored)
            self.assertNotIn("第14轮用户输入", restored)
            self.assertNotIn("第15轮用户输入", restored)
            self.assertIn("第16轮用户输入", restored)

    def test_legacy_public_checkpoint_survives_departure_and_keeps_advancing(self):
        self.cards = groups.GroupSessionDraft(tuple(groups.GroupMember(i) for i in (1, 2, 3)))
        sid, ids = self.group()
        legacy = asyncio.run(history.prepare_group_round(sid, "旧群公开消息", ids, self.db))
        cid = legacy["candidate_id"]
        asyncio.run(history.append_group_utterance(sid, cid, ids[0], "公开回应", ids, 1, self.db))
        asyncio.run(history.finish_group_round(sid, cid, 2, self.db))
        first = self.db.get(GroupRound, legacy["round_id"])
        first.confirmed_at = first.created_at
        self.db.commit()

        provider = SimpleNamespace(generate_async=AsyncMock(side_effect=[
            _summary_response("三人在场的摘要"), _summary_response("退场后的续写")]))
        with patch.object(settings, "APP_CONTEXT_HISTORY_LIMIT", 4):
            self._run_rounds(sid, ids, 5, start=2)
            self.assertEqual("三人在场的摘要", asyncio.run(compression.maybe_compress_group_context(
                sid, 6, self.db, llm_provider=provider)))
            asyncio.run(groups.archive_group_member(sid, ids[2], self.db))
            for pid in (*ids[:2], None):
                snapshot = compression.group_context_snapshot(sid, 6, self.db, persona_id=pid)
                self.assertEqual("三人在场的摘要", snapshot.summary)
            self._run_rounds(sid, ids[:2], 6, start=7)
            self.assertEqual("退场后的续写", asyncio.run(compression.maybe_compress_group_context(
                sid, 12, self.db, llm_provider=provider)))
            payload = json.loads(provider.generate_async.await_args.kwargs["messages"][1]["content"])
            self.assertEqual("三人在场的摘要", payload["previous_summary"])
            self.assertNotIn("旧群公开消息", str(payload["dialogue"]))
            # 已退场成员的隐藏记录也不能被当作公开内容。
            vis = self.db.query(GroupContentVisibility).filter_by(
                session_id=sid, recipient_persona_id=ids[2]).order_by(GroupContentVisibility.item_id).first()
            vis.decision = "hidden"
            self.db.commit()
            self.assertFalse(compression.group_context_snapshot(sid, 12, self.db).eligible)

    def test_director_compresses_common_history_after_different_absences(self):
        self.cards = groups.GroupSessionDraft(tuple(groups.GroupMember(i) for i in (1, 2, 3)))
        sid, ids = self.group()
        with patch.object(settings, "APP_CONTEXT_HISTORY_LIMIT", 4):
            self._run_rounds(sid, ids, 2)
            for pid, start in ((ids[2], 3), (ids[1], 5)):
                asyncio.run(groups.archive_group_member(sid, pid, self.db))
                self._run_rounds(sid, tuple(i for i in ids if i != pid), 2, start=start)
                asyncio.run(groups.restore_group_member(sid, pid, self.db))
            receipt = self._run_rounds(sid, ids, 6, start=7)
            async def summarize(**kwargs):
                payload = json.loads(kwargs["messages"][1]["content"])
                return _summary_response("、".join(row["content"] for row in payload["dialogue"] if row["role"] == "user"))

            provider = SimpleNamespace(generate_async=AsyncMock(side_effect=summarize))
            for _ in range(5):
                asyncio.run(compression.maybe_compress_group_context(sid, 12, self.db, llm_provider=provider))
            self.assertEqual(4, provider.generate_async.await_count)
            common = compression.group_context_snapshot(sid, 12, self.db)
            self.assertEqual(11, common.covered)
            self.assertEqual("、".join(f"第{i}轮用户输入" for i in (1, 2, 7, 8, 9, 10)), common.summary)
            for pid in ids:
                personal = compression.group_context_snapshot(sid, 12, self.db, persona_id=pid)
                self.assertTrue(personal.summary)
                self.assertNotEqual(common.summary, personal.summary)
            latest = self.db.get(GroupRound, self.candidate(receipt).round_id)
            latest.confirmed_at = datetime.utcnow()
            self.db.commit()
            ctx = director.build_director_context(sid, self.db, reply_target=True)
            self.assertEqual(common.summary, json.loads(ctx.payload_json)["earlier_summary"])

    def test_compression_writes_checkpoint_and_injects_into_member_prompt_and_director(self):
        sid, ids = self.group()
        with patch.object(settings, "APP_CONTEXT_HISTORY_LIMIT", 4):
            receipt = self._run_rounds(sid, ids, 5)
            latest_candidate = self.candidate(receipt)
            latest_round = self.db.get(GroupRound, latest_candidate.round_id)

            async def fake_generate(**kwargs):
                self.assertFalse(self.db.in_transaction())
                return _summary_response("第1到第3轮已经商定好旅途物资。")

            provider = SimpleNamespace(generate_async=AsyncMock(side_effect=fake_generate))
            saved = asyncio.run(compression.maybe_compress_group_context(
                sid, latest_round.round_index, self.db, history_limit=4, llm_provider=provider,
            ))
            self.assertEqual("第1到第3轮已经商定好旅途物资。", saved)
            checkpoint = self.db.query(ContextCheckpoint).filter_by(session_id=sid).one()
            self.assertIsNone(checkpoint.source_message_id)
            self.assertEqual(5, checkpoint.source_count)

            # 成员提示词预览（通过 build_member_context）应包含 <context_summary>
            preview = compile_member_prompt(sid, ids[1], self.db)
            combined = json.dumps(preview["messages"], ensure_ascii=False)
            self.assertIn("<context_summary>", combined)
            self.assertIn("第1到第3轮已经商定好旅途物资。", combined)

            # 导演上下文（reply_target=True，在已有轮次已确认后读取或本轮生成中读取）应包含 earlier_summary
            latest_round.confirmed_at = datetime.utcnow()
            self.db.commit()
            dctx = director.build_director_context(sid, self.db, reply_target=True)
            payload = json.loads(dctx.payload_json)
            self.assertEqual("第1到第3轮已经商定好旅途物资。", payload["earlier_summary"])
            dmsgs = director.build_director_messages(dctx)
            self.assertIn("earlier_summary", dmsgs[0]["content"])

            # 调大历史窗口时应回退到不注入压缩摘要，避免遗漏原文
            self.assertIsNone(compression.read_group_context_summary(
                sid, latest_round.round_index, self.db, preserve_recent=True, history_limit=10,
            ))

    def test_rolling_summary_carries_the_previous_checkpoint_before_only_new_dialogue(self):
        sid, ids = self.group()
        receipt = self._run_rounds(sid, ids, 7)
        turn = self.db.get(GroupRound, self.candidate(receipt).round_id).round_index
        first = "先前误传有人领走了饭，后来确认仅送出图样。"
        second = first + "新签已交给窗口。"
        generate = AsyncMock(side_effect=[_summary_response(first), _summary_response(second)])
        provider = SimpleNamespace(generate_async=generate)
        # 同一已确认前缀，依次将前四条、前八条移出近期窗口。
        for limit, expected in ((9, first), (5, second)):
            saved = asyncio.run(compression.maybe_compress_group_context(
                sid, turn, self.db, history_limit=limit, llm_provider=provider))
            self.assertEqual(expected, saved)
        messages = generate.await_args_list[1].kwargs['messages']
        self.assertNotIn('完整替换 previous_summary', generate.await_args_list[0].kwargs['messages'][0]['content'])
        self.assertIn('完整替换 previous_summary', messages[0]['content'])
        self.assertIn('保留关键更正', messages[0]['content'])
        self.assertNotIn(first, messages[0]['content'])
        payload = json.loads(messages[1]['content'])
        self.assertLess(list(payload).index('previous_summary'), list(payload).index('dialogue'))
        self.assertEqual(first, payload['previous_summary'])
        self.assertEqual(['第3轮用户输入', '第4轮用户输入'],
                         [x['content'] for x in payload['dialogue'] if x['role'] == 'user'])
        self.assertEqual((second, 4), compression.read_group_context_state(sid, turn, self.db, history_limit=5))

    def test_compression_failure_truncation_or_empty_degrades_silently(self):
        sid, ids = self.group()
        receipt = self._run_rounds(sid, ids, 5)
        latest_round = self.db.get(GroupRound, self.candidate(receipt).round_id)

        bad_providers = [
            SimpleNamespace(generate_async=AsyncMock(side_effect=RuntimeError("API_DOWN"))),
            SimpleNamespace(generate_async=AsyncMock(return_value=_summary_response("截断内容", finish_reason="length"))),
            SimpleNamespace(generate_async=AsyncMock(return_value=_summary_response("   ", finish_reason="stop"))),
            SimpleNamespace(generate_async=AsyncMock(return_value=_summary_response("字" * 4001, finish_reason="stop"))),
        ]
        for provider in bad_providers:
            result = asyncio.run(compression.maybe_compress_group_context(
                sid, latest_round.round_index, self.db, history_limit=4, llm_provider=provider,
            ))
            self.assertIsNone(result)
            self.assertEqual(0, self.db.query(ContextCheckpoint).filter_by(session_id=sid).count())

    def test_legacy_private_history_blocks_shared_compression(self):
        sid, ids = self.group()
        receipt = self._run_rounds(sid, ids, 5)
        latest_round = self.db.get(GroupRound, self.candidate(receipt).round_id)

        # 将第一轮的一条非用户单元标记为 thought 并隐藏可见性，模拟旧私密历史
        vis = self.db.query(GroupContentVisibility).filter_by(session_id=sid, recipient_persona_id=ids[1]).first()
        vis.decision = "hidden"
        unit = self.db.query(GroupContentUnit).filter(GroupContentUnit.session_id == sid, GroupContentUnit.kind != "user").first()
        unit.kind = "thought"
        self.db.commit()

        provider = SimpleNamespace(generate_async=AsyncMock(return_value=_summary_response("不应生成的摘要")))
        result = asyncio.run(compression.maybe_compress_group_context(
            sid, latest_round.round_index, self.db, history_limit=4, llm_provider=provider,
        ))
        self.assertIsNone(result)
        provider.generate_async.assert_not_called()
        self.assertEqual(0, self.db.query(ContextCheckpoint).filter_by(session_id=sid).count())

    def test_deleting_group_cascades_context_checkpoints(self):
        sid, ids = self.group()
        receipt = self._run_rounds(sid, ids, 5)
        latest_round = self.db.get(GroupRound, self.candidate(receipt).round_id)
        provider = SimpleNamespace(generate_async=AsyncMock(return_value=_summary_response("可级联删除的摘要")))
        saved = asyncio.run(compression.maybe_compress_group_context(
            sid, latest_round.round_index, self.db, history_limit=4, llm_provider=provider,
        ))
        self.assertEqual("可级联删除的摘要", saved)
        self.assertEqual(1, self.db.query(ContextCheckpoint).filter_by(session_id=sid).count())

        asyncio.run(delete_group_session(sid, self.db))
        self.assertEqual(0, self.db.query(ContextCheckpoint).filter_by(session_id=sid).count())

    def test_missing_v2_units_blocks_shared_compression(self):
        sid, ids = self.group()
        receipt = self._run_rounds(sid, ids, 5)
        latest_round = self.db.get(GroupRound, self.candidate(receipt).round_id)
        target_unit = self.db.query(GroupContentUnit).filter(
            GroupContentUnit.session_id == sid, GroupContentUnit.kind != "user"
        ).first()
        self.db.delete(target_unit)
        self.db.commit()

        provider = SimpleNamespace(generate_async=AsyncMock(return_value=_summary_response("不应生成")))
        result = asyncio.run(compression.maybe_compress_group_context(
            sid, latest_round.round_index, self.db, history_limit=4, llm_provider=provider,
        ))
        self.assertIsNone(result)
        provider.generate_async.assert_not_called()

    def test_uncovered_originals_beyond_keep_count_leave_no_gap(self):
        sid, ids = self.group()
        with patch.object(settings, "APP_CONTEXT_HISTORY_LIMIT", 4):
            receipt = self._run_rounds(sid, ids, 5)
            latest_candidate = self.candidate(receipt)
            latest_round = self.db.get(GroupRound, latest_candidate.round_id)
            provider = SimpleNamespace(generate_async=AsyncMock(return_value=_summary_response("前段摘要")))
            # 人工限制单批只压缩 2 条，模拟部分批次后仍有较多未覆盖已确认原文
            with patch.object(compression, "MAX_BATCH_MESSAGES", 2):
                saved = asyncio.run(compression.maybe_compress_group_context(
                    sid, latest_round.round_index, self.db, history_limit=4, llm_provider=provider,
                ))
            self.assertEqual("前段摘要", saved)
            ctx = context_svc.build_member_context(
                sid, ids[1], latest_candidate.id, latest_candidate.revision, self.db, history_limit=4, preview=True,
            )
            messages_text = ctx.messages_json
            self.assertIn("前段摘要", messages_text)
            # 第1轮被压缩掉，第2~4轮共6条未覆盖原文必须完整出现在提示词中，不能因 keep_count=3 出现空洞
            self.assertNotIn("第1轮用户输入", messages_text)
            for idx in (2, 3, 4, 5):
                self.assertIn(f"第{idx}轮用户输入", messages_text)

    def test_director_drops_optional_earlier_summary_when_budget_is_tight(self):
        sid, ids = self.group()
        with patch.object(settings, "APP_CONTEXT_HISTORY_LIMIT", 4):
            receipt = self._run_rounds(sid, ids, 5)
            latest_candidate = self.candidate(receipt)
            latest_round = self.db.get(GroupRound, latest_candidate.round_id)
            provider = SimpleNamespace(generate_async=AsyncMock(return_value=_summary_response("可选的较长摘要" * 20)))
            asyncio.run(compression.maybe_compress_group_context(
                sid, latest_round.round_index, self.db, history_limit=4, llm_provider=provider,
            ))
            latest_round.confirmed_at = datetime.utcnow()
            self.db.commit()

            full_without_summary = director.build_director_context(sid, self.db, reply_target=True)
            full_payload = json.loads(full_without_summary.payload_json)
            self.assertIn("earlier_summary", full_payload)
            # 计算刚好不包含 earlier_summary（且容下基础结构与空历史）的紧凑预算，不应误报 context_budget
            no_summary_payload = {k: v for k, v in full_payload.items() if k != "earlier_summary"}
            no_summary_payload["history"] = []
            no_summary_payload["history_incomplete"] = False
            tight_budget = len(json.dumps(no_summary_payload, ensure_ascii=False)) + 20
            tight_ctx = director.build_director_context(sid, self.db, max_chars=tight_budget, reply_target=True)
            tight_payload = json.loads(tight_ctx.payload_json)
            self.assertNotIn("earlier_summary", tight_payload)

    def test_configurable_batch_threshold_waits_for_twelve_expired_messages(self):
        sid, ids = self.group()
        with patch.object(settings, "APP_COMPRESSION_MIN_BATCH_MESSAGES", 12):
            receipt = self._run_rounds(sid, ids, 5)
            latest_round = self.db.get(GroupRound, self.candidate(receipt).round_id)
            provider = SimpleNamespace(generate_async=AsyncMock(return_value=_summary_response("批量压缩后的摘要")))
            # 5 轮共 10 条记录，keep_count=3 -> expired=7 < 12，不触发压缩
            skipped = asyncio.run(compression.maybe_compress_group_context(
                sid, latest_round.round_index, self.db, history_limit=4, llm_provider=provider,
            ))
            self.assertIsNone(skipped)
            provider.generate_async.assert_not_called()

            # 再推进 4 轮到第 9 轮，round_index < 9 共 16 条已确认记录，expired=13 >= 12，触发单次批量压缩
            receipt = self._run_rounds(sid, ids, 4)
            latest_round = self.db.get(GroupRound, self.candidate(receipt).round_id)
            saved = asyncio.run(compression.maybe_compress_group_context(
                sid, latest_round.round_index, self.db, history_limit=4, llm_provider=provider,
            ))
            self.assertEqual("批量压缩后的摘要", saved)
            provider.generate_async.assert_awaited_once()
            checkpoint = self.db.query(ContextCheckpoint).filter_by(session_id=sid).one()
            self.assertEqual(13, checkpoint.source_count)
