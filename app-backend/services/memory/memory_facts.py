"""Shared fact representation for semantic and graph recall (SQLite-owned)."""
import json
import re

_PRIVATE = re.compile(r"【(?:角色不知情|角色不可见|仅作者可见|秘密旁白)】.*?(?=【公开】|$)", re.S)
UNCERTAIN_PREFIXES = {"reported": "【转述】", "inferred": "【推测】"}


def perceived_text(text, *, placeholder="【不可见内容已略】"):
    """Explicit off-screen spans end at the next public marker or message boundary."""
    return _PRIVATE.sub(placeholder, text or "")


def uncertain_fact(text):
    return text.startswith(tuple(UNCERTAIN_PREFIXES.values()))


TEMPORAL_STATUSES = {"unknown", "current", "historical", "planned"}
TEMPORAL_LABELS = {"current": "当前事实", "historical": "历史", "planned": "计划，尚未确认发生"}
_PRESENT_TEMPORAL_NOTES = {
    "目前", "现在", "当前", "如今", "眼下", "现阶段", "当下",
    "now", "currently", "presently",
}


def normalize_temporal(status, note=None):
    status = status if isinstance(status, str) and status in TEMPORAL_STATUSES else "unknown"
    note = " ".join(note.split())[:120] if isinstance(note, str) else ""
    if note and note.casefold() in _PRESENT_TEMPORAL_NOTES:
        if status in {"unknown", "current"}:
            status = "current"
            note = ""
    return status, note or None


def compatible_temporal_statuses(memory_type, temporal_status: str) -> tuple[str, ...]:
    """返回写入查重时可互相匹配的兼容时间状态集合。"""
    status = temporal_status if temporal_status in TEMPORAL_STATUSES else "unknown"
    if status == "planned":
        return ("planned",)
    kind = getattr(memory_type, "value", memory_type)
    if kind in {"fact", "emotion", "relationship"} and status in {"current", "unknown"}:
        return ("current", "unknown")
    if status in {"current", "historical"}:
        return (status, "unknown")
    return (status,)


def temporal_is_compatible(
    left_status: str | None,
    left_note: str | None,
    right_status: str | None,
    right_note: str | None,
    *,
    allow_missing_note: bool = True,
) -> bool:
    """判断两条记忆的故事内时间状态与时间附注是否相容（无明确冲突）。"""
    l_status, l_note = normalize_temporal(left_status, left_note)
    r_status, r_note = normalize_temporal(right_status, right_note)
    if "planned" in {l_status, r_status} and l_status != r_status:
        return False
    known_statuses = {l_status, r_status} - {"unknown"}
    if len(known_statuses) > 1:
        return False
    if l_note == r_note:
        return True
    if allow_missing_note and (l_note is None or r_note is None):
        return True
    return False


def merge_temporal(
    left_status: str | None,
    left_note: str | None,
    right_status: str | None,
    right_note: str | None,
) -> tuple[str, str | None]:
    """合并两条相容记忆的时间状态与附注，优先保留明确状态与非空附注（以右侧新信息优先）。"""
    l_status, l_note = normalize_temporal(left_status, left_note)
    r_status, r_note = normalize_temporal(right_status, right_note)
    resolved_status = r_status if r_status != "unknown" else l_status
    resolved_note = r_note if r_note is not None else l_note
    return resolved_status, resolved_note


def fact_payload(chunk):
    """Both retrieval channels render this record, never independent graph prose."""
    return {
        "id": chunk.id, "content": chunk.content, "event_id": chunk.event_id,
        "memory_type": getattr(chunk.memory_type, "value", chunk.memory_type),
        "importance_score": chunk.importance_score,
        "persona_id": chunk.persona_id, "origin_session_id": chunk.origin_session_id,
        "source_start_message_id": chunk.source_start_message_id,
        "source_message_id": chunk.source_message_id,
        "temporal_status": chunk.temporal_status, "temporal_note": chunk.temporal_note,
    }


