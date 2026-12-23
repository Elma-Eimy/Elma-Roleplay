"""无特定模型分词器（Tokenizer）的启发式 Prompt Token 范围估算。

本模块仅用于观察/测量：绝不会重写或裁剪消息。
"""

from __future__ import annotations

import math
import re
from typing import Any, Iterable


ESTIMATION_METHOD = "heuristic_v2"
SECTION_ORDER = (
    "character",
    "examples",
    "context_summary",
    "recent_history",
    "scenario",
    "cognition",
    "status",
    "lorebook",
    "long_term_memory",
    "graph",
    "current_user_message",
    "depth_prompt", "ongoing_events", "pending_memories", "role_state",
    "memory_guidance", "phi", "output_format", "state_protocol", "state_review",
    "group_context", "group_anchor", "group_contract",
    "other",
)

TAG_TO_SECTION = {
    "context_summary": "context_summary",
    "current_scenario": "scenario",
    "cognition_state": "cognition",
    "current_status": "status",
    "current_role_state": "status",
    "lorebook_knowledge": "lorebook",
    "recalled_memories": "long_term_memory",
    "factual_relationships": "graph",
}
TAG_BLOCK_RE = re.compile(
    r"<(context_summary|current_scenario|cognition_state|current_status|current_role_state|lorebook_knowledge|"
    r"recalled_memories|factual_relationships)(?:\s[^>]*)?>.*?</\1>",
    re.DOTALL,
)
GENERATED_LOREBOOK_RE = re.compile(
    r"<lorebook_knowledge\s+position=",
    re.IGNORECASE,
)
CURRENT_USER_MARKER = "【当前用户的最新消息：】"
EXAMPLE_CONTEXT_MARKER = "【对话示例说明】"
EXAMPLE_END_MARKER = "【对话示例结束】"


def estimate_text_tokens(text: str | None) -> dict[str, int]:
    """针对混合中文/拉丁文文本，返回一个故意放宽的 Token 估算值。"""
    value = text or ""
    if not value:
        return {
            "characters": 0,
            "estimated_tokens": 0,
            "lower_bound": 0,
            "upper_bound": 0,
        }

    # 连续叙述常能合并分词，编号、年份两侧的短汉字段则较难合并。
    runs = re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+", value)
    cjk_count = sum(map(len, runs))
    cjk_tokens = sum(min(len(run), len(run) * 0.56 + 1) for run in runs)
    letters = len(re.findall(r"[A-Za-z]", value))
    digits = re.findall(r"[0-9]{1,3}", value)
    digit_count = sum(map(len, digits))
    punctuation = len(re.findall(r"[，。！？《》、：；【】“”‘’（）·]", value))
    nonspace_count = len(re.findall(r"\S", value))
    other_count = nonspace_count - cjk_count - letters - digit_count - punctuation

    lower = math.ceil(cjk_count * 0.50 + (letters + digit_count) / 5 + (other_count + punctuation) * 0.25)
    estimated = math.ceil(cjk_tokens + letters / 4 + len(digits) + punctuation + other_count * 0.60)
    upper = math.ceil(cjk_count * 1.50 + letters / 3 + digit_count + (other_count + punctuation) * 2)

    lower = max(1, lower)
    estimated = max(lower, estimated)
    upper = max(estimated, upper)
    return {
        "characters": len(value),
        "estimated_tokens": estimated,
        "lower_bound": lower,
        "upper_bound": upper,
    }


def _empty_estimate() -> dict[str, int]:
    return {
        "characters": 0,
        "estimated_tokens": 0,
        "lower_bound": 0,
        "upper_bound": 0,
    }


def _add_estimate(target: dict[str, int], addition: dict[str, int]) -> None:
    for key in ("characters", "estimated_tokens", "lower_bound", "upper_bound"):
        target[key] += addition[key]


def _add_text(section: dict[str, int], text: str | None) -> None:
    _add_estimate(section, estimate_text_tokens(text))


def _split_enhanced_user_content(content: str) -> Iterable[tuple[str, str]]:
    """Yield non-overlapping ``(section, exact_text_fragment)`` pairs."""
    spans = []
    for match in TAG_BLOCK_RE.finditer(content):
        spans.append((match.start(), match.end(), TAG_TO_SECTION[match.group(1)]))

    # 编译器会在最后附加此标记。使用 rfind 可避免包含相同字面量标签的世界书或记忆引用抢占分割点。
    marker_index = content.rfind(CURRENT_USER_MARKER)
    if marker_index >= 0:
        spans.append((marker_index, len(content), "current_user_message"))

    spans.sort(key=lambda item: item[0])
    cursor = 0
    for start, end, section in spans:
        if start < cursor:
            continue
        if start > cursor:
            yield "other", content[cursor:start]
        yield section, content[start:end]
        cursor = end
    if cursor < len(content):
        yield "other", content[cursor:]


