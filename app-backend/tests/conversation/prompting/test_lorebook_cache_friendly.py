"""世界书缓存友好分流回归测试，验证静态前缀不因关键词触发而抖动。"""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core.config import settings
from services.conversation.prompting.compiler import build_chat_messages


def _character_with_book(entries, **overrides):
    extensions = {
        "character_book": {
            "token_budget": 100000,
            "entries": entries,
        }
    }
    values = {
        "name": "露娜",
        "description": "月光城的守夜人。",
        "personality": "冷静而温柔。",
        "scenario": "深夜的城墙。",
        "mes_example": "<START>\n{{user}}: 今晚安静吗？\n{{char}}: 风雪刚停。",
        "system_prompt_override": "",
        "post_history_instructions": "",
        "extensions": json.dumps(extensions, ensure_ascii=False),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _prefix_before_history(messages: list[dict]) -> list[dict]:
    """提取位于对话历史与动态背景之前的全部静态前缀消息。"""
    end_index = next(
        (i for i, msg in enumerate(messages) if "【对话示例结束】" in msg["content"]),
        1,
    )
    return messages[: end_index + 1]


class LorebookCacheFriendlyTests(unittest.TestCase):
    def test_constant_entries_stay_in_prefix_while_keyword_entries_sink_to_dynamic_context(self):
        character = _character_with_book(
            [
                {
                    "content": "常驻铁律：城墙不可离岗。",
                    "constant": True,
                    "position": "before_char",
                    "insertion_order": 10,
                },
                {
                    "keys": ["银钥匙"],
                    "content": "前置密钥：银钥匙打开北门密室。",
                    "constant": False,
                    "position": "before_char",
                    "insertion_order": 20,
                },
                {
                    "keys": ["黑塔"],
                    "content": "定义后秘闻：黑塔地下藏有星盘。",
                    "constant": False,
                    "position": "after_char",
                    "insertion_order": 30,
                },
                {
                    "keys": ["暗号"],
                    "content": "{{user}}: 天王盖地虎\n{{char}}: 宝塔镇河妖",
                    "constant": False,
                    "position": "before_examples",
                    "insertion_order": 40,
                },
                {
                    "keys": ["旧地图"],
                    "content": "示例后补充：旧地图标注了暗渠。",
                    "constant": False,
                    "position": "after_examples",
                    "insertion_order": 50,
                },
                {
                    "keys": ["银钥匙"],
                    "content": "作者注释顶部补充。",
                    "constant": False,
                    "position": "top_an",
                    "insertion_order": 60,
                },
            ]
        )
        history = [{"role": "user", "content": "我们在城门口汇合。"}]

        with patch.object(settings, "APP_LOREBOOK_CACHE_FRIENDLY", True):
            quiet_turn = build_chat_messages(character, None, history, "今晚风大吗？", user_nickname="小明")
            triggered_turn = build_chat_messages(
                character,
                None,
                history,
                "我拿着银钥匙和黑塔日志过来了。",
                user_nickname="小明",
            )

        quiet_prefix = _prefix_before_history(quiet_turn)
        triggered_prefix = _prefix_before_history(triggered_turn)
        # 无论是否触发关键词，静态前缀必须逐字节一致，保证 KV Cache 命中
        self.assertEqual(quiet_prefix, triggered_prefix)
        prefix_joined = "\n".join(msg["content"] for msg in triggered_prefix)
        self.assertIn("常驻铁律：城墙不可离岗。", prefix_joined)
        self.assertNotIn("银钥匙打开北门密室", prefix_joined)
        self.assertNotIn("黑塔地下藏有星盘", prefix_joined)
        self.assertNotIn("宝塔镇河妖", prefix_joined)
        self.assertNotIn("旧地图标注了暗渠", prefix_joined)

        dynamic_msg = next(
            msg for msg in triggered_turn if msg["role"] == "system" and "【当前回合动态背景】" in msg["content"]
        )
        self.assertIn('position="dynamic_cache_friendly"', dynamic_msg["content"])
        self.assertIn("银钥匙打开北门密室", dynamic_msg["content"])
        self.assertIn("黑塔地下藏有星盘", dynamic_msg["content"])
        with patch.object(settings, "APP_LOREBOOK_CACHE_FRIENDLY", True):
            next_turn = build_chat_messages(
                character, None, history + [
                    {"role": "assistant", "content": "好。"},
                    {"role": "user", "content": "今晚风大吗？"},
                    {"role": "assistant", "content": "有一点。"},
                ], "带上银钥匙。", user_nickname="小明",
            )
        # 上一轮的动态背景不属于可复用历史。
        end = next(i for i, msg in enumerate(quiet_turn) if "【当前回合动态背景】" in msg["content"])
        self.assertEqual(quiet_turn[:end], next_turn[:end])
        self.assertIn('position="top_an"', dynamic_msg["content"])

    def test_triggered_examples_keep_roles_and_card_order(self):
        character = _character_with_book([
            {"keys": ["暗号"], "position": position, "content": "{{user}}: 问\n{{char}}: " + answer}
            for position, answer in [("before_examples", "前例"), ("after_examples", "后例")]
        ])
        with patch.object(settings, "APP_LOREBOOK_CACHE_FRIENDLY", False):
            baseline = build_chat_messages(character, None, [], "暗号")
        with patch.object(settings, "APP_LOREBOOK_CACHE_FRIENDLY", True):
            actual = build_chat_messages(character, None, [], "暗号")
        self.assertEqual(baseline, actual)
        quiet = build_chat_messages(character, None, [], "普通对话")
        self.assertEqual(quiet[0], actual[0])
        self.assertEqual(0, actual.cache_breakpoints[0])
        self.assertIn("【对话示例结束】", actual[actual.cache_breakpoints[-1]]["content"])
        replies = [msg["content"] for msg in actual if msg["role"] == "assistant"]
        self.assertEqual(3, len(replies))
        for text, reply in zip(["前例", "风雪刚停。", "后例"], replies):
            self.assertIn(f"<reply>{text}</reply>", reply)

    def test_disabling_cache_friendly_keeps_keyword_entries_in_original_prefix_positions(self):
        character = _character_with_book(
            [
                {
                    "keys": ["银钥匙"],
                    "content": "定义后秘闻：银钥匙打开北门密室。",
                    "constant": False,
                    "position": "after_char",
                    "insertion_order": 20,
                },
            ]
        )
        with patch.object(settings, "APP_LOREBOOK_CACHE_FRIENDLY", False):
            messages = build_chat_messages(character, None, [], "带上银钥匙。", user_nickname="小明")

        prefix_joined = "\n".join(msg["content"] for msg in _prefix_before_history(messages))
        self.assertIn('position="after_char"', prefix_joined)
        self.assertIn("银钥匙打开北门密室", prefix_joined)
        dynamic_joined = "\n".join(
            msg["content"] for msg in messages if "【当前回合动态背景】" in msg["content"]
        )
        self.assertNotIn("dynamic_cache_friendly", dynamic_joined)

    def test_extensions_constant_stays_in_prefix_while_probabilistic_constant_sinks(self):
        character = _character_with_book(
            [
                {
                    "content": "扩展常驻：必须先核验通行令。",
                    "extensions": {"constant": True},
                    "position": "before_char",
                    "insertion_order": 10,
                },
                {
                    "content": "别名常驻：夜间禁止鸣笛。",
                    "constant_activation": True,
                    "use_probability": False,
                    "probability": 10,
                    "position": "after_char",
                    "insertion_order": 20,
                },
                {
                    "content": "概率常驻：偶尔会有巡夜钟声。",
                    "constant": True,
                    "probability": 50,
                    "position": "after_char",
                    "insertion_order": 30,
                },
            ]
        )
        with patch.object(settings, "APP_LOREBOOK_CACHE_FRIENDLY", True), \
                patch("services.lorebook.lorebook_engine.random.random", return_value=0.1):
            messages = build_chat_messages(character, None, [], "我走到南门了。", user_nickname="小明")

        prefix_joined = "\n".join(msg["content"] for msg in _prefix_before_history(messages))
        self.assertIn("扩展常驻：必须先核验通行令。", prefix_joined)
        self.assertIn("别名常驻：夜间禁止鸣笛。", prefix_joined)
        self.assertNotIn("概率常驻：偶尔会有巡夜钟声。", prefix_joined)

        dynamic_msg = next(
            msg for msg in messages if msg["role"] == "system" and "【当前回合动态背景】" in msg["content"]
        )
        self.assertIn("概率常驻：偶尔会有巡夜钟声。", dynamic_msg["content"])
