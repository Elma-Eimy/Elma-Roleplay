"""模型回复、状态增量和流式正文前缀的容错解析。"""
import json
import logging
import re


_REPLY_TAG_RE = re.compile(
    r"<\s*/?\s*(?:reply|replay)\s*>",
    re.IGNORECASE,
)
_MALFORMED_REPLY_CLOSE_RE = re.compile(
    r"</\s*(?:reply|replay)\s*(?=</|$)",
    re.IGNORECASE,
)
_STATUS_TAG_RE = re.compile(
    r"<\s*status\b([^>]*)/?>",
    re.IGNORECASE | re.DOTALL,
)
_STATUS_CLOSE_RE = re.compile(r"</\s*status\s*>", re.IGNORECASE)
_STATUS_ATTRIBUTE_RE = re.compile(
    r"\b(emotion|affection_change|affection_event)\s*=\s*([\"'])(.*?)\2",
    re.IGNORECASE | re.DOTALL,
)
_STREAM_REPLY_END_RE = re.compile(
    r"</\s*(?:reply|replay)\s*>|<\s*(?:status|state_update|affection_event)\b",
    re.IGNORECASE,
)


logger = logging.getLogger(__name__)


def extract_xml_block(text: str, *, finish_reason=None, diagnose=True) -> dict:
    """容错解析模型的 ``reply/status`` 文本契约。

    模型输出不是可信 XML：它可能缺失开标签、重复包装、产生
    ``</reply</reply>``，或把 reply 拼成 replay。因此这里统一做宽松
    规范化，保证流式与非流式调用得到相同的纯正文，数据库中不残留包装
    标签。
    """
    if not text:
        return {"reply": "", "emotion_tag": "平静", "affection_change": 0}

    text = text.strip()
    # 无论状态 JSON 是否有效，都不能让附属协议进入正文或音频。
    state_match = re.search(r"<\s*state_update\b[^>]*>(.*?)</\s*state_update\s*>", text, re.IGNORECASE | re.DOTALL)
    state_patch = None
    state_start = re.search(r"<\s*state_update\b", text, re.IGNORECASE)
    outcome = "incomplete_tag" if state_start else "missing"
    if state_match:
        try:
            from services.conversation.role_state_schema import normalize_model_patch
            state_patch, skipped = normalize_model_patch(json.loads(state_match.group(1)))
            outcome = "partial" if skipped else "updated" if state_patch else "unchanged"
        except json.JSONDecodeError:
            outcome = "invalid_json"
        except (ValueError, TypeError):
            outcome = "invalid_fields"
    truncated = finish_reason in ("length", "max_tokens")
    if diagnose:
        if truncated:
            outcome = "truncated"
        log = logger.info if outcome in ("updated", "unchanged") else logger.warning
        log("state_update result=%s", outcome)
    if state_start:
        # 增量只允许位于正文/status 之后。即使模型错误地提前关闭标签，
        # 其后残余 JSON 也不能回流为正文。
        text = text[:state_start.start()]
    status_match = _STATUS_TAG_RE.search(text)
    attributes = {}
    if status_match:
        attributes = {
            match.group(1).lower(): match.group(3).strip()
            for match in _STATUS_ATTRIBUTE_RE.finditer(status_match.group(1))
        }

    # 偶尔被模型误写成独立标签。不能让事件标签进入正文、流式片段或 TTS。
    event = re.search(r"<\s*affection_event\b[^>]*>", text, re.IGNORECASE)
    if event:
        text = text[:event.start()]
    emotion_tag = attributes.get("emotion") or "平静"
    try:
        affection_change = max(-5, min(5, int(attributes.get("affection_change") or 0)))
    except (TypeError, ValueError):
        affection_change = 0

    # 旧版仅有 status 的回复沿用原计分。三段协议要求事件和关系更新同时存在，
    # 避免模型只因为普通动作、情绪变化或无效增量就推动长期好感。
    # 长度截断可能恰好停在 status 之后，不能按完整的旧版回复结算。
    if affection_change and (state_start or truncated):
        actors = (state_patch or {}).get("characters", {})
        if attributes.get("affection_event") not in {"trust", "boundary", "bond"} or not any(
            "relationship" in fields or "attitude" in fields or "feelings" in fields
            for fields in actors.values()
        ):
            affection_change = 0

    # 删除所有外层或嵌套的 reply/replay 包装。与只截取首个闭标签相比，
    # 这种处理不会把嵌套开标签或残缺闭标签保存进正文。
    reply = _STATUS_TAG_RE.sub("", text)
    reply = _STATUS_CLOSE_RE.sub("", reply)
    reply = _REPLY_TAG_RE.sub("", reply)
    reply = _MALFORMED_REPLY_CLOSE_RE.sub("", reply)
    reply = reply.strip()

    result = {
        "reply": reply,
        "emotion_tag": emotion_tag,
        "affection_change": affection_change,
    }
    if state_patch is not None:
        result["role_state_patch"] = state_patch
    return result


def extract_stream_reply_prefix(text: str) -> str:
    """解析当前流中可以视为正文的前缀，不让尾随 status 进入 SSE。

    未完整的控制标签由调用方的短尾部缓冲保护；一旦 reply 闭标签或 status
    起始完整可识别，就固定正文边界。
    """
    if not text:
        return ""
    end_match = _STREAM_REPLY_END_RE.search(text)
    reply_source = text[:end_match.start()] if end_match else text
    return extract_xml_block(reply_source, diagnose=False)["reply"]


# 兼容性别名
_extract_xml_block = extract_xml_block
