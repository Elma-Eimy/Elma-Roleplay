"""从群聊成员可见的 SQLite 来源读取正文，Chroma 只返回候选编号。"""
import logging
import math
from dataclasses import dataclass
from sqlalchemy import text

from services.conversation.session_access import check_chat_arguments, group_session_operation
from services.memory.group_memory_recall import _terms
from services.memory.group_memory_facts import effective_facts

logger = logging.getLogger(__name__)
COLLECTION = "group_memory_v1"
MAX_COSINE_DISTANCE = 0.50

# 即使索引尚未清理，角色输入也必须重新检查采用候选和成员归属。
CARD_ROWS = """
SELECT d.id, d.persona_id, d.indexed,
       d.manual_content IS NOT NULL AS is_manual,
       CASE WHEN d.manual_content IS NOT NULL THEN NULL ELSE d.parts_json END AS parts_json,
       s.importance_score, s.temporal_note, r.round_index,
       json_extract(c.cards_json,'$[' || d.slot || '].claim_kind') AS claim_kind,
       json_extract(c.cards_json,'$[' || d.slot || '].quote') AS source_quote,
       json_extract(c.cards_json,'$[' || d.slot || '].replaces_part') AS revision_json,
       evidence.speaker_persona_id AS source_speaker, evidence.id IS NOT NULL AS source_known,
       coalesce(json_extract(c.cards_json,'$[' || d.slot || '].source_name'),
                CASE WHEN evidence.id IS NOT NULL AND evidence.speaker_persona_id IS NULL THEN '用户' ELSE '旧资料' END) AS source_name,
       coalesce(d.manual_content, s.content, json_extract(c.cards_json,'$[' || d.slot || '].content')) AS content,
       coalesce(s.memory_type, json_extract(c.cards_json,'$[' || d.slot || '].memory_type')) AS memory_type,
       coalesce(s.temporal_status, json_extract(c.cards_json,'$[' || d.slot || '].temporal_status')) AS temporal_status
FROM group_recall_cards d
LEFT JOIN group_inherited_memory_snapshots s ON s.id=d.snapshot_id AND s.persona_id=d.persona_id
LEFT JOIN group_memory_captures c ON c.id=d.capture_id AND c.persona_id=d.persona_id
LEFT JOIN group_rounds r ON r.id=c.round_id AND r.session_id=c.session_id
LEFT JOIN group_round_candidates picked ON picked.id=c.candidate_id AND picked.round_id=r.id
LEFT JOIN group_content_items evidence ON evidence.candidate_id=c.candidate_id AND evidence.id=
       CAST(json_extract(c.cards_json,'$[' || d.slot || '].ref') AS INTEGER)
WHERE d.deleted_at IS NULL AND (s.id IS NOT NULL OR (r.confirmed_at IS NOT NULL AND r.discarded_at IS NULL
       AND r.selected_candidate_id=c.candidate_id AND picked.status='awaiting_confirmation'))
"""


@dataclass(frozen=True)
class SemanticQuery:
    persona_id: int
    ceiling: int
    passage: str

    def distances(self):
        from services.infrastructure.clients import get_chroma_client, get_embedding_function
        try:
            collection = get_chroma_client().get_collection(COLLECTION, embedding_function=get_embedding_function())
            hits = collection.query(query_texts=[self.passage], n_results=8,
                where={"$and": [{"persona_id": self.persona_id}, {"card_id": {"$lte": self.ceiling}}]},
                include=["distances"])
            result = {}
            for ids, distances in zip(hits["ids"], hits["distances"]):
                for key, distance in zip(ids, distances):
                    if key.startswith("gc_") and key[3:].isdecimal() and math.isfinite(distance) and distance <= MAX_COSINE_DISTANCE:
                        id_ = int(key[3:])
                        result[id_] = min(result.get(id_, math.inf), distance)
            return result
        except Exception as exc:
            logger.warning("群聊语义召回暂不可用 error_type=%s", type(exc).__name__)
            return {}