def fact_sources_current(chunk, db, _visited=None, *, viewer_id=None, before_message_id=None):
    """Legacy/manual cards retain compatibility; new automatic cards are checked."""
    visited = set() if _visited is None else _visited
    if chunk.id in visited:
        return False
    visited = visited | {chunk.id}
    if chunk.consolidation_id is not None:
        from core.models import MemoryChunk, MemoryConsolidationSource
        originals = db.query(MemoryChunk).join(MemoryConsolidationSource,
            MemoryConsolidationSource.source_id == MemoryChunk.id).filter(
            MemoryConsolidationSource.summary_id == chunk.id).all()
        return len(originals) >= 2 and all(
            fact_sources_current(row, db, visited, viewer_id=viewer_id, before_message_id=before_message_id)
            for row in originals)
    if chunk.source_evidence_json is None:
        return True
    return bool(verified_fact_messages(chunk, db, viewer_id=viewer_id, before_message_id=before_message_id))


def _evidence_groups(chunk):
    """Legacy arrays represent one indivisible set of required messages."""
    from services.memory.graph_evidence import content_fingerprint
    try:
        data = json.loads(chunk.source_evidence_json)
    except (TypeError, ValueError):
        return [], []
    if isinstance(data, list):
        return data, []
    if not isinstance(data, dict) or data.get("version") != 2:
        return [], []
    extra = data.get("alternatives")
    if not isinstance(extra, list) or data.get("content_hash") != content_fingerprint(chunk.content):
        extra = []
    return data.get("primary"), extra


def _source_ids(group):
    if not isinstance(group, list) or not group or any(
        not isinstance(item, dict) or type(item.get("id")) is not int
        or not isinstance(item.get("hash"), str) or len(item["hash"]) != 64 for item in group
    ):
        return []
    ids = [item["id"] for item in group]
    return ids if len(set(ids)) == len(ids) else []


def record_repeat_evidence(chunk, card, *, independent=False):
    """A same decision alone need not cover every detail in the original fact."""
    from services.memory.graph_evidence import content_fingerprint
    if (chunk.consolidation_id is not None or not chunk.source_evidence_json
            or (card["content"] != chunk.content and not (
                independent and not uncertain_fact(chunk.content)
                and chunk.memory_type == "fact" and not chunk.supersedes_id
                and re.findall(r"\d+", chunk.content) == re.findall(r"\d+", card["content"])
            ))
            or normalize_temporal(chunk.temporal_status, chunk.temporal_note)
            != normalize_temporal(card["temporal_status"], card["temporal_note"])):
        return
    primary, extra = _evidence_groups(chunk)
    group = card.get("_source_evidence")
    ids = _source_ids(group)
    if (not ids or not _source_ids(primary) or group == primary or group in extra
            or min(ids) != card["source_start_message_id"] or max(ids) != card["source_message_id"]):
        return
    chunk.source_evidence_json = json.dumps({
        "version": 2, "primary": primary, "alternatives": [*extra, group],
        "content_hash": content_fingerprint(chunk.content),
    })


def repeated_source_bound(chunk, messages):
    """Match a complete repeat against already verified, branch-local graph evidence."""
    _, extra = _evidence_groups(chunk)
    for group in extra:
        ids = _source_ids(group)
        if ids and all(item in messages for item in group):
            return max(ids)
    return None


def verified_fact_messages(chunk, db, *, viewer_id=None, before_message_id=None):
    """Prefer the original proof, then the first intact repetition visible to this reader."""
    from services.memory.graph_evidence import verified_source_messages
    from services.memory.persona_lineage import build_branch_turn_segments

    primary, extra = _evidence_groups(chunk)
    limit = before_message_id
    # The memory view already scopes the primary bound. Only repeats can lie beyond it.
    if extra and viewer_id is not None and viewer_id != chunk.persona_id:
        boundary = next((s["through_message_id"] for s in build_branch_turn_segments(viewer_id, db)
                         if s["persona_id"] == chunk.persona_id), None)
        if boundary is None:
            return []
        limit = boundary + 1
    for index, group in enumerate([primary, *extra]):
        ids = _source_ids(group)
        if not ids or (limit is not None and max(ids) >= limit):
            continue
        if index == 0 and (min(ids) != chunk.source_start_message_id
                           or max(ids) != (chunk.source_message_id_bound or chunk.source_message_id)):
            continue
        messages = verified_source_messages(chunk.persona_id, group, db)
        if messages:
            return messages
    return []
