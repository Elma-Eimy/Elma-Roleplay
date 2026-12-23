"""Semantic seeds -> graph expansion -> authoritative, deduplicated fact cards."""
import re

from services.conversation.session_access import session_kind_agnostic
from core.config import settings
from core.models import MemoryChunk, MemoryConsolidationSource
from services.memory import memory_manager
from services.memory.graph_service import normalize_entity_name, retrieve_graph_recall
from services.memory.memory_facts import fact_payload, fact_sources_current
from services.memory.memory_visibility import memory_view
from services.memory.persona_lineage import build_branch_turn_segments

# One shared budget for both channels; skip oversize cards rather than cut facts.
MAX_FACTS = 16
MAX_FACT_CHARS = 6000


def _terms(text):
    """Contiguous Han pairs plus whole words, without matching across punctuation."""
    terms = set(re.findall(r"[a-z0-9]{2,}", text.casefold()))
    for part in re.findall(r"[一-鿿]+", text):
        terms.update(part[i:i + 2] for i in range(len(part) - 1))
    return terms - {"现在", "目前", "当时", "后来", "什么", "那个", "这个", "不是", "还是",
                    "以后", "之前", "已经", "怎么", "为何", "因为", "那里", "用户", "我们", "他们"}


def _focus_candidates(candidates, query, graph, identity_ids):
    """Preserve semantic recall, but admit graph neighbors selectively for specific questions."""
    question = query.split("\n", 1)[0].removeprefix("当前问题：").casefold()
    for name in sorted(graph.person_names, key=len, reverse=True):
        question = question.replace(name, " ")
    terms = _terms(question)
    if not terms:
        return candidates
    scores = {row.id: len(terms & _terms(row.content)) for row, _ in candidates}
    if not any(scores.values()):
        return candidates
    # If the question names an object, place or event, sharing only an actor
    # or a verb with its neighbors is not enough.
    direct = {row.id for row, _ in candidates if graph.subject_names
              and any(name in normalize_entity_name(row.content) for name in graph.subject_names)}
    # Keep the highest semantic hit as a paraphrase fallback; lower hits
    # without any subject or topic match otherwise reintroduce unrelated lore.
    best = next((row.id for row, channel in candidates if channel == "semantic"), None)
    selected = [(row, channel) for row, channel in candidates
                if row.id == best or row.id in identity_ids
                or (row.id in direct if direct else scores[row.id])]
    return sorted(selected, key=lambda pair: -scores[pair[0].id])


def _link_evidence(cards, updates, corrections, summary_by_source):
    """Number only pairs actually present in the final prompt, including visible summaries."""
    by_id = {card["id"]: card for card in cards}
    seen = set()
    for old, new in updates:
        kind = "correction" if corrections.get(old) == new else "state"
        for prior in summary_by_source.get(old, [old]):
            for later in summary_by_source.get(new, [new]):
                key = (prior, later, kind)
                if prior == later or key in seen or prior not in by_id or later not in by_id:
                    continue
                # Bound the inline labels within the per-card formatting reserve.
                if any(len(by_id[mid].get("evidence_links", ())) >= 2 for mid in (prior, later)):
                    continue
                seen.add(key)
                by_id[prior].setdefault("evidence_links", []).append((len(seen), kind, False))
                by_id[later].setdefault("evidence_links", []).append((len(seen), kind, True))


def _current_clauses(content, retired):
    """Omit only complete, verbatim obsolete clauses. Never splice a partial statement."""
    clauses = re.findall(r"[^。；;\n]+[。；;\n]*", content)
    kept = [part for part in clauses if part.strip().rstrip("。；;") not in retired]
    if len(kept) == len(clauses):
        return content
    return "".join(kept).strip()