def _semantic_query_text(passages: tuple[str, ...], max_chars: int = 2400) -> str:
    """在总长上限内保底保留短段落原文，避免单段长描写挤掉短问题。"""
    cleaned = tuple(dict.fromkeys(p.strip() for p in passages if isinstance(p, str) and p.strip()))
    if not cleaned:
        return ""
    joined = "\n".join(cleaned)
    if len(joined) <= max_chars:
        return joined
    count = len(cleaned)
    separator_budget = count - 1
    if max_chars <= separator_budget:
        return joined[:max_chars]
    available = max_chars - separator_budget
    floor = max(1, available // count)
    short_used = sum(len(text) for text in cleaned if len(text) <= floor)
    long_indices = [index for index, text in enumerate(cleaned) if len(text) > floor]
    long_budget = max(0, available - short_used)
    per_long = long_budget // len(long_indices) if long_indices else 0
    extra = long_budget % len(long_indices) if long_indices else 0
    parts = []
    long_pos = 0
    for text in cleaned:
        if len(text) <= floor:
            parts.append(text)
        else:
            take = per_long + (1 if long_pos < extra else 0)
            if take > 0:
                parts.append(text[:take])
            long_pos += 1
    return "\n".join(part for part in parts if part)[:max_chars]


def _relationship_topics(insights, passages, terms):
    """只关注当前提到的对象或判断，避免一次旧争议长期占据召回位置。"""
    topics = set()
    for item in insights:
        if item['kind'] not in ('user', 'member'):
            continue
        mentioned = item.get('name') and any(item['name'] in p for p in passages)
        for view in (item, item.get('earlier')):
            if view and (mentioned or len(terms & _terms(view['content'])) >= 2):
                topics.add((view['round_index'], item.get('persona_id')))
    return topics


def _relationship_revision(row, persona_id, topics):
    origin = row.get('revision_origin')
    if not origin or row['partially_retired']:
        return None
    turn, old_speaker, mode = origin
    speaker = row['source_speaker']
    # 仅匹配本人和该对象之间的更正，或对象对自己先前说法的更正。
    target = old_speaker if speaker == persona_id else speaker
    if (turn, target) in topics and old_speaker in (target, persona_id):
        return dict(round_index=turn, mode=mode)
    return None


@group_session_operation
def unified_memories(persona_id, round_index, ceiling, passages, db, distances, *, include_ids=False, facts=False,
                     limit=3, correction_capture_id=None, insights=()):
    if type(limit) is not int or not 1 <= limit <= 12:
        raise ValueError('记忆候选数量需要在 1–12 之间')
    if correction_capture_id is not None and not (
            type(correction_capture_id) is int and correction_capture_id > 0 and facts and include_ids and distances == {}):
        raise ValueError("迟到记忆只能用于提纯更正匹配")
    check_chat_arguments({"persona_id": persona_id}, db, kind="group")
    passages = tuple(dict.fromkeys(p[:2400] for p in passages if p.strip()))
    if not passages or (not ceiling and correction_capture_id is None):
        return []
    if distances is None and db.execute(text("SELECT 1 FROM group_recall_cards WHERE persona_id=:pid "
            "AND id<=:ceiling AND deleted_at IS NULL AND indexed=1 LIMIT 1"), {"pid": persona_id, "ceiling": ceiling}).first():
        return SemanticQuery(persona_id, ceiling, _semantic_query_text(passages))
    terms = set().union(*(_terms(p) for p in passages))
    best = {}
    best_quote = None
    best_revision = None
    topics = _relationship_topics(insights, passages, terms) if facts and not include_ids else set()
    params = {"pid": persona_id, "ceiling": ceiling, "turn": round_index}
    scope = "d.id<=:ceiling"
    if correction_capture_id is not None:
        # 只供后台查找更正对象。早一轮的任务可能在本轮候选冻结后才完成。
        # 不引入后补的手动编辑、快照或同轮数据，角色召回始终使用原上界。
        scope = "(d.id<=:ceiling OR (c.id<:capture_id AND d.manual_content IS NULL))"
        params["capture_id"] = correction_capture_id
    view = CARD_ROWS + f" AND d.persona_id=:pid AND {scope} AND (s.id IS NOT NULL OR r.round_index<:turn)"
    query = ("WITH visible AS (" + view + "), retired AS ("
        "SELECT trim(old.content) AS content, old.memory_type, old.temporal_status, coalesce(old.temporal_note,'') AS note, "
        "max(new.round_index) AS until_turn FROM group_recall_cards link "
        "JOIN visible new ON new.id=link.id JOIN visible old ON old.id=link.replaces_id "
        "WHERE link.replaces_id IS NOT NULL AND new.round_index>coalesce(old.round_index,0) "
        "GROUP BY trim(old.content),old.memory_type,old.temporal_status,coalesce(old.temporal_note,'')) "
        "SELECT v.* FROM visible v LEFT JOIN retired t ON t.content=trim(v.content) AND t.memory_type=v.memory_type "
        "AND t.temporal_status=v.temporal_status AND t.note=coalesce(v.temporal_note,'') "
        "WHERE t.until_turn IS NULL OR v.round_index>=t.until_turn")
    rows = db.execute(text(query), params).mappings()
    rows = effective_facts([dict(row) for row in rows]) if facts else rows
    for row in rows:
        content = row["content"]
        if not content or len(content) > 1000:
            continue
        tokens = _terms(content)
        overlap = len(terms & tokens)
        distance = (distances or {}).get(row["id"]) if row["indexed"] and not row.get('partially_retired') else None
        revision = _relationship_revision(row, persona_id, topics) if topics else None
        if not overlap and distance is None and not revision:
            continue
        similarity = overlap / math.sqrt(max(1, len(terms) * len(tokens)))
        # 词面命中与高置信语义命中都可独立入选，两者一致时优先。
        score = max(similarity, 1 - distance if distance is not None else 0) + min(similarity, 0.2) * (distance is not None)
        rank = (score, row["round_index"] or 0, row["importance_score"] or 0, row["id"])
        key = (content.strip(), row["memory_type"], row["temporal_status"], row["temporal_note"] or "")
        if facts:
            key += (row.get('claim_kind') or 'legacy', row['source_speaker'], bool(row['source_known']),
                    tuple(fragment['disputed'] for fragment in row['fact_fragments']))
        higher_rank = key not in best or rank > best[key][0]
        if higher_rank or revision:
            # 整卡引文可能包含已撤回或手动改写的片段。成员引文只用于可追溯的声明修订。
            quote = row["source_quote"]
            quotable = (facts and not include_ids and row["source_known"]
                        and not row["is_manual"] and not row["partially_retired"]
                        and isinstance(quote, str) and 0 < len(quote) <= 200)
            show_quote = (quotable and row["source_speaker"] is None
                          and row["claim_kind"] in ("narration", "statement", "plan"))
            member_quote = (quotable and revision and row["source_speaker"] is not None
                            and row["claim_kind"] == "statement")
            item = dict(content=content, memory_type=row["memory_type"], temporal_status=row["temporal_status"],
                temporal_note=row["temporal_note"], source="group" if row["round_index"] else "inherited",
                **({"user_quote": quote} if show_quote else {}),
                **({"member_quote": quote} if member_quote else {}),
                **({"revision_of": revision} if revision else {}),
                round_index=row["round_index"], **({'claim_kind': row.get('claim_kind') or 'legacy',
                    'fact_fragments': row['fact_fragments'], 'source_speaker': row['source_speaker'],
                    'source_known': bool(row['source_known']),
                    **({'source_content': row['source_content'], 'parts_frozen': row['parts_frozen']} if include_ids else {})} if facts else {}),
                **({"id": row["id"]} if include_ids else {}))
            if higher_rank:
                best[key] = (rank, item)
            # 多人复述可能占满三个位置。仅在原引文本身也命中话题时保留一份直接来源。
            if show_quote and (best_quote is None or rank > best_quote[0]) and len(terms & _terms(quote)) >= 2:
                best_quote = (rank, key, item)
            if revision:
                priority = (row["round_index"], score, row["id"])
                if best_revision is None or priority > best_revision[0]:
                    best_revision = (priority, key, item)
            if len(best) > limit:
                del best[min(best, key=lambda k: best[k][0])]
    # 优先项也按相同的事实键去重。后来复述只替换对应位置，不消耗另一个召回名额。
    selected = {key: best[key][1] for key in sorted(best, key=lambda k: best[k][0], reverse=True)}
    if best_quote and not any('user_quote' in item for item in selected.values()):
        _, key, item = best_quote
        if key not in selected and len(selected) == limit:
            selected.popitem()
        selected[key] = item
    if best_revision:
        _, key, item = best_revision
        if key not in selected and len(selected) == limit:
            direct = next((k for k, card in selected.items() if 'user_quote' in card), None)
            replace = next((k for k in reversed(selected) if k != direct or 'user_quote' in item), None)
            if replace is not None:
                del selected[replace]
        if key in selected or len(selected) < limit:
            selected[key] = item
    return list(selected.values())


def sync_group_card(card_id, session_factory):
    from chromadb.errors import NotFoundError
    from core.models import GroupRecallCard
    from services.infrastructure.clients import get_chroma_client, get_embedding_function
    with session_factory() as db:
        row = db.execute(text(CARD_ROWS + " AND d.id=:id"), {"id": card_id}).mappings().first()
    client = get_chroma_client()
    key = f"gc_{card_id}"
    if not row or not row["content"] or len(row["content"]) > 1000:
        try:
            collection = client.get_collection(COLLECTION, embedding_function=get_embedding_function())
        except NotFoundError:
            return
        collection.delete(ids=[key])
        return
    collection = client.get_or_create_collection(COLLECTION, embedding_function=get_embedding_function(),
                                                metadata={"hnsw:space": "cosine"})
    collection.upsert(ids=[key], documents=[row["content"]],
                      metadatas=[{"persona_id": row["persona_id"], "card_id": card_id}])
    with session_factory() as db:
        exists = db.query(GroupRecallCard).filter(
            GroupRecallCard.id == card_id,
            GroupRecallCard.deleted_at.is_(None),
        ).update({"indexed": True})
        db.commit()
    if not exists:
        collection.delete(ids=[key])


def rebuild_group_index(session_factory):
    from chromadb.errors import NotFoundError
    from services.infrastructure.clients import get_chroma_client
    try:
        get_chroma_client().delete_collection(COLLECTION)
    except NotFoundError:
        pass
    with session_factory() as db:
        db.execute(text("UPDATE group_recall_cards SET indexed=0 WHERE deleted_at IS NULL"))
        db.execute(text("INSERT INTO outbox_jobs(task_type,payload,status,attempts,max_attempts,run_after) "
                        "SELECT 'sync_group_card',json_object('id',id),'pending',0,5,CURRENT_TIMESTAMP "
                        "FROM group_recall_cards WHERE deleted_at IS NULL"))
        db.commit()
