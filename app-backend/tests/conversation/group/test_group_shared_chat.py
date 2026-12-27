"""共同群聊仅调用导演和 XML 角色，失败保留已完成前缀。"""
import asyncio
from datetime import datetime
import json
import unittest
from unittest.mock import patch
from uuid import uuid4
from sqlalchemy import event
from core.models import Character, GroupContentItem, GroupDirectorStep, GroupRound, SessionPersona
from application.group_runtime import group_runtime
from services.conversation.group import background_service as background
from services.conversation.group import session_service as groups
from services.conversation.group import director_service as director
from services.conversation.group.context_service import build_member_context
from services.conversation.group.history_projection import member_history
from services.conversation.group.query_service import get_group_candidate, compile_member_prompt
from services.conversation.group.history_service import list_group_rounds
from scripts.group_chat_prototype.worker import _response
from tests.support.group import background as fixtures


class SharedChatTests(unittest.TestCase):
    setUp = fixtures.GroupBackgroundFixture.setUp
    group = fixtures.GroupBackgroundFixture.group
    observed = fixtures.GroupBackgroundFixture.observed
    drain = fixtures.GroupBackgroundFixture.drain
    candidate = fixtures.GroupBackgroundFixture.candidate
    submit = fixtures.GroupBackgroundFixture.submit

    def test_silent_newcomer_is_in_public_roster_but_private_profile_and_departed_are_not(self):
        sid, ids = self.group()
        self.db.get(Character, 3).description = "NEVER_SHARE_PROFILE"
        self.db.commit()
        added = asyncio.run(groups.add_group_member(sid, groups.GroupMember(3), self.db))
        third = added["members"][-1]["persona_id"]
        asyncio.run(groups.set_group_member_muted(sid, third, True, self.db))
        async def run(owner):
            model = fixtures.Model(ids)
            await self.submit(sid, owner, model, user_content="谁在场？")
            await self.drain(owner)
            return next(p["messages"] for stage, p in model.calls if stage == "role_generation")

        with group_runtime(self.engine) as owner:
            messages = asyncio.run(run(owner))
            text = "\n".join(m["content"] for m in messages)
            self.assertIn("当前在场成员", text)
            self.assertIn("actor3", text)
            self.assertIn('"is_muted": true', text)
            self.assertNotIn("NEVER_SHARE_PROFILE", text)
            asyncio.run(groups.archive_group_member(sid, third, self.db))
            self.assertNotIn("actor3", json.dumps(asyncio.run(run(owner))))

    def test_long_openings_fit_director_without_changing_frozen_or_member_inputs(self):
        openings = ["开头" + "月" * 11996 + "结尾", "起点" + '\\' * 11996 + "终点"]
        self.cards = groups.GroupSessionDraft(tuple(
            groups.GroupMember(i, greeting_content=value) for i, value in enumerate(openings, 1)),
            shared_setting="设定" * 10000)
        sid, ids = self.group()
        async def run(owner):
            for kind in ("send", "regenerate"):
                model = fixtures.Model(ids)
                receipt = await self.submit(sid, owner, model, kind=kind)
                await self.drain(owner)
                self.assertEqual("awaiting_confirmation", self.candidate(receipt).status)
                for stage, parameters in model.calls:
                    if stage == "next_action":
                        encoded = parameters["messages"][1]["content"]
                        self.assertLessEqual(len(encoded), 24000)
                        payload = json.loads(encoded)
                        self.assertTrue(payload["background_incomplete"])
                        self.assertIn("hello", encoded)
                        for opening, entry in zip(openings, payload["greetings"]):
                            self.assertTrue(entry["content"].startswith(opening[:2]))
                            self.assertTrue(entry["content"].endswith(opening[-2:]))
                    else:
                        self.assertIn(openings[0], json.dumps(parameters["messages"], ensure_ascii=False))
        with group_runtime(self.engine) as owner:
            asyncio.run(run(owner))
        detail = groups.get_group_session_detail(sid, self.db)
        self.assertEqual(openings, [m["greeting_content"] for m in detail["members"]])

    def test_observe_preserves_the_latest_reply_before_fitting_openings_and_summary(self):
        async def run(owner, sid, ids, reply, summary):
            sent = await self.submit(sid, owner, fixtures.Model(ids, text=reply))
            await self.drain(owner)
            self.assertEqual("awaiting_confirmation", self.candidate(sent).status)
            model = fixtures.Model(ids[::-1])
            with patch("services.conversation.group.context_compression.read_group_context_summary", return_value=summary):
                observed = await self.submit(sid, owner, model, mode="observe", user_content="")
                await self.drain(owner)
            self.assertEqual("wait_user", self.candidate(observed).finish_reason)
            self.assertEqual(1, model.saved)
            encoded = model.calls[0][1]["messages"][1]["content"]
            self.assertLessEqual(len(encoded), 24000)
            payload = json.loads(encoded)
            if summary:
                self.assertNotIn("earlier_summary", payload)
            else:
                self.assertTrue(payload["background_incomplete"])
            self.assertEqual("observe", payload["history"][-1]["mode"])
            last_reply = payload["history"][-2]
            self.assertEqual(reply, last_reply["units"][0]["text"])
            self.assertIn(last_reply["reference"], payload["response_sources"][str(ids[1])])

        for opening_size, reply_size, summary in ((10500, 3500, None), (12000, 7000, None), (8500, 3500, "旧" * 3900)):
            with self.subTest(opening=opening_size), group_runtime(self.engine) as owner:
                self.cards = groups.GroupSessionDraft(tuple(
                    groups.GroupMember(i, greeting_content="月" * opening_size) for i in (1, 2)))
                sid, ids = self.group()
                asyncio.run(run(owner, sid, ids, "水" * reply_size, summary))

    def action(self, parameters, speaker):
        sources = json.loads(parameters['messages'][1]['content'])['response_sources'][str(speaker)]
        return _response(json.dumps({'action': 'speak', 'speaker_persona_id': speaker,
            'reason_code': 'follow_up', 'basis': list(sources)[-1]}))

    def test_director_controls_a_b_a_targets_counts_and_waits_for_user(self):
        sid, ids = self.group()
        chosen, generated = [], []
        script = [(ids[0], 'user'), (ids[1], 'group_member'), (ids[0], 'group_member')]
        texts = ['甲问乙：你选哪条路？', '乙回答甲：走河边，你同意吗？', '甲回答乙：同意。用户接下来想去哪？']
        async def model(stage, parameters):
            if stage == 'next_action':
                payload = json.loads(parameters['messages'][1]['content'])
                counts = {row['persona_id']: row['count'] for row in payload['current_turn_counts']}
                self.assertEqual({pid: generated.count(pid) for pid in ids}, counts)
                completed = [row for row in payload['history'] if row['kind'] == 'utterance']
                self.assertEqual(chosen, [row.get('reply_to') for row in completed])
                if len(generated) == len(script):
                    return _response('{"action":"end","reason_code":"wait_user"}')
                speaker, kind = script[len(generated)]
                sources = payload['response_sources'][str(speaker)]
                self.assertFalse(any(row['source'] == 'self' for row in sources.values()))
                basis = next(ref for ref, source in reversed(list(sources.items())) if source['source'] == kind)
                chosen.append(basis)
                return _response(json.dumps(dict(action='speak', speaker_persona_id=speaker,
                    reason_code='direct_response' if not generated else 'follow_up', basis=basis)))
            self.assertEqual('role_generation', stage)
            prompt = json.dumps(parameters['messages'], ensure_ascii=False)
            self.assertNotIn('reply_to', prompt)
            self.assertIn('本次主要回应对象', prompt)
            self.assertIn('未经明确约定不增加或替换必要条件', prompt)
            self.assertIn('亲历须有角色设定或可见记录为据', prompt)
            if generated:
                target = prompt.split('本次主要回应对象', 1)[1].split('这次主要承接', 1)[0]
                self.assertIn(texts[len(generated)-1], target)
            speaker = script[len(generated)][0]
            generated.append(speaker)
            return _response('<reply>' + texts[len(generated)-1] + '</reply>')
        async def scenario(owner):
            seen, revision = self.observed(sid)
            receipt = await background.submit_group_operation(sid, str(uuid4()), 'send', revision, self.db,
                runtime=owner, call_model=model, user_content='甲先问乙，再听乙回答，甲最后回应；然后等我。',
                model='fixture', max_steps=6, **seen)
            await self.drain(owner)
            candidate = self.candidate(receipt)
            self.assertEqual(('awaiting_confirmation', 'wait_user'), (candidate.status, candidate.finish_reason))
            steps = self.db.query(GroupDirectorStep).filter_by(candidate_id=candidate.id, stage='next_action').order_by(GroupDirectorStep.step_index).all()
            self.assertEqual(chosen, [json.loads(step.decision_json)['basis'] for step in steps])
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))
        self.assertEqual([ids[0], ids[1], ids[0]], generated)

    def test_invalid_or_missing_target_never_dispatches_role(self):
        for invalid in (None, 'item:999999'):
            sid, ids = self.group()
            calls = []
            async def model(stage, parameters):
                calls.append(stage)
                value = dict(action='speak', speaker_persona_id=ids[0], reason_code='direct_response')
                if invalid:
                    value['basis'] = invalid
                return _response(json.dumps(value))
            async def scenario(owner):
                seen, revision = self.observed(sid)
                receipt = await background.submit_group_operation(sid, str(uuid4()), 'send', revision, self.db,
                    runtime=owner, call_model=model, user_content='开始', model='fixture', **seen)
                await self.drain(owner)
                self.assertEqual('invalid_basis', self.candidate(receipt).error_code)
            with group_runtime(self.engine) as owner:
                asyncio.run(scenario(owner))
            self.assertEqual(['next_action'], calls)

    def test_director_can_repeat_a_and_point_b_at_an_earlier_message(self):
        from core.config import settings
        sid, ids = self.group()
        texts = ['甲的第一条问题', '甲补充了另一件事', '乙专门回答甲的第一条问题']
        count = 0
        async def model(stage, parameters):
            nonlocal count
            if stage == 'next_action':
                payload = json.loads(parameters['messages'][1]['content'])
                if count == 3:
                    user, first, second, answer = payload['history']
                    self.assertEqual(user['reference'], first['reply_to'])
                    self.assertEqual(user['reference'], second['reply_to'])
                    self.assertEqual(first['reference'], answer['reply_to'])
                    return _response('{"action":"end","reason_code":"wait_user"}')
                speaker = ids[0] if count < 2 else ids[1]
                sources = payload['response_sources'][str(speaker)]
                if count < 2:
                    basis = next(ref for ref, source in sources.items() if source['source'] == 'user')
                    if count == 1:
                        previous = payload['history'][-1]
                        self.assertNotIn(previous['reference'], sources)
                        self.assertEqual(basis, previous['reply_to'])
                        self.assertIn('basis 复用本轮用户请求的 reference', parameters['messages'][0]['content'])
                else:
                    basis = next(row['reference'] for row in payload['history']
                        if any(unit.get('text') == texts[0] for unit in row.get('units', [])))
                return _response(json.dumps(dict(action='speak', speaker_persona_id=speaker,
                    reason_code='follow_up', basis=basis)))
            prompt = json.dumps(parameters['messages'], ensure_ascii=False)
            target = prompt.split('本次主要回应对象', 1)[1].split('这次主要承接', 1)[0]
            self.assertIn('"turn_reply_number": ' + str(count + 1 if count < 2 else 1), target.replace('\\"', '"'))
            self.assertEqual(count == 1, '核对自己本轮已经给出的项目' in prompt)
            if count == 2:
                self.assertIn(texts[0], target)
                self.assertNotIn(texts[1], target)
            text = texts[count]
            count += 1
            return _response('<reply>' + text + '</reply>')
        async def scenario(owner):
            seen, revision = self.observed(sid)
            receipt = await background.submit_group_operation(sid, str(uuid4()), 'send', revision, self.db,
                runtime=owner, call_model=model, user_content='甲说两次，乙回答甲的第一条。', model='fixture', max_steps=6, **seen)
            await self.drain(owner)
            candidate = self.candidate(receipt)
            self.assertEqual('wait_user', candidate.finish_reason)
            rows = self.db.query(GroupContentItem).filter_by(candidate_id=candidate.id, kind='utterance').order_by(GroupContentItem.sequence).all()
            self.assertEqual([ids[0], ids[0], ids[1]], [row.speaker_persona_id for row in rows])
        with patch.object(settings, 'APP_CONTEXT_HISTORY_LIMIT', 1), group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_older_shared_snapshot_does_not_require_a_new_target(self):
        from types import SimpleNamespace
        from services.conversation.group.call_snapshot import capture_group_calls, persist_group_calls, restore_group_calls
        sid, ids = self.group()
        snapshot = capture_group_calls(sid, self.db, model='fixture')
        encoded, fingerprint = persist_group_calls(snapshot, 4, set(ids))
        old = json.loads(encoded)
        old.pop('reply_target')
        candidate = SimpleNamespace(protocol_version=2, call_snapshot_json=json.dumps(old), provider_fingerprint=fingerprint)
        original = candidate.call_snapshot_json
        restored, _ = restore_group_calls(candidate, set(ids))
        self.assertTrue(restored.shared_chat)
        self.assertFalse(restored.reply_target)
        self.assertEqual(original, candidate.call_snapshot_json)

    def test_xml_prefix_is_visible_before_next_role_fails_and_resume_keeps_it(self):
        sid, ids = self.group()
        stages, count = [], 0
        async def model(stage, parameters):
            nonlocal count
            stages.append(stage)
            if stage == 'next_action':
                return self.action(parameters, ids[min(count, 1)])
            self.assertEqual('role_generation', stage)
            self.assertNotIn('response_format', parameters)
            prompt = json.dumps(parameters['messages'], ensure_ascii=False)
            self.assertIn('<reply>', prompt)
            self.assertNotIn('群聊单元输出协议', prompt)
            count += 1
            if count == 2:
                self.db.expire_all()
                latest = background.operations._latest(sid, self.db)
                view = get_group_candidate(sid, latest.id, latest.selected_candidate_id, self.db)
                self.assertEqual(['第一条'], [r['content'] for r in view['utterances']])
                self.assertEqual('generating', view['candidate']['status'])
                raise RuntimeError('second role failed')
            return _response('<reply>第一条</reply><status emotion="开心" affection_change="2"/>')
        async def scenario(owner):
            seen, revision = self.observed(sid)
            receipt = await background.submit_group_operation(sid, str(uuid4()), 'send', revision, self.db,
                runtime=owner, call_model=model, user_content='一起聊聊。', model='fixture', max_steps=2, **seen)
            await self.drain(owner)
            candidate = self.candidate(receipt)
            self.assertEqual('failed', candidate.status)
            self.assertTrue(json.loads(candidate.call_snapshot_json)['shared_chat'])
            first = self.db.query(GroupContentItem).filter_by(candidate_id=candidate.id, kind='utterance').one()
            first_id = first.id
            preview = compile_member_prompt(sid, ids[1], self.db)
            self.assertIn('第一条', json.dumps(preview['messages'], ensure_ascii=False))
            async def resumed(stage, parameters):
                if stage == 'next_action':
                    return _response('{"action":"end","reason_code":"wait_user"}')
                self.assertEqual('role_generation', stage)
                self.assertIn('本次主要回应对象', json.dumps(parameters['messages'], ensure_ascii=False))
                return _response('第二条</reply><status emotion="平静" affection_change="0"/>')
            seen, revision = self.observed(sid)
            await background.submit_group_operation(sid, str(uuid4()), 'resume', revision, self.db,
                runtime=owner, call_model=resumed, target_candidate_id=candidate.id,
                target_candidate_revision=candidate.revision, **seen)
            await self.drain(owner)
            self.assertEqual('awaiting_confirmation', self.candidate(receipt).status)
            rows = self.db.query(GroupContentItem).filter_by(candidate_id=candidate.id, kind='utterance').order_by(GroupContentItem.sequence).all()
            self.assertEqual(first_id, rows[0].id)
            self.assertEqual(['第一条', '第二条'], [row.content for row in rows])
            old_id = candidate.id
            generated = 0
            async def regeneration(stage, parameters):
                nonlocal generated
                if stage == 'next_action':
                    return self.action(parameters, ids[0])
                generated += 1
                if generated == 2:
                    view = list_group_rounds(sid, self.db)['rounds'][0]
                    self.assertEqual(old_id, view['candidate_id'])
                    self.assertEqual(['新前缀'], [r['content'] for r in view['pending_candidate']['utterances']])
                    raise RuntimeError('regeneration failed')
                return _response('<reply>新前缀</reply>')
            seen, revision = self.observed(sid)
            await background.submit_group_operation(sid, str(uuid4()), 'regenerate', revision, self.db,
                runtime=owner, call_model=regeneration, model='fixture', max_steps=2, **seen)
            await self.drain(owner)
            view = list_group_rounds(sid, self.db)['rounds'][0]
            self.assertEqual(old_id, view['candidate_id'])
            self.assertEqual('failed', view['pending_candidate']['status'])
            self.assertEqual('新前缀', view['pending_candidate']['utterances'][0]['content'])
            old_round = view['round_id']
            seen, revision = self.observed(sid)
            await background.submit_group_operation(sid, str(uuid4()), 'send', revision, self.db,
                runtime=owner, call_model=fixtures.Model(ids), user_content='下一轮', model='fixture', max_steps=1, **seen)
            await self.drain(owner)
            prior = next(row for row in list_group_rounds(sid, self.db)['rounds'] if row['round_id'] == old_round)
            self.assertTrue(prior['confirmed'])
            self.assertIsNone(prior['pending_candidate'])
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))
        self.assertEqual(['next_action', 'role_generation', 'next_action', 'role_generation'], stages)

    def test_director_receives_public_profile_and_latest_mood_only_in_reply_target_mode(self):
        sid, ids = self.group()
        char1 = self.db.get(Character, 1)
        char1.personality = "直爽护短的 {{char}}"
        char1.description = "在酒馆认识 {{user}}。"
        char1.system_prompt_override = "PRIVATE_SYS_PROMPT"
        char1.post_history_instructions = "PRIVATE_PHI_PROMPT"
        char1.mes_example = "PRIVATE_EXAMPLE"
        char1.extensions = '{"secret": "PRIVATE_EXT"}'
        self.db.commit()

        async def model(stage, parameters):
            if stage == "next_action":
                payload = json.loads(parameters["messages"][1]["content"])
                if any(row["count"] > 0 for row in payload["current_turn_counts"]):
                    return _response('{"action":"end","reason_code":"wait_user"}')
                basis = list(payload["response_sources"][str(ids[0])])[-1]
                return _response(json.dumps({"action": "speak", "speaker_persona_id": ids[0],
                    "reason_code": "direct_response", "basis": basis}))
            return _response('<reply>我来照应大家。</reply><status emotion="雀跃" affection_change="1"/>')

        async def scenario(owner):
            seen, revision = self.observed(sid)
            await background.submit_group_operation(
                sid, str(uuid4()), "send", revision, self.db,
                runtime=owner, call_model=model, user_content="今天怎么样？", model="fixture", **seen,
            )
            await self.drain(owner)
            seen, revision = self.observed(sid)
            receipt = await background.submit_group_operation(
                sid, str(uuid4()), "send", revision, self.db,
                runtime=owner, call_model=model, user_content="继续聊聊", model="fixture", **seen,
            )
            await self.drain(owner)
            return receipt

        with group_runtime(self.engine) as owner:
            receipt = asyncio.run(scenario(owner))

        cand = self.candidate(receipt)
        self.db.get(GroupRound, cand.round_id).confirmed_at = datetime.utcnow()
        self.db.commit()
        shared_ctx = director.build_director_context(sid, self.db, reply_target=True)
        shared_payload = json.loads(shared_ctx.payload_json)
        first_member = next(row for row in shared_payload["members"] if row["persona_id"] == ids[0])
        self.assertIn("直爽护短的", first_member["profile"])
        self.assertIn("在酒馆认识", first_member["profile"])
        self.assertNotIn("{{char}}", first_member["profile"])
        self.assertNotIn("{{user}}", first_member["profile"])
        self.assertEqual("雀跃", first_member["current_mood"])
        for marker in ("PRIVATE_SYS_PROMPT", "PRIVATE_PHI_PROMPT", "PRIVATE_EXAMPLE", "PRIVATE_EXT"):
            self.assertNotIn(marker, shared_ctx.payload_json)

        legacy_ctx = director.build_director_context(sid, self.db, reply_target=False)
        legacy_payload = json.loads(legacy_ctx.payload_json)
        for row in legacy_payload["members"]:
            self.assertNotIn("profile", row)
            self.assertNotIn("current_mood", row)

    def test_member_history_uses_natural_label_and_disambiguates_duplicate_names(self):
        sid, ids = self.group()
        second_char_name = self.db.get(Character, 2).name
        captured_prompts = []

        async def model(stage, parameters):
            if stage == "next_action":
                payload = json.loads(parameters["messages"][1]["content"])
                counts = {row["persona_id"]: row["count"] for row in payload["current_turn_counts"]}
                if counts[ids[1]] > 0:
                    return _response('{"action":"end","reason_code":"wait_user"}')
                speaker = ids[0] if counts[ids[0]] == 0 else ids[1]
                basis = list(payload["response_sources"][str(speaker)])[-1]
                return _response(json.dumps({"action": "speak", "speaker_persona_id": speaker,
                    "reason_code": "direct_response", "basis": basis}))
            captured_prompts.append(parameters["messages"])
            return _response("<reply>先喝杯茶吧。</reply>")

        async def scenario(owner):
            seen, revision = self.observed(sid)
            await background.submit_group_operation(
                sid, str(uuid4()), "send", revision, self.db,
                runtime=owner, call_model=model, user_content="开聊", model="fixture", max_steps=6, **seen,
            )
            await self.drain(owner)

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

        second_member_msgs = json.dumps(captured_prompts[1], ensure_ascii=False)
        self.assertIn(f"[群成员·{self.db.get(Character, 1).name}]\\n先喝杯茶吧。", second_member_msgs)
        self.assertNotIn('"source": "group_member"', second_member_msgs)

        # 若成员重名，应自动附加 #persona_id 区分；即使 speaker_names 不含自身 persona_id 也应区分与自己同名者
        self.db.get(Character, 1).name = second_char_name
        self.db.commit()
        preview = compile_member_prompt(sid, ids[1], self.db)
        preview_text = json.dumps(preview["messages"], ensure_ascii=False)
        self.assertIn(f"[群成员·{second_char_name}#{ids[0]}]\\n先喝杯茶吧。", preview_text)

        from types import SimpleNamespace
        from services.conversation.prompting.compiler import build_group_messages
        char_self = SimpleNamespace(name=second_char_name, description="", personality="", scenario="",
                                    mes_example="", system_prompt_override="", post_history_instructions="", extensions="{}")
        persona_self = SimpleNamespace(parent_persona_id=None, current_scenario_override=None,
                                       cognition_state=None, affection_score=0, current_mood=None)
        fake_item = SimpleNamespace(kind="utterance", speaker_persona_id=ids[0], content="仅传他人的发言",
                                    round_id=1, visible_passages=(), visible_units=(), emotion_tag=None, affection_change=0)
        built = build_group_messages(char_self, persona_self, [fake_item], {ids[0]: second_char_name},
                                     persona_id=ids[1], user_nickname="用户", shared_setting=None,
                                     current_role_state={}, protocol_version=1, current_round_id=1)
        self.assertIn(f"[群成员·{second_char_name}#{ids[0]}]\n仅传他人的发言", json.dumps(built, ensure_ascii=False).replace("\\n", "\n"))

    def test_long_history_keeps_sql_query_count_constant(self):
        sid, ids = self.group()

        async def model(stage, parameters):
            if stage == "next_action":
                payload = json.loads(parameters["messages"][1]["content"])
                if any(row["count"] > 0 for row in payload["current_turn_counts"]):
                    return _response('{"action":"end","reason_code":"wait_user"}')
                speaker = ids[0]
                basis = list(payload["response_sources"][str(speaker)])[-1]
                return _response(json.dumps({"action": "speak", "speaker_persona_id": speaker,
                    "reason_code": "direct_response", "basis": basis}))
            return _response('<reply>长对话发言记录。</reply><status emotion="平静" affection_change="1"/>')

        async def scenario(owner):
            receipt = None
            for idx in range(1, 26):
                seen, revision = self.observed(sid)
                receipt = await background.submit_group_operation(
                    sid, str(uuid4()), "send", revision, self.db,
                    runtime=owner, call_model=model, user_content=f"长历史第{idx}轮", model="fixture", **seen,
                )
                await self.drain(owner)
            return receipt

        with group_runtime(self.engine) as owner:
            receipt = asyncio.run(scenario(owner))

        cand = self.candidate(receipt)
        round_ = self.db.get(GroupRound, cand.round_id)
        queries = []

        def count_sql(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                queries.append(statement)

        event.listen(self.engine, "before_cursor_execute", count_sql)
        try:
            queries.clear()
            rows = member_history(sid, ids[0], round_, cand, 999, 500, self.db)
            history_sql_count = len(queries)

            queries.clear()
            build_member_context(sid, ids[0], cand.id, cand.revision, self.db, history_limit=500, preview=True)
            context_sql_count = len(queries)

            round_.confirmed_at = datetime.utcnow()
            self.db.commit()
            queries.clear()
            director.build_director_context(sid, self.db, reply_target=True)
            director_sql_count = len(queries)
        finally:
            event.remove(self.engine, "before_cursor_execute", count_sql)

        self.assertGreaterEqual(len(rows), 48)
        self.assertLessEqual(director_sql_count, 30)
        self.assertLessEqual(history_sql_count, 10)
        self.assertLessEqual(context_sql_count, 25)
