"""Claude 显式 Prompt Caching 断点注入与不兼容中转自动回退工具。"""

from __future__ import annotations

from typing import Any


_EXAMPLE_END_MARKER = "【对话示例结束】"
_DYNAMIC_CONTEXT_MARKER = "【当前回合动态背景】"
_CONTEXT_SUMMARY_MARKER = "【较早对话的压缩摘要】"
_OUTPUT_CONTRACT_MARKER = "【重要：输出格式要求】"
_GROUP_MEMBER_HISTORY_MARKER = "【其他成员的可见历史资料】"
_AT_DEPTH_LOREBOOK_PREFIX = '<lorebook_knowledge position="at_depth"'
_LOREBOOK_MARKER = "<lorebook_knowledge position="
_EPHEMERAL_CACHE_CONTROL = {"type": "ephemeral"}


def is_claude_model(model: str | None) -> bool:
    """判断模型标识是否为需要显式 cache_control 断点的 Claude 系列。"""
    if not isinstance(model, str):
        return False
    return "claude" in model.strip().lower()


def _message_text(message: Any) -> str:
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            item.get("text", "")
            for item in content
            if isinstance(item, dict) and isinstance(item.get("text"), str)
        ]
        return "\n".join(parts)
    return ""


def _is_dynamic_or_trailing_system(text: str) -> bool:
    stripped = text.lstrip()
    return (
        stripped.startswith(_DYNAMIC_CONTEXT_MARKER)
        or stripped.startswith(_CONTEXT_SUMMARY_MARKER)
        or stripped.startswith(_OUTPUT_CONTRACT_MARKER)
        or stripped.startswith(_GROUP_MEMBER_HISTORY_MARKER)
        or stripped.startswith(_AT_DEPTH_LOREBOOK_PREFIX)
    )


def _find_static_prefix_breakpoint(messages: list[dict]) -> int | None:
    """定位静态人设与对话示例结束位置的索引，排除压缩摘要与动态背景。"""
    prefix_limit = len(messages)
    for idx, msg in enumerate(messages):
        if msg.get("role") == "system" and _is_dynamic_or_trailing_system(_message_text(msg)):
            prefix_limit = idx
            break

    for idx in range(prefix_limit - 1, -1, -1):
        msg = messages[idx]
        if msg.get("role") == "system" and _EXAMPLE_END_MARKER in _message_text(msg):
            return idx

    last_static: int | None = None
    for idx in range(prefix_limit):
        msg = messages[idx]
        if msg.get("role") != "system":
            break
        last_static = idx
    return last_static


def _find_history_breakpoint(messages: list[dict], prefix_idx: int | None) -> int | None:
    """定位动态背景之前最后一条历史消息的索引，用于增量命中多轮历史 KV。"""
    min_allowed = -1 if prefix_idx is None else prefix_idx
    # @ Depth 随回合向后移动。断点若跨过它，下一轮将无法复用这次写入的历史。
    for idx in range(min_allowed + 1, len(messages)):
        if _message_text(messages[idx]).lstrip().startswith(_AT_DEPTH_LOREBOOK_PREFIX):
            # Depth 0 可能位于本轮用户之后，仍需以真实输入为上界。
            history_limit = idx
            break
    else:
        history_limit = len(messages)

    for idx in range(len(messages) - 1, -1, -1):
        msg = messages[idx]
        if msg.get("role") == "system" and _message_text(msg).lstrip().startswith(_DYNAMIC_CONTEXT_MARKER):
            candidate = min(idx, history_limit) - 1
            return candidate if candidate > min_allowed else None

    for idx in range(len(messages) - 1, -1, -1):
        msg = messages[idx]
        if msg.get("role") == "user" and _LOREBOOK_MARKER not in _message_text(msg):
            candidate = min(idx, history_limit) - 1
            return candidate if candidate > min_allowed else None

    return None


def _attach_cache_control(message: dict) -> dict | None:
    """返回附加了 cache_control 的消息浅拷贝；无法安全标注时返回 None。"""
    content = message.get("content")
    if isinstance(content, str):
        if not content.strip():
            return None
        updated = dict(message)
        updated["content"] = [
            {
                "type": "text",
                "text": content,
                "cache_control": dict(_EPHEMERAL_CACHE_CONTROL),
            }
        ]
        return updated

    if isinstance(content, list):
        new_blocks = [dict(block) if isinstance(block, dict) else block for block in content]
        for idx in range(len(new_blocks) - 1, -1, -1):
            block = new_blocks[idx]
            if (
                isinstance(block, dict)
                and block.get("type") == "text"
                and isinstance(block.get("text"), str)
                and block["text"].strip()
            ):
                if "cache_control" in block:
                    return None
                block["cache_control"] = dict(_EPHEMERAL_CACHE_CONTROL)
                updated = dict(message)
                updated["content"] = new_blocks
                return updated
    return None


def apply_claude_cache_control(
    model: str | None,
    messages: list[dict],
    *,
    enabled: bool = True,
) -> tuple[list[dict], bool]:
    """为 Claude 模型在静态前缀尾与历史对话尾注入最多 2 个 ephemeral 断点。

    不修改传入的 messages 列表及其内部字典对象。
    """
    if not enabled or not messages or not is_claude_model(model):
        return messages, False

    breakpoint_indices = getattr(messages, "cache_breakpoints", None)
    if breakpoint_indices is None:
        # 非角色生成与旧调用方没有编译元数据，沿用原有标记识别。
        prefix_idx = _find_static_prefix_breakpoint(messages)
        history_idx = _find_history_breakpoint(messages, prefix_idx)
        breakpoint_indices = tuple(idx for idx in (prefix_idx, history_idx) if idx is not None)

    if not breakpoint_indices:
        return messages, False

    prepared = list(messages)
    applied = False
    for idx in breakpoint_indices:
        tagged = _attach_cache_control(prepared[idx])
        if tagged is not None:
            prepared[idx] = tagged
            applied = True

    if not applied:
        return messages, False
    return prepared, True


def is_cache_control_unsupported_error(exc: BaseException) -> bool:
    """识别上游 OpenAI 兼容中转不支持 cache_control 或数组型 content 的 400/422 错误。"""
    status_code = getattr(exc, "status_code", None)
    if status_code is not None and status_code not in (400, 422):
        return False
    if status_code is None and type(exc).__name__ not in (
        "BadRequestError",
        "UnprocessableEntityError",
    ):
        return False

    message = str(exc).lower()
    markers = (
        "cache_control",
        "ephemeral",
        "content must be a string",
        "content should be a string",
        "expected string",
        "expected a string",
        "valid string",
        "type 'string'",
        "unmarshal array",
        "invalid content",
        "unsupported content",
        "not a string",
    )
    return any(marker in message for marker in markers)
