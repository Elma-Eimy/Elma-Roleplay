"""分开的事实进入长期证据，请求与私密内容仍遵守成员授权。"""
import asyncio
from datetime import datetime
import json
import unittest
from unittest.mock import patch

from core.models import GroupMemoryCapture, GroupRound, GroupRoundCandidate
from services.conversation.group import history_service as history, session_service as groups
from services.conversation.group.unit_protocol import ContentUnit, UnitPlan
from services.memory.group_memory_assertions import prepare_assertions
from services.memory.group_memory_capture import _evidence, _capture_results, _extract, enqueue_confirmed_group
from tests.support.group import session_service as fixtures


class GroupMemoryEvidenceTests(unittest.TestCase):
    setUp = fixtures.GroupSessionFixture.setUp

    def test_overflow_retry_identifies_required_corrections_without_dropping_cards(self):
        evidence = dict(schema_version=2, records=[
            dict(ref='10:0:1', speaker_id=None, correction=True, text='我听岔了。'),
            dict(ref='10:0:2', speaker_id=None, text='送去的是图样。'),
            dict(ref='11:0:4', speaker_id=4, correction=True, text='没人领饭。'),
        ], prior_facts=[])
        value = dict(cards=[{'ref': ref} for ref in ('1', '2', '3', '10:0:1', '11:0:4')],
                     insights=[], partitions=[], unmatched_corrections=[])
        with self.assertRaisesRegex(ValueError, '5 张.*最多 4 张.*至少删去 1 张') as failure:
            _capture_results(value, evidence)
        with patch("services.memory.group_memory_capture.get_llm_provider") as provider:
            generate = provider.return_value.generate
            choice = generate.return_value.choices[0]
            choice.finish_reason = "stop"
            choice.message.content = '{}'
            _extract(evidence, correction=(value, str(failure.exception)))
            messages = generate.call_args.kwargs['messages']
            self.assertEqual(len(json.loads(messages[-2]['content'])['cards']), 5)
            feedback = messages[-1]['content']
            self.assertIn('10:0:1', feedback)
            self.assertIn('11:0:4', feedback)
            self.assertNotIn('10:0:2', feedback)
            self.assertNotIn('没人领饭', feedback)

    def test_invalid_cards_shape_is_not_reported_as_overflow(self):
        with self.assertRaisesRegex(ValueError, '记忆卡格式无效'):
            _capture_results(dict(cards='abcde', insights=[]), {})
        with self.assertRaisesRegex(ValueError, '6 张.*至少删去 2 张'):
            _capture_results(dict(cards=[{}] * 6, insights=[]), {})

    def test_extraction_prompt_reserves_one_slot_per_mandatory_correction(self):
        with patch("services.memory.group_memory_capture.get_llm_provider") as provider:
            generate = provider.return_value.generate
            choice = generate.return_value.choices[0]
            choice.finish_reason = "stop"
            choice.message.content = '{}'
            for count, limit in ((2, 4), (4, 4), (5, 5)):
                records = [dict(ref=f'{n}:0', speaker_id=None, correction=True) for n in range(count)]
                _extract(dict(schema_version=2, records=records, prior_facts=[]))
                system = generate.call_args.kwargs['messages'][0]['content']
                self.assertIn(f'cards 最多{limit}张', system)
                self.assertEqual(count == limit, '不另加其他卡' in system)

    def test_correction_hints_only_list_known_statements_from_the_same_speaker(self):
        evidence = dict(schema_version=2, records=[
            dict(ref='9:0:0', speaker_id=None, correction=True, text='我撤回前言。'),
            dict(ref='10:0:0', speaker_id=4, correction=True, text='我也说错了。'),
        ], prior_facts=[
            dict(id=1, source_known=True, source_speaker=None, claim_kind='statement'),
            dict(id=2, source_known=True, source_speaker=4, claim_kind='statement'),
            dict(id=3, source_known=False, source_speaker=None, claim_kind='statement'),
            dict(id=4, source_known=True, source_speaker=None, claim_kind='plan'),
        ])
        with patch("services.memory.group_memory_capture.get_llm_provider") as provider:
            generate = provider.return_value.generate
            choice = generate.return_value.choices[0]
            choice.finish_reason = "stop"
            choice.message.content = '{}'
            _extract(evidence)
            system = generate.call_args.kwargs['messages'][0]['content']
            self.assertIn(json.dumps({'9:0:0': [1], '10:0:0': [2]}), system)
            self.assertNotIn('我撤回前言', system)
            self.assertIn('即使本人编号列表为空，也应从 prior_facts 匹配对方的原话，用 mode=dispute', system)
            evidence['prior_facts'] = []
            _extract(evidence)
            system = generate.call_args.kwargs['messages'][0]['content']
            self.assertIn('禁止填写 replaces_part', system)
            self.assertIn(json.dumps([dict(ref=r['ref'], reason='no_target') for r in evidence['records']]), system)
            self.assertNotIn('用 mode=dispute', system.split('本次 prior_facts 为空')[-1])

    def test_extraction_keeps_retired_text_local_even_on_retry(self):
        old = '原位置在北仓。'
        kept = '需要本人签收。'
        frozen = dict(id=1, parts_frozen=True, source_content=old + kept, content=kept,
                      fact_fragments=[dict(start=len(old), end=len(old + kept), content=kept)])
        legacy = dict(id=2, parts_frozen=False, source_content='怀表刻着北风。')
        evidence = dict(schema_version=2, records=[], prior_facts=[frozen, legacy])
        with patch("services.memory.group_memory_capture.get_llm_provider") as provider:
            generate = provider.return_value.generate
            choice = generate.return_value.choices[0]
            choice.finish_reason = "stop"
            choice.message.content = '{}'
            for retry in (None, ({}, '重新核对')):
                _extract(evidence, correction=retry)
                messages = generate.call_args.kwargs['messages']
                self.assertNotIn(old, str(messages))
                sent, unsplit = json.loads(messages[1]['content'])['prior_facts']
                self.assertEqual(frozen['fact_fragments'], sent['fact_fragments'])
                self.assertEqual(legacy, unsplit)
                self.assertEqual(old + kept, evidence['prior_facts'][0]['source_content'])

    def test_member_impressions_need_evidence_of_the_members_own_reaction(self):
        with patch("services.memory.group_memory_capture.get_llm_provider") as provider:
            generate = provider.return_value.generate
            choice = generate.return_value.choices[0]
            choice.finish_reason = "stop"
            choice.message.content = '{"cards":[],"insights":[],"partitions":[],"unmatched_corrections":[]}'
            for version in (1, 2):
                evidence = {"schema_version": version, "records": [{"ref": "1", "text": "我帮你。"}]}
                self.assertEqual([], _extract(evidence)["insights"])
                system, source = generate.call_args.kwargs["messages"]
                self.assertIn("不能仅凭他人做了什么", system["content"])
                if version == 2:
                    self.assertIn('reaction={"ref"', system["content"])
                    self.assertIn('perspective.previous_insights', system["content"])
                    self.assertIn('sequence 更大', system["content"])
                    self.assertIn('不推断已接受澄清', system["content"])
                self.assertNotIn("应另给该成员的印象", system["content"])
                self.assertEqual(evidence, json.loads(source["content"]))

    def test_relationship_prompt_separates_earlier_speakers_from_owner_after_reordering(self):
        def classify(sources):
            return {"units": [{"ref": r["ref"], "segments": [{"text": r["text"], "kind": "statement"}]}
                              for r in reversed(sources)]}

        def prompt(pid):
            records = [dict(ref=f"{i}:0", sequence=i, speaker_id=i, kind="speech", text=text)
                       for i, text in enumerate(("我先核票。", "你办事我放心。", "我再查一遍。"), 1)]
            evidence = prepare_assertions(dict(persona_id=pid, records=records, user_sources=[]), classify)
            with patch("services.memory.group_memory_capture.get_llm_provider") as provider:
                generate = provider.return_value.generate
                choice = generate.return_value.choices[0]
                choice.finish_reason = "stop"
                choice.message.content = '{}'
                _extract(evidence)
                system, source = generate.call_args.kwargs["messages"]
                self.assertNotIn("我先核票", system["content"])
                return system["content"], json.loads(source["content"])

        system, source = prompt(2)
        self.assertEqual({"1": ["1:0:0"]}, source["relationship_refs"])
        self.assertEqual([[], ["self"], [1]], [r["allowed_targets"] for r in source["records"]])
        self.assertIn('{"target": 1, "ref": ["1:0:0"]}', system)
        self.assertIn('本人记录 ["2:0:0"]', system)
        self.assertIn("仅允许 self", prompt(1)[0])
        silent, source = prompt(4)
        self.assertIn("insights 必须为空数组", silent)
        self.assertEqual({}, source["relationship_refs"])
        self.assertEqual(3, len(source["records"]))

    def test_fact_survives_without_role_repetition_and_relationship_refs_exclude_other_sources(self):
        group = asyncio.run(groups.create_group_session(self.cards, self.db))
        sid = group['session_id']
        a, b = [m['persona_id'] for m in group['members']]
        parts = ('铜铃现在由赤羽保管。', '我承认故意骗了你。', '请甲确认，不要转述。', '我心里另藏秘密。')
        kinds = ('fact', 'speech', 'request', 'private')
        units = []
        start = 0
        for text, meaning in zip(parts, kinds):
            units.append(ContentUnit('user', start=start, end=start+len(text), meaning=meaning,
                                     reply_mode='speech' if meaning=='request' else None))
            start += len(text)
        plan = UnitPlan(tuple(units), ((a,b),(a,),(),()), ((),(),(a,),()))
        target = history._prepare(sid, ''.join(parts), (), self.db, unit_plan=plan, model='fixture')
        # 角色只确认，不复述事实；长期证据必须仍包含原始事实。
        reply = UnitPlan((ContentUnit('speech', '知道了。'),), ((a,b),))
        saved = history._append(sid,target['candidate_id'],a,'知道了。',(a,b),target['revision'],self.db,
                                unit_plan=reply,model='fixture')
        history._finish(sid,target['candidate_id'],saved['revision'],False,self.db,finish_reason='wait_user',model='fixture')
        round_ = self.db.get(GroupRound,target['round_id'])
        round_.confirmed_at = datetime.utcnow()
        candidate = self.db.get(GroupRoundCandidate,target['candidate_id'])
        enqueue_confirmed_group(round_,candidate,self.db)
        self.db.commit()
        owner = _evidence(self.db.query(GroupMemoryCapture).filter_by(persona_id=a).one(),self.db)
        observer = _evidence(self.db.query(GroupMemoryCapture).filter_by(persona_id=b).one(),self.db)
        self.assertIn(parts[0],[r['text'] for r in owner['records']])
        self.assertIn(parts[0],[r['text'] for r in observer['records']])
        self.assertNotIn(parts[1],json.dumps(observer,ensure_ascii=False))
        for evidence in (owner,observer):
            self.assertNotIn(parts[2],json.dumps(evidence,ensure_ascii=False))
            self.assertNotIn(parts[3],json.dumps(evidence,ensure_ascii=False))
        user_refs = owner['relationship_refs']['user']
        self.assertEqual([parts[1]],[r['text'] for r in owner['records'] if r['ref'] in user_refs])
        self.assertNotIn('user',observer['relationship_refs'])
        own_reply = next(r for r in owner['records'] if r['speaker_id']==a)
        admission = next(r for r in owner['records'] if r['text']==parts[1])
        value = {'cards':[],'insights':[dict(target='user',content='我对用户产生戒心',ref=admission['ref'],quote=parts[1])]}
        _, insights = _capture_results(value,owner)
        self.assertEqual('user',insights[0]['kind'])
        value['insights'][0].update(ref=own_reply['ref'],quote=own_reply['text'])
        with self.assertRaises(ValueError):
            _capture_results(value,owner)
