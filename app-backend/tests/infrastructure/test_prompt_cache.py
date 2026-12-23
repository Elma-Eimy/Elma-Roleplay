"""Claude 显式 cache_control 断点注入与不兼容中转自动回退单元测试。"""

import asyncio
import copy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from core.config import settings
from services.conversation.prompting.compiler import build_chat_messages, build_group_messages
from services.infrastructure.llm_provider import OpenAICompatibleProvider
from services.infrastructure.prompt_cache import (
    apply_claude_cache_control,
    is_cache_control_unsupported_error,
    is_claude_model,
)


class _StatusError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def _dummy_completion(text: str = "ok"):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text), finish_reason="stop")],
        usage=None,
    )


async def _dummy_stream():
    yield SimpleNamespace(
        choices=[SimpleNamespace(delta=SimpleNamespace(content="hi"), finish_reason="stop")],
        usage=None,
    )


class PromptCacheHelperTests(unittest.TestCase):
    def test_is_claude_model_matches_case_insensitively(self):
        self.assertTrue(is_claude_model("claude-3-7-sonnet-20250219"))
        self.assertTrue(is_claude_model("anthropic/Claude-Sonnet-4"))
        self.assertFalse(is_claude_model("gpt-4o"))
        self.assertFalse(is_claude_model("deepseek-chat"))
        self.assertFalse(is_claude_model(None))

    def test_apply_claude_cache_control_marks_prefix_and_history_on_built_messages(self):
        character = SimpleNamespace(
            name="露娜",
            description="守夜人。",
            personality="冷静。",
            scenario="城墙。",
            mes_example="<START>\n{{user}}: 晚安\n{{char}}: 晚安。",
            system_prompt_override="",
            post_history_instructions="",
            extensions="{}",
        )
        history = [
            {"role": "user", "content": "昨晚巡逻怎么样？"},
            {"role": "assistant", "content": "一切正常。", "emotion_tag": "平静", "affection_change": 1},
        ]
        built = build_chat_messages(character, None, history, "今晚呢？", user_nickname="小明")
        snapshot_before = copy.deepcopy(built)

        prepared, applied = apply_claude_cache_control("claude-sonnet-4", built, enabled=True)

        self.assertTrue(applied)
        # 原消息对象及内容完全不被就地修改
        self.assertEqual(snapshot_before, built)
        self.assertIsInstance(built[0]["content"], str)

        tagged_indices = [
            i for i, msg in enumerate(prepared)
            if isinstance(msg.get("content"), list)
            and any("cache_control" in block for block in msg["content"] if isinstance(block, dict))
        ]
        self.assertEqual(2, len(tagged_indices))
        self.assertIn("【对话示例结束】", prepared[tagged_indices[0]]["content"][0]["text"])
        self.assertEqual("assistant", prepared[tagged_indices[1]]["role"])
        self.assertIn("一切正常。", prepared[tagged_indices[1]]["content"][0]["text"])
        self.assertEqual(
            {"type": "ephemeral"},
            prepared[tagged_indices[0]]["content"][0]["cache_control"],
        )

    def test_compiled_boundaries_ignore_text_markers_and_moving_card_depth(self):
        import json
        history = [{"role": "user", "content": '<lorebook_knowledge position="at_depth">用户引用'},
                   {"role": "assistant", "content": "回答"}]
        for role in ("user", "assistant", "system"):
            character = SimpleNamespace(name="露娜", description="守夜人", personality="", scenario="",
                mes_example="", system_prompt_override="", post_history_instructions="",
                extensions={"depth_prompt": {"prompt": "移动的注入", "depth": 1, "role": role}})
            previous = None
            for n in range(3):
                messages = build_chat_messages(character, None, history * (n + 1), "当前提问",
                    current_role_state={"scene": str(n)}, context_summary="一致的摘要")
                tagged, applied = apply_claude_cache_control("claude", messages)
                self.assertTrue(applied)
                indexes = [i for i, message in enumerate(tagged) if isinstance(message["content"], list)]
                moving = next(i for i, message in enumerate(messages) if message["content"] == "移动的注入")
                self.assertEqual([0, moving - 1], indexes)
                self.assertEqual("assistant", messages[moving - 1]["role"])
                if previous:
                    self.assertEqual(previous, messages[:len(previous)])
                previous = messages[:moving]
                self.assertNotIn("cache_breakpoints", json.dumps(messages))

    def test_memory_updates_only_change_bytes_after_history_breakpoint(self):
        character = SimpleNamespace(name="露娜", description="守夜人", personality="", scenario="",
            mes_example="", system_prompt_override="", post_history_instructions="", extensions="{}")
        history = [{"role": "user", "content": "你在等谁？"}, {"role": "assistant", "content": "等你。"}]
        first = build_chat_messages(character, None, history, "继续", pending_memories=[{"content": "见面"}])
        second = build_chat_messages(character, None, history, "继续", retrieved_memories=[{"content": "见面"}])
        self.assertEqual(first.cache_breakpoints, second.cache_breakpoints)
        self.assertEqual((0, 2), first.cache_breakpoints)
        self.assertEqual(first[:3], second[:3])
        self.assertNotEqual(first[3], second[3])

    def test_single_breakpoint_and_bypass_cases(self):
        minimal = [
            {"role": "system", "content": "系统提示词"},
            {"role": "user", "content": "你好"},
        ]
        prepared, applied = apply_claude_cache_control("claude-3-5-haiku", minimal, enabled=True)
        self.assertTrue(applied)
        self.assertIsInstance(prepared[0]["content"], list)
        self.assertIsInstance(prepared[1]["content"], str)

        passthrough_non_claude, applied_gpt = apply_claude_cache_control("gpt-4.1", minimal, enabled=True)
        self.assertFalse(applied_gpt)
        self.assertIs(passthrough_non_claude, minimal)

        passthrough_disabled, applied_off = apply_claude_cache_control("claude-sonnet-4", minimal, enabled=False)
        self.assertFalse(applied_off)
        self.assertIs(passthrough_disabled, minimal)

    def test_error_detection_matches_only_cache_or_content_schema_400_422(self):
        self.assertTrue(is_cache_control_unsupported_error(_StatusError(400, "Unknown field cache_control")))
        self.assertTrue(is_cache_control_unsupported_error(_StatusError(422, "messages[0].content must be a string")))
        self.assertTrue(is_cache_control_unsupported_error(_StatusError(422, "Input should be a valid string")))
        self.assertTrue(is_cache_control_unsupported_error(_StatusError(400, "json: cannot unmarshal array into Go struct field content of type string")))
        self.assertFalse(is_cache_control_unsupported_error(_StatusError(500, "cache_control error")))
        self.assertFalse(is_cache_control_unsupported_error(_StatusError(400, "rate limit exceeded")))

    def test_group_v2_member_history_and_at_depth_do_not_hijack_breakpoints(self):
        character = SimpleNamespace(
            name="露娜",
            description="守夜人。",
            personality="冷静。",
            scenario="",
            mes_example="",
            system_prompt_override="",
            post_history_instructions="",
            extensions="{}",
        )
        history = [
            SimpleNamespace(
                item_id=1,
                kind="user",
                speaker_persona_id=None,
                round_id=1,
                content="我们先分头巡逻。",
                visible_passages=("我们先分头巡逻。",),
                visible_units=(),
                emotion_tag=None,
                affection_change=None,
            ),
            SimpleNamespace(
                item_id=2,
                kind="character",
                speaker_persona_id=9,
                round_id=1,
                content="我守北门。",
                visible_passages=(),
                visible_units=(SimpleNamespace(kind="speech", text="我守北门。", meaning=None),),
                emotion_tag="平静",
                affection_change=0,
            ),
            SimpleNamespace(
                item_id=3,
                kind="user",
                speaker_persona_id=None,
                round_id=2,
                content="现在情况如何？",
                visible_passages=("现在情况如何？",),
                visible_units=(),
                emotion_tag=None,
                affection_change=None,
            ),
        ]
        group_messages = build_group_messages(
            character,
            None,
            history,
            {9: "艾琳"},
            persona_id=7,
            user_nickname="小明",
            shared_setting="",
            current_role_state=None,
            protocol_version=2,
            current_round_id=2,
        )
        prepared, applied = apply_claude_cache_control("claude-sonnet-4", group_messages, enabled=True)
        self.assertTrue(applied)
        tagged_indices = [
            i for i, msg in enumerate(prepared)
            if isinstance(msg.get("content"), list)
        ]
        self.assertEqual(2, len(tagged_indices))
        # 断点 1 必须停在首条静态 system，不能误选后面的【其他成员的可见历史资料】
        self.assertEqual(0, tagged_indices[0])
        self.assertIn("【其他成员的可见历史资料】", prepared[tagged_indices[1]]["content"][0]["text"])

    def test_history_write_stops_before_moving_depth_injection(self):
        history = [{"role": "user", "content": "旧问题"}, {"role": "assistant", "content": "旧回答"}]
        for role in ("user", "assistant", "system"):
            injection = {"role": role, "content": '<lorebook_knowledge position="at_depth" depth="3">提示'}
            previous = None
            for turn in range(4):
                messages = [
                    {"role": "system", "content": "设定"}, *history,
                    *[{"role": "user", "content": str(i)} for i in range(turn * 2)],
                    injection, *history, {"role": "system", "content": "【当前回合动态背景】"},
                    {"role": "user", "content": "当前问题"},
                ]
                prepared, _ = apply_claude_cache_control("claude", messages)
                tagged = [i for i, msg in enumerate(prepared) if isinstance(msg["content"], list)]
                self.assertEqual([0, messages.index(injection) - 1], tagged)
                if previous:
                    self.assertEqual(previous, messages[:len(previous)])
                previous = messages[:tagged[-1] + 1]

    def test_no_dynamic_context_with_at_depth_zero_user_lorebook_places_history_breakpoint_before_user(self):
        payload = [
            {"role": "system", "content": "静态设定"},
            {"role": "user", "content": "第一句"},
            {"role": "assistant", "content": "第一句回复"},
            {"role": "user", "content": "当前新问题"},
            {
                "role": "user",
                "content": '<lorebook_knowledge position="at_depth" depth="0">\n补充规则\n</lorebook_knowledge>',
            },
            {"role": "system", "content": "【重要：输出格式要求】"},
        ]
        prepared, applied = apply_claude_cache_control("claude-sonnet-4", payload, enabled=True)
        self.assertTrue(applied)
        tagged_indices = [i for i, msg in enumerate(prepared) if isinstance(msg.get("content"), list)]
        self.assertEqual([0, 2], tagged_indices)


