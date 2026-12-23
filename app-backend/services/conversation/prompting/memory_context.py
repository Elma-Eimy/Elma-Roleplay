"""只在本轮投影中合并有共同来源的完全重复记录，不改动检索结果或事件缓冲。"""

from services.memory.memory_event_buffer import event_context


def _identity(card):
    start, end = card.get("source_start_message_id"), card.get("source_message_id")
    if not start or not end or start > end or not card.get("content") or not card.get("memory_type"):
        return None
    return (start, end, card["memory_type"], card["content"],
            card.get("temporal_status"), card.get("temporal_note"))


def select_memory_context(persona_id, memories, snapshot, pending):
    """保持三个通道的原顺序。保留召回卡上的时间、知情范围和成组证据。"""
    recalled = list(memories)
    by_source = {}
    for index, card in enumerate(recalled):
        if not isinstance(card, dict) or card.get("persona_id") != persona_id:
            continue
        key = _identity(card)
        if key:
            by_source[key] = index

    events = []
    buffers = {item["id"]: item for item in snapshot if item["valid"]}
    for event in event_context(snapshot):
        buffer_id = event["buffer_id"]
        key = _identity(buffers[buffer_id]["payload"]["card"])
        index = by_source.get(key)
        if (event["stage_status"] == "checkpointed" and index is not None
                and recalled[index].get("event_id") == buffer_id):
            recalled[index] = {**recalled[index], "checkpointed": True}
        else:
            events.append(event)

    waiting = []
    seen = set()
    for card in pending:
        key = _identity(card)
        # 有续接关系的候选可能另含早期证据，不能仅凭当前区间合并。
        if key and card.get("buffer_id") is None:
            if key in seen:
                continue
            seen.add(key)
            index = by_source.get(key)
            if index is not None and not recalled[index].get("event_id"):
                recalled[index] = {**recalled[index], "also_pending": True}
                continue
        waiting.append({field: card.get(field) for field in
                        ("content", "memory_type", "temporal_status", "temporal_note")})
    return recalled, events, waiting