@session_kind_agnostic('按显式人格进行联合检索，调用方负责选择成员')
def retrieve_joint_memories(persona_id, character_id, query, db, *, before_message_id=None):
    semantic = memory_manager.retrieve_memories(
        persona_id=persona_id, character_id=character_id, query=query, db=db,
        before_message_id=before_message_id,
    )
    visible, hidden = memory_view(persona_id, db, before_message_id)
    semantic_ids = list(dict.fromkeys(item["id"] for item in semantic
                                     if type(item.get("id")) is int))
    semantic_ages = {item["id"]: item["turns_passed"] for item in semantic
                     if type(item.get("id")) is int and "turns_passed" in item}
    # SQLite is the authority even when vector metadata or text is stale.
    semantic_rows = {row.id: row for row in db.query(MemoryChunk).filter(
        visible, MemoryChunk.id.not_in(hidden), MemoryChunk.id.in_(semantic_ids)).all()} if semantic_ids else {}
    seeds = tuple(mid for mid in semantic_ids if mid in semantic_rows)
    # Semantic hits may be summaries while graph evidence still names originals.
    original_ids = [row[0] for row in db.query(MemoryConsolidationSource.source_id).filter(
        MemoryConsolidationSource.summary_id.in_(seeds)).all()] if seeds else []
    graph_seeds = tuple(dict.fromkeys([*seeds, *original_ids]))
    graph = retrieve_graph_recall(persona_id, query, db,
                                  before_message_id=before_message_id, seed_memory_ids=graph_seeds, include_context=False)
    if not seeds and not graph.memory_ids and not graph.identity_ids:
        return []

    changed_ids = set(graph.changed_memory_ids)
    relevant = set(graph_seeds) | set(graph.memory_ids) | set(graph.identity_ids)
    corrections = {old: new for old, new in graph.corrections if old in relevant}
    updates = [(old, new) for old, new in (*graph.corrections, *graph.state_updates) if old in relevant]
    support_ids = [new for _, new in updates] + list(graph.identity_ids) + list(graph.memory_ids)
    # Use the active summary for compacted sources; never inject hidden originals.
    hidden_sources = (set(support_ids) | changed_ids | set(corrections)) & hidden
    summaries = db.query(MemoryConsolidationSource.source_id, MemoryChunk.id).join(
        MemoryChunk, MemoryChunk.id == MemoryConsolidationSource.summary_id).filter(
        MemoryConsolidationSource.source_id.in_(hidden_sources),
        visible, MemoryChunk.id.not_in(hidden)).order_by(MemoryChunk.id).all() if hidden_sources else []
    summary_by_source = {}
    for source_id, summary_id in summaries:
        summary_by_source.setdefault(source_id, []).append(summary_id)
    changed_ids.update(summary for source, summary in summaries if source in changed_ids)
    corrected_ids = {mid for old in corrections for mid in summary_by_source.get(old, [old])}
    graph_ids = list(dict.fromkeys(mid for source_id in support_ids
                                   for mid in summary_by_source.get(source_id, [source_id])))
    graph_rows = {row.id: row for row in db.query(MemoryChunk).filter(
        visible, MemoryChunk.id.not_in(hidden), MemoryChunk.id.in_(graph_ids),
        MemoryChunk.importance_score >= settings.APP_RETRIEVAL_MIN_IMPORTANCE).all()} if graph_ids else {}
    question = query.split("\n", 1)[0]
    proof_text = {}
    knowledge = {}
    for mid, label in graph.knowledge:
        knowledge.setdefault(mid, set()).add(label)
    for group in graph.namesakes:
        for mid, sentence in group.proofs:
            proof_text[mid] = proof_text.get(mid, "") + sentence

    def relevant_person(row):
        if row.id in graph.other_people_knowledge:
            return False
        return row.id not in graph.retired_identities and (row.id in proof_text or all(
            not group.excludes(row.content) for group in graph.namesakes))

    candidates = [(semantic_rows[mid], "semantic") for mid in seeds if relevant_person(semantic_rows[mid])]
    candidates.extend((graph_rows[mid], "graph") for mid in graph_ids
                      if mid in graph_rows and relevant_person(graph_rows[mid]))
    identity_ids = {mid for source in graph.identity_ids for mid in summary_by_source.get(source, [source])}
    candidates = _focus_candidates(candidates, query, graph, identity_ids)
    selected_ids = {row.id for row, _ in candidates}
    # If the user refers to a retraction without naming the event, prefer
    # a linked claim and its clarification over unrelated uses of the same verb.
    if (not graph.subject_names and re.search(r"改口|翻供|翻案|澄清|认错|平反", question)
            and re.search(r"那件|这件|那事|这事|刚才|上次", question)
            and not any(name in normalize_entity_name(question) for name in graph.person_names)
            and selected_ids.intersection(corrected_ids)):
        paired = corrected_ids | identity_ids
        candidates = [(row, channel) for row, channel in candidates if row.id in paired]
        selected_ids = {row.id for row, _ in candidates}
    # A correction only takes precedence when its old claim survived topic filtering.
    required = {mid for old, new in updates
                if selected_ids.intersection(summary_by_source.get(old, [old]))
                for mid in summary_by_source.get(new, [new])}
    candidates.extend((graph_rows[mid], "graph") for mid in sorted(required - selected_ids)
                      if mid in graph_rows and relevant_person(graph_rows[mid]))
    outdated = changed_ids | corrected_ids
    candidates.sort(key=lambda pair: (pair[0].id not in required, pair[0].id in outdated))
    result, seen_ids, seen_content, used_chars = [], set(), set(), 0
    branch_segments, turn_count_cache = None, {}
    current_only = re.search(r"目前|现在|如今|当前|眼下|还在", question) and not re.search(
        r"过去|当时|之前|以前|曾经|当初|最初", question)
    retired = {}
    if current_only:
        for old, new, clause in graph.retired_clauses:
            retired.setdefault(old, []).append((new, clause))
    for row, channel in candidates:
        identity = ("".join(c.casefold() for c in row.content if c.isalnum()),
                    row.temporal_status, row.temporal_note)
        if row.id in seen_ids or identity in seen_content or not fact_sources_current(
                row, db, viewer_id=persona_id, before_message_id=before_message_id):
            continue
        payload = fact_payload(row)
        if row.id in knowledge and row.id not in proof_text:
            payload["knowledge_labels"] = sorted(knowledge[row.id])
        if row.id in proof_text:
            payload["content"] = proof_text[row.id]
            payload["namesake_evidence"] = True
        elif row.id in retired:
            # Only suppress when the verified successor has actually fit in this prompt.
            replaced = {clause for new, clause in retired[row.id] if new in seen_ids}
            if replaced:
                payload["content"] = _current_clauses(row.content, replaced)
                if not payload["content"]:
                    continue
                if payload["content"] != row.content:
                    payload["omitted_old_clause"] = True
        # Includes a reserve for type, story-time labels and line punctuation.
        note = row.temporal_note
        if row.id in changed_ids:
            change_note = ("已略去过时分句，以下为其余记录" if payload.get("omitted_old_clause")
                           else "部分关系已变化，相关状态以较新记录为准")
            note = "；".join(filter(None, [note, change_note]))
        if row.id in corrected_ids:
            note = "；".join(filter(None, [note, "旧记录涉及已澄清的事实，指控或自认不能证明实际参与；事后查清也不证明当事人亲自改口"]))
        cost = len(payload["content"]) + len(note or "") + 80
        if used_chars + cost > MAX_FACT_CHARS:
            continue
        if len(result) >= MAX_FACTS:
            break
        if row.id in outdated:
            payload["temporal_status"] = "unknown"
            payload["temporal_note"] = note
        payload["retrieval_channel"] = channel
        if row.id in semantic_ages:
            payload["turns_passed"] = semantic_ages[row.id]
        elif payload["memory_type"] == "fact":
            payload["turns_passed"] = 0
        else:
            if branch_segments is None:
                branch_segments = build_branch_turn_segments(persona_id, db)
            payload["turns_passed"] = memory_manager.calculate_memory_age_turns(
                memory_persona_id=row.persona_id, source_message_id=row.source_message_id,
                current_persona_id=persona_id, db=db,
                branch_segments=branch_segments, count_cache=turn_count_cache,
            )
        result.append(payload)
        used_chars += cost
        seen_ids.add(row.id)
        seen_content.add(identity)
    _link_evidence(result, updates, corrections, summary_by_source)
    return result