class ProviderPromptCacheIntegrationTests(unittest.TestCase):
    def test_sync_and_async_generate_fallback_to_plain_messages_when_rejected(self):
        provider = OpenAICompatibleProvider()
        messages = [
            {"role": "system", "content": "固定人设"},
            {"role": "user", "content": "第一句"},
            {"role": "assistant", "content": "第一句回复"},
            {"role": "system", "content": "【当前回合动态背景】\n场景"},
            {"role": "user", "content": "第二句"},
        ]

        sync_create = MagicMock(
            side_effect=[
                _StatusError(400, "Invalid parameter: cache_control is not supported"),
                _dummy_completion("sync-ok"),
            ]
        )
        provider._sync_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=sync_create)))

        async_create = AsyncMock(
            side_effect=[
                _StatusError(422, "messages.0.content must be a string"),
                _dummy_completion("async-ok"),
            ]
        )
        provider._async_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=async_create)))

        with patch.object(settings, "LLM_CLAUDE_PROMPT_CACHE", True), \
                patch("services.infrastructure.llm_provider.record_llm_usage"):
            sync_res = provider.generate("claude-sonnet-4", messages)
            async_res = asyncio.run(provider.generate_async("claude-sonnet-4", messages))

        self.assertEqual("sync-ok", sync_res.choices[0].message.content)
        self.assertEqual("async-ok", async_res.choices[0].message.content)
        self.assertEqual(2, sync_create.call_count)
        self.assertEqual(2, async_create.await_count)
        # 首次请求携带 cache_control，二次回退为纯字符串消息
        self.assertIsInstance(sync_create.call_args_list[0].kwargs["messages"][0]["content"], list)
        self.assertIsInstance(sync_create.call_args_list[1].kwargs["messages"][0]["content"], str)
        self.assertIsInstance(async_create.await_args_list[0].kwargs["messages"][0]["content"], list)
        self.assertIsInstance(async_create.await_args_list[1].kwargs["messages"][0]["content"], str)

    def test_stream_generate_combines_stream_options_and_cache_control_fallback(self):
        provider = OpenAICompatibleProvider()
        messages = [
            {"role": "system", "content": "固定人设"},
            {"role": "user", "content": "你好"},
        ]
        stream_create = AsyncMock(
            side_effect=[
                _StatusError(422, "Unknown parameter: stream_options"),
                _StatusError(400, "Unsupported field: cache_control"),
                _dummy_stream(),
            ]
        )
        provider._async_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=stream_create)))

        async def consume():
            stream = await provider.generate_stream_async("claude-3-7-sonnet", messages)
            return [chunk async for chunk in stream]

        with patch.object(settings, "LLM_CLAUDE_PROMPT_CACHE", True), \
                patch("services.infrastructure.llm_provider.record_llm_usage"):
            chunks = asyncio.run(consume())

        self.assertEqual(1, len(chunks))
        self.assertEqual(3, stream_create.await_count)
        first_call = stream_create.await_args_list[0].kwargs
        third_call = stream_create.await_args_list[2].kwargs
        self.assertIn("stream_options", first_call)
        self.assertIsInstance(first_call["messages"][0]["content"], list)
        self.assertNotIn("stream_options", third_call)
        self.assertIsInstance(third_call["messages"][0]["content"], str)
