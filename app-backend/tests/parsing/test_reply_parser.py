"""回复文本契约的容错解析回归测试。"""

import unittest

from services.conversation.reply_parser import extract_stream_reply_prefix, extract_xml_block


class ReplyParserTests(unittest.TestCase):
    def test_diagnostics_do_not_log_content_and_stream_prefix_is_silent(self):
        for suffix, reason, label in [
            ("", None, "missing"), ("", "length", "truncated"), ("", "max_tokens", "truncated"),
            ("<state_update>{", None, "incomplete_tag"),
            ("<state_update>{</state_update>", None, "invalid_json"),
            ('<state_update>{"scene":null}</state_update>', None, "invalid_fields"),
            ("<state_update>{}</state_update>", None, "unchanged"),
            ('<state_update>{"time":"黄昏"}</state_update>', None, "updated"),
        ]:
            with self.assertLogs("services.conversation.reply_parser", level="INFO") as logs:
                extract_stream_reply_prefix("私密对白")
                data = extract_xml_block('私密对白<status affection_change="52"/>' + suffix, finish_reason=reason)
            self.assertEqual(0 if suffix or reason else 5, data["affection_change"])
            self.assertEqual(1, len(logs.output))
            self.assertIn("result=" + label, logs.output[0])
            self.assertNotIn("私密对白", logs.output[0])

    def test_scoring_requires_both_event_and_relationship_evidence(self):
        import json
        for event, fields, expected in [
            ("", {"activity": "上课"}, 0),
            ("", {"relationship": "同桌"}, 0),
            ("trust", {"location": "门口"}, 0),
            ("other", {"feelings": "信任"}, 0),
            ("boundary", {"attitude": "不再把笔记交给你"}, -2),
        ]:
            payload = json.dumps({"characters": {"露娜": fields}})
            raw = f'<reply>正文</reply><status affection_change="-2" affection_event="{event}"/><state_update>{payload}</state_update>'
            self.assertEqual(expected, extract_xml_block(raw)["affection_change"])

    def test_model_feelings_list_is_normalized_without_relaxing_other_fields(self):
        import json
        for words in (["信赖", "戒备"], [], ["信任", None], ["a"] * 4):
            patch = {"characters": {"露娜": {"feelings": words, "intent": None}}}
            data = extract_xml_block("正文<state_update>" + json.dumps(patch) + "</state_update>")
            if words == ["信赖", "戒备"]:
                self.assertEqual({"feelings": "信赖、戒备", "intent": None},
                                 data["role_state_patch"]["characters"]["露娜"])
            else:
                self.assertNotIn("role_state_patch", data)

    def test_extra_keys_and_placeholder_nulls_do_not_discard_valid_scene(self):
        raw = '<state_update>{"scene":"书店","characters":{"甲":{"posture":null,"holding":null,"extra":"x"}}}</state_update>'
        with self.assertLogs("services.conversation.reply_parser", level="WARNING") as logs:
            result = extract_xml_block("正文" + raw)
        self.assertIn("result=partial", logs.output[0])
        self.assertEqual({"scene": "书店", "characters": {"甲": {"holding": None}}}, result["role_state_patch"])
        from services.conversation.role_state_schema import validate_patch
        with self.assertRaises(ValueError):
            validate_patch({"scene": "书店", "extra": "x"}, manual=True)

    def test_misplaced_affection_event_never_enters_body(self):
        raw = '<reply>正文</reply><status emotion="平静" affection_change="1"/><affection_event>boundary</affection_event><state_update>{}</state_update>'
        self.assertEqual("正文", extract_xml_block(raw)["reply"])
        self.assertEqual("正文", extract_stream_reply_prefix(raw))
        self.assertEqual("正文", extract_stream_reply_prefix("正文<affection_event>trust"))

    def test_paired_location_round_trips_without_changing_storage(self):
        import json
        from services.conversation.prompting.templates import _format_assistant_xml
        from services.conversation.role_state_schema import merge_state, validate_patch
        patch = {"scene": "图书馆", "characters": {"甲": {"location": "借阅台", "holding": None}}}
        raw = _format_assistant_xml("正文", state_patch=json.dumps(patch))
        self.assertIn('"location": {"scene": "图书馆", "position": "借阅台"}', raw)
        self.assertEqual(patch, extract_xml_block(raw)["role_state_patch"])
        start = {"scene": "走廊", "characters": {"甲": {"holding": "书", "plans": "周末出游"}}}
        self.assertEqual({"scene": "图书馆", "characters": {"甲": {"location": "借阅台", "plans": "周末出游"}}},
                         merge_state(start, extract_xml_block(raw)["role_state_patch"]))
        pair = {"scene": "车站", "position": "门外"}
        with self.assertRaises(ValueError):
            validate_patch({"characters": {"甲": {"location": pair}}}, manual=True)
        same_scene = {"characters": {"甲": {"location": pair},
                                     "乙": {"location": dict(pair, position="站台")}}}
        result = extract_xml_block("正文<state_update>" + json.dumps(same_scene) + "</state_update>")
        self.assertEqual({"scene": "车站", "characters": {"甲": {"location": "门外"},
                                                           "乙": {"location": "站台"}}}, result["role_state_patch"])
        for data in ({"scene": "室内", "characters": {"甲": {"location": pair}}},
                     {"characters": {"甲": {"location": pair}, "乙": {"location": dict(pair, scene="店内")}}},
                     {"characters": {"甲": {"location": {"scene": "错误"}}}}):
            self.assertNotIn("role_state_patch", extract_xml_block("正文<state_update>" + json.dumps(data) + "</state_update>"))

    def test_optional_state_delta_is_validated_and_never_leaks_to_reply(self):
        valid = '{"characters":{"露娜":{"posture":"站着"}}}'
        for data in (valid, '{"scene":null}', '{"unexpected":1}', '{"scene":', '{"scene":"' + '长' * 301 + '"}'):
            with self.subTest(data=data):
                raw = '<reply>正文</reply><status emotion="平静"/><state_update>' + data + '</state_update>'
                result = extract_xml_block(raw)
                self.assertEqual("正文", result["reply"])
                self.assertEqual(data == valid, "role_state_patch" in result)
        self.assertEqual("正文", extract_xml_block('正文<state_update>{"scene":')["reply"])
        self.assertEqual("正文", extract_xml_block('正文<state_update')["reply"])
        self.assertEqual("正文", extract_xml_block('正文<state_update>{"scene":"</state_update>"}</state_update>')["reply"])

    def test_stream_state_delta_without_status_never_leaks(self):
        raw = '一段足够长的正文用于检测流式边界并保证状态协议不进入正文。<state_update>{"scene":"窗边"}</state_update>'
        emitted = ""
        for index in range(1, len(raw) + 1):
            prefix = extract_stream_reply_prefix(raw[:index])
            length = max(0, len(prefix) - 24)
            if prefix.startswith(emitted) and length > len(emitted):
                emitted += prefix[len(emitted):length]
        self.assertTrue(extract_xml_block(raw)["reply"].startswith(emitted))
        self.assertNotIn("state_update", emitted)

    def test_parses_status_attributes_in_any_order(self):
        parsed = extract_xml_block(
            '<reply>你好</reply>'
            '<status affection_change="2" emotion="开心"/>'
        )

        self.assertEqual("你好", parsed["reply"])
        self.assertEqual("开心", parsed["emotion_tag"])
        self.assertEqual(2, parsed["affection_change"])

    def test_flattens_nested_and_malformed_reply_wrappers(self):
        cases = (
            "<reply><reply>正文</reply></reply>",
            "<reply>正文</reply</reply>",
            "正文</reply>",
            "<replay>正文</replay>",
            "正文</replay>",
        )

        for raw in cases:
            with self.subTest(raw=raw):
                self.assertEqual("正文", extract_xml_block(raw)["reply"])

    def test_missing_open_tag_does_not_leak_closing_tag_into_body(self):
        parsed = extract_xml_block(
            '没有开标签的正文</reply>\n'
            '<status emotion="平静" affection_change="0"/>'
        )

        self.assertEqual("没有开标签的正文", parsed["reply"])

    def test_plain_text_remains_supported(self):
        parsed = extract_xml_block("普通纯文本回复")

        self.assertEqual("普通纯文本回复", parsed["reply"])
        self.assertEqual("平静", parsed["emotion_tag"])
        self.assertEqual(0, parsed["affection_change"])

    def test_character_by_character_stream_never_emits_status_markup(self):
        raw = (
            "<reply>这是一段足够长的流式回复正文，用于验证尾部缓冲不会泄漏标签。"
            "</reply><status emotion=\"开心\" affection_change=\"2\"/>"
        )
        emitted = ""
        for index in range(1, len(raw) + 1):
            parsed_prefix = extract_stream_reply_prefix(raw[:index])
            safe_length = max(0, len(parsed_prefix) - 24)
            if (
                parsed_prefix.startswith(emitted)
                and safe_length > len(emitted)
            ):
                emitted += parsed_prefix[len(emitted):safe_length]

        final_reply = extract_xml_block(raw)["reply"]
        self.assertTrue(final_reply.startswith(emitted))
        emitted += final_reply[len(emitted):]
        self.assertEqual(final_reply, emitted)
        self.assertNotIn("<status", emitted)
        self.assertNotIn("</reply", emitted)


if __name__ == "__main__":
    unittest.main()