def estimate_prompt_tokens(messages: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Estimate a final chat payload and break it down by prompt section."""
    payload = messages or []
    sections = {name: _empty_estimate() for name in SECTION_ORDER}

    sources = getattr(payload, "sources", None)
    if sources is not None:
        trace = []
        for index, (message, parts) in enumerate(zip(payload, sources)):
            offset = 0
            for section, length in parts:
                detail = estimate_text_tokens(message["content"][offset:offset + length])
                _add_estimate(sections[section], detail)
                trace.append({"message_index": index, "section": section, "offset": offset, **detail})
                offset += length
        return _report(payload, sections, trace)

    # 未带编译来源的旧消息仍按标签估算。
    if payload:
        first_content = str(payload[0].get("content", ""))
        example_marker_index = first_content.find(EXAMPLE_CONTEXT_MARKER)
        if example_marker_index >= 0:
            _add_text(sections["character"], first_content[:example_marker_index])
            _add_text(sections["examples"], first_content[example_marker_index:])
        else:
            _add_text(sections["character"], first_content)

    # 正常聊天 Payload 以 PHI / 输出契约 system 消息收尾。它仍属于提示指令，
    # 计入 character 区段；随后再定位其前方真正的当前 user 消息。
    has_post_history_system = bool(
        len(payload) > 1
        and payload[-1].get("role") == "system"
        and not str(payload[-1].get("content", "")).startswith(EXAMPLE_END_MARKER)
    )
    conversation_end = len(payload) - 1 if has_post_history_system else len(payload)
    if has_post_history_system:
        _add_text(sections["character"], str(payload[-1].get("content", "")))

    # compile_message_prefix 会用独立 system 消息收尾示例区；若存在则只在其后定位真实历史与本轮输入。
    example_end_index = None
    for index in range(1, conversation_end):
        message = payload[index]
        if (
            message.get("role") == "system"
            and str(message.get("content", "")).startswith(EXAMPLE_END_MARKER)
        ):
            example_end_index = index
            break

    # @ Depth 0 世界书可能位于真实用户消息之后，其角色本身也可能是 user。
    # 从后向前跳过带生成标记的世界书消息，定位本轮真正的用户原话。
    user_search_floor = example_end_index if example_end_index is not None else -1
    final_user_index = None
    for index in range(conversation_end - 1, user_search_floor, -1):
        message = payload[index]
        content = str(message.get("content", ""))
        if (
            message.get("role") == "user"
            and not GENERATED_LOREBOOK_RE.search(content)
        ):
            final_user_index = index
            break

    # 角色定义可能因 before/after_char 注入而成为首条 system 后的独立
    # system。在首个非 system 消息前，非动态 system 仍属于角色提示区；
    # 若直接进入群聊成员可见历史或动态背景，则停止静态扫描交给后续循环。
    leading_system_indexes = set()
    for index in range(1, conversation_end):
        message = payload[index]
        if message.get("role") != "system":
            break
        content = str(message.get("content", ""))
        if content.startswith(("【其他成员的可见历史资料】", "【当前回合动态背景】", "【较早对话的压缩摘要】")):
            break
        if TAG_BLOCK_RE.search(content):
            for section_name, fragment in _split_enhanced_user_content(content):
                _add_text(sections[section_name], fragment)
        elif content.startswith(EXAMPLE_END_MARKER):
            _add_text(sections["examples"], content)
        else:
            _add_text(sections["character"], content)
        leading_system_indexes.add(index)

    for index, message in enumerate(payload[1:conversation_end], start=1):
        if index in leading_system_indexes or index == final_user_index:
            continue
        content = str(message.get("content", ""))
        # @ Depth 世界书可以使用任意角色，所以按标签而非 role 识别；
        # 同时继续兼容旧版增强 user 中相同的 XML 动态块。
        if TAG_BLOCK_RE.search(content):
            for section_name, fragment in _split_enhanced_user_content(content):
                _add_text(sections[section_name], fragment)
        elif example_end_index is not None and index <= example_end_index:
            _add_text(sections["examples"], content)
        else:
            _add_text(sections["recent_history"], content)

    if final_user_index is not None:
        final_content = str(payload[final_user_index].get("content", ""))
        if CURRENT_USER_MARKER in final_content:
            for section_name, fragment in _split_enhanced_user_content(final_content):
                _add_text(sections[section_name], fragment)
        else:
            _add_text(sections["current_user_message"], final_content)

    return _report(payload, sections)


def _report(payload, sections, trace=None):
    # Chat APIs add role/separator framing that is not present in content.
    # Keep it visible under "other" instead of pretending the section sum is exact.
    message_count = len(payload)
    sections["other"]["estimated_tokens"] += message_count * 4 + (2 if payload else 0)
    sections["other"]["lower_bound"] += message_count * 3 + (1 if payload else 0)
    sections["other"]["upper_bound"] += message_count * 8 + (4 if payload else 0)

    total = _empty_estimate()
    for estimate in sections.values():
        _add_estimate(total, estimate)

    return {
        **total,
        "method": ESTIMATION_METHOD,
        "is_exact": False,
        "sections": sections,
        **({"sources": trace} if trace is not None else {}),
    }


def format_prompt_metrics_log(session_id: int, estimate: dict[str, Any]) -> str:
    active_sections = ", ".join(
        f"{name}={values['estimated_tokens']}"
        for name, values in estimate["sections"].items()
        if values["estimated_tokens"] > 0
    )
    return (
        f"[PROMPT METRICS] session_id={session_id} "
        f"estimated={estimate['estimated_tokens']} "
        f"range={estimate['lower_bound']}-{estimate['upper_bound']} "
        f"characters={estimate['characters']} sections=[{active_sections}]"
    )
