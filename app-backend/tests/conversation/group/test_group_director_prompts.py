"""导演仅生成调度决定；旧知情与审查阶段不能重新启用。"""
import json
import unittest
from services.conversation.group import director_service as director


class DirectorPromptTests(unittest.TestCase):
    def context(self, max_chars=24000, *, pacing=None):
        sources = {'7': {'item:1': {'source': 'user', 'turn': 'current'}},
                   '9': {'item:1': {'source': 'user', 'turn': 'current'}}}
        payload = {'history': [{'kind': 'user', 'reference': 'item:1', 'content': '用户原文'}],
                   'eligible_persona_ids': [7, 9], 'response_sources': sources}
        if pacing:
            payload["pacing"] = pacing
        return director.DirectorContext(json.dumps(payload, ensure_ascii=False), (7, 9), (7, 9), max_chars, 1, sources)

    def test_pacing_guides_speaker_count_without_specifying_tone(self):
        for pacing, count in (("concise", "1–2"), ("lively", "3–6"), ("balanced", None)):
            with self.subTest(pacing=pacing):
                messages = director.build_director_messages(self.context(pacing=pacing))
                system = messages[0]["content"]
                self.assertEqual(pacing, json.loads(messages[1]["content"])["pacing"])
                if count:
                    self.assertIn(count, system)
                self.assertIn("不代写台词", system)
                for rule in ("打趣", "精炼回应", "主动插话"):
                    self.assertNotIn(rule, system)

    def test_director_only_selects_speaker_target_or_end(self):
        messages = director.build_director_messages(self.context())
        system = messages[0]['content']
        for field in ('"action"', '"speaker_persona_id"', '"basis"'):
            self.assertIn(field, system)
        for field in ('"recipients"', '"units"', '"claims"', '"review"', '"request_result"'):
            self.assertNotIn(field, system)
        self.assertEqual('next_action', json.loads(messages[1]['content'])['stage'])

    def test_director_example_matches_latest_visible_basis(self):
        for source, turn, reason in (
            ('user', 'current', 'direct_response'),
            ('user_request', None, 'direct_response'),
            ('user', 'previous', 'follow_up'),
            ('observe_opening', 'current', 'follow_up'),
            ('group_member', 'current', 'follow_up'),
        ):
            with self.subTest(source=source, turn=turn):
                latest = {'source': source, 'turn': turn} if turn else {'source': source}
                sources = {'7': {'item:1': {'source': 'user', 'turn': 'previous'}, 'item:2': latest}}
                payload = dict(history=[{'reference': 'item:1'}, {'reference': 'item:2'}],
                               eligible_persona_ids=[7], response_sources=sources)
                if source == 'observe_opening':
                    payload['current_round_mode'] = 'observe'
                context = director.DirectorContext(json.dumps(payload), (7, 9), (7,), response_sources=sources)
                system = director.build_director_messages(context)[0]['content']
                example = dict(action='speak', speaker_persona_id=7, reason_code=reason, basis='item:2')
                self.assertIn(json.dumps(example), system)
                if source == 'observe_opening':
                    self.assertIn('后续接话也只用 follow_up', system)

    def test_removed_stages_are_rejected_before_building_a_request(self):
        for stage in ('user_visibility', 'utterance_visibility', 'role_experience_review'):
            with self.subTest(stage=stage), self.assertRaisesRegex(director.GroupDirectorError, 'invalid_stage'):
                director.build_director_messages(self.context(), stage)

    def test_reply_links_require_an_earlier_visible_target_and_never_displace_history(self):
        from dataclasses import replace
        history = [
            dict(reference='item:1', mode='observe'),
            dict(reference='item:2', speaker_persona_id=7),
            dict(reference='item:3', speaker_persona_id=9),
            dict(reference='item:4', speaker_persona_id=7),
        ]
        sources = {'7': {'item:3': {}}, '9': {'item:2': {}, 'item:1': {}}}
        payload = dict(history=history, eligible_persona_ids=[7, 9], response_sources=sources)
        context = director.DirectorContext(json.dumps(payload), (7, 9), (7, 9), current_item_count=4,
                                           response_sources=sources)
        plain = director.build_director_messages(context)[1]['content']
        links = (('item:2', 'item:3'), ('item:3', 'item:1'), ('item:4', 'item:3'))
        linked = replace(context, completed_replies=links)
        messages = director.build_director_messages(linked)
        rows = json.loads(messages[1]['content'])['history']
        self.assertEqual([None, None, None, 'item:3'], [row.get('reply_to') for row in rows])
        self.assertIn('是否答完看实际内容', messages[0]['content'])
        self.assertIn('限定范围内的回答完成后就返回 end', messages[0]['content'])
        self.assertEqual(plain, director.build_director_messages(replace(linked, max_chars=len(plain)))[1]['content'])
        for unavailable in ('item:2', 'item:999'):
            hidden = replace(context, completed_replies=(('item:4', unavailable),))
            self.assertEqual(plain, director.build_director_messages(hidden)[1]['content'])

    def test_current_prefix_cannot_be_trimmed_to_fit_budget(self):
        full = director.build_director_messages(self.context())
        size = len(full[1]['content'])
        director.build_director_messages(self.context(size))
        with self.assertRaisesRegex(director.GroupDirectorError, 'context_budget'):
            director.build_director_messages(self.context(size-1))
