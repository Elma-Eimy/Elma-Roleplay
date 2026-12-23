"""Lightweight branch-aware Graph RAG storage and retrieval."""

from __future__ import annotations

from services.conversation.session_access import session_kind_agnostic
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, replace

from sqlalchemy.orm import Session

from core.config import settings
from core.models import GraphEntity, GraphRelation, SessionPersona
from services.memory.persona_lineage import get_ancestor_persona_ids
from services.memory.graph_vocabulary import (
    FORMER_ROLES, KNOWLEDGE_RELATIONS, relation_key as canonical_relation_key, relation_label,
)
from services.memory.fact_corrections import correction_clause, disputed_objects, guard_description
from services.memory.graph_evidence import GraphEvidenceWriter, GraphSources, load_graph_view
from services.memory.graph_homonyms import Namesakes, find_namesakes, focus_namesakes


GENERIC_ALIAS_KEYS = {
    "他", "她", "它", "他们", "她们", "它们", "这里", "那里", "这儿", "那儿",
    "这个", "那个", "这件事", "那件事", "对方", "某人", "someone", "somebody",
    "he", "she", "it", "they", "here", "there", "this", "that",
}
MAX_ALIASES_PER_ENTITY = 8
MAX_ALIAS_CHARS = 50


@dataclass(frozen=True)
class EntityView:
    id: int
    persona_id: int
    name: str
    aliases: str | None
    entity_type: str
    description: str | None
    memory_ids: tuple[int, ...]


@dataclass(frozen=True)
class GraphRecall:
    context: str = ""
    memory_ids: tuple[int, ...] = ()
    relation_count: int = 0
    changed_memory_ids: tuple[int, ...] = ()
    corrections: tuple[tuple[int, int], ...] = ()
    identity_ids: tuple[int, ...] = ()
    person_names: tuple[str, ...] = ()
    subject_names: tuple[str, ...] = ()
    state_updates: tuple[tuple[int, int], ...] = ()
    retired_clauses: tuple[tuple[int, int, str], ...] = ()
    namesakes: tuple[Namesakes, ...] = ()
    retired_identities: tuple[int, ...] = ()
    knowledge: tuple[tuple[int, str], ...] = ()
    other_people_knowledge: tuple[int, ...] = ()


def _memory_ids(row):
    # Only called on rows already validated by load_graph_view.
    return tuple(item["id"] for item in json.loads(row.evidence_json)["memories"])


def normalize_entity_name(value: object) -> str:
    """Normalize a display name for matching, without changing stored text."""
    text = unicodedata.normalize("NFKC", str(value or "")).casefold().strip()
    return "".join(char for char in text if char.isalnum())


def _load_aliases(raw: object) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        values = raw
    elif isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            values = parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError, json.JSONDecodeError):
            values = []
    else:
        values = []
    return [str(value).strip() for value in values if str(value).strip()]


def sanitize_entity_aliases(raw: object, canonical_name: str) -> list[str]:
    canonical_key = normalize_entity_name(canonical_name)
    aliases = []
    seen = {canonical_key}
    for alias in _load_aliases(raw):
        if len(alias) > MAX_ALIAS_CHARS:
            continue
        key = normalize_entity_name(alias)
        if not key or key in seen or key in GENERIC_ALIAS_KEYS:
            continue
        aliases.append(alias)
        seen.add(key)
        if len(aliases) >= MAX_ALIASES_PER_ENTITY:
            break
    return aliases


def _dump_aliases(aliases: list[str]) -> str | None:
    return json.dumps(aliases, ensure_ascii=False) if aliases else None


def _entity_match_keys(entity: GraphEntity | EntityView) -> set[str]:
    keys = {normalize_entity_name(entity.name)}
    keys.update(normalize_entity_name(alias) for alias in _load_aliases(entity.aliases))
    return {key for key in keys if key}


@session_kind_agnostic('按显式人格隔离图谱，调用方负责选择成员')
def upsert_graph_data(
    persona_id: int,
    entities: list[dict],
    relations: list[dict],
    db: Session,
    *,
    source_messages: list[dict] | None = None,
    memory_bindings: dict | None = None,
):
    """Append evidence-backed versions; the caller owns the transaction."""
    writer = GraphEvidenceWriter(persona_id, source_messages, memory_bindings, db)
    if not writer.valid or not memory_bindings:
        return
    ancestor_ids = get_ancestor_persona_ids(persona_id, db) or [persona_id]
    priority = {pid: index for index, pid in enumerate(ancestor_ids)}
    old_entities, _ = load_graph_view(persona_id, db, entities_only=True)
    effective = {}
    for entity in old_entities:
        _record_entity(effective, entity, priority)

    def identity(raw_name):
        name = str(raw_name or "").strip()
        key = normalize_entity_name(name)
        if not key:
            return None, None
        # 别名用于召回，不能把旧别名推断复制为不带其原始依据的新身份事实。
        known = effective.get(key)
        return (known.name if known else name), known

    persona = db.get(SessionPersona, persona_id) if entities or relations else None
    people = {"用户"}
    if persona and persona.character:
        people.add(normalize_entity_name(persona.character.name))

    for raw in entities or []:
        if not isinstance(raw, dict):
            continue
        evidence = writer.evidence_for(raw)
        name, known = identity(raw.get("name"))
        if evidence is None or name is None:
            continue
        # 别名只存本次明确提供的值；历史别名在有效视图中按各自证据合并。
        aliases = sanitize_entity_aliases(raw.get("aliases"), name)
        entity = GraphEntity(
            persona_id=persona_id, name=name,
            aliases=_dump_aliases(aliases),
            entity_type=("person" if normalize_entity_name(name) in people else
                         str(raw.get("entity_type") or (known.entity_type if known else "concept"))),
            description=str(raw.get("description") or "").strip(),
            is_stub=bool(raw.get("_identity_only")), **evidence,
        )
        db.add(entity)
        db.flush()
        _record_entity(effective, entity, priority)

    # 每条边使用相同证据下的身份桩，不把其他事实的描述复制成新的证据。
    stubs = {}
    for raw in relations or []:
        if not isinstance(raw, dict):
            continue
        evidence = writer.evidence_for(raw)
        if evidence is None:
            continue
        source_name, _ = identity(raw.get("source"))
        target_name, _ = identity(raw.get("target"))
        if source_name is None or target_name is None:
            continue
        endpoints = []
        relation_type = raw.get("relation_type")
        event_endpoint = (source_name if relation_type == "venue" else
                          target_name if relation_type in ("planned_for", "participated_in", "cancelled_plan") else None)
        for name in (source_name, target_name):
            is_person = normalize_entity_name(name) in people or (
                name == source_name and relation_type in KNOWLEDGE_RELATIONS)
            kind = "person" if is_person else "event" if name == event_endpoint else "concept"
            key = (name, evidence["evidence_json"])
            if key not in stubs:
                entity = GraphEntity(
                    persona_id=persona_id, name=name,
                    entity_type=kind,
                    description="", is_stub=True, **evidence,
                )
                db.add(entity)
                db.flush()
                stubs[key] = entity
            elif stubs[key].entity_type == "concept":
                stubs[key].entity_type = kind
            endpoints.append(stubs[key])
        try:
            importance = max(0.0, min(1.0, float(raw.get("importance", 0.5))))
        except (TypeError, ValueError):
            importance = 0.5
        db.add(GraphRelation(
            persona_id=persona_id, source_id=endpoints[0].id, target_id=endpoints[1].id,
            relation_type=str(raw.get("relation_type") or "related").strip(),
            description=str(raw.get("description") or "").strip(),
            importance=importance, **evidence,
        ))
    db.flush()


def _record_entity(effective, entity, priority):
    def rank(row):
        return (bool(row.is_stub), bool(row.is_stub and row.entity_type == "concept"),
                priority.get(row.persona_id, 999), -(row.source_message_id_bound or 0), -row.id)

    key = normalize_entity_name(entity.name)
    if key and (key not in effective or rank(entity) < rank(effective[key])):
        effective[key] = entity


def _effective_entities(entities, persona_priority):
    effective = {}
    for entity in entities:
        _record_entity(effective, entity, persona_priority)
    aliases = defaultdict(list)
    for entity in sorted(entities, key=lambda item: (
        persona_priority.get(item.persona_id, 999), -(item.source_message_id_bound or 0), -item.id,
    )):
        aliases[normalize_entity_name(entity.name)].extend(_load_aliases(entity.aliases))
    return {key: EntityView(entity.id, entity.persona_id, entity.name,
                           _dump_aliases(sanitize_entity_aliases(aliases[key], entity.name)),
                           entity.entity_type, entity.description, _memory_ids(entity))
            for key, entity in effective.items()}


def _project_entities(entities, priority):
    """Resolve identities only over the currently visible evidence, never at write time."""
    views = _effective_entities(entities, priority)
    owners = defaultdict(set)
    for row in entities:
        for alias in _load_aliases(row.aliases):
            owners[normalize_entity_name(alias)].add(normalize_entity_name(row.name))
    def resolve(key, path):
        if key in path or len(path) >= 12:
            return None
        if not owners.get(key) or key in {"用户", "user"}:
            return key
        roots = set()
        for owner in owners[key]:
            root = resolve(owner, path | {key})
            if root is None or (roots and root not in roots):
                return None
            roots.add(root)
        root = roots.pop()
        if key in views:
            kinds = {views[key].entity_type, views[root].entity_type} - {"concept", None}
            if len(kinds) > 1:
                return None
        return root

    redirects = {}
    ambiguous = set()
    for key in owners:
        owner = resolve(key, set())
        if not owner:
            ambiguous.add(key)
        elif owner != key and key in views:
            redirects[key] = owner
    by_id = {}
    for row in entities:
        key = normalize_entity_name(row.name)
        by_id[row.id] = redirects.get(key, key)
    for key, owner in redirects.items():
        base, alias = views[owner], views.pop(key)
        names = _load_aliases(base.aliases) + [alias.name] + _load_aliases(alias.aliases)
        views[owner] = replace(base, aliases=_dump_aliases(sanitize_entity_aliases(names, base.name)))
    return views, by_id, ambiguous


def _identity_support(entities, entity_keys, matched_keys, ambiguous, fact_sources, focus):
    """Follow visible alias evidence towards the current name, skipping shared nicknames."""
    links = defaultdict(list)
    pending = set()
    support = set()
    for row in entities:
        key = entity_keys[row.id]
        if key not in matched_keys:
            continue
        aliases = _load_aliases(row.aliases)
        if not aliases:
            continue
        for mid in _memory_ids(row):
            if mid not in fact_sources:
                continue
            text = fact_sources[mid][0].content
            if row.name not in text or not re.search(r"改名|更名|昵称|别名|旧名|曾用名|都被.{0,8}叫", text):
                continue
            owner = normalize_entity_name(row.name)
            for alias in aliases:
                mention = normalize_entity_name(alias)
                if not mention or mention in ambiguous or alias not in text:
                    continue
                links[mention].append((owner, mid))
                if mention in focus:
                    pending.add(mention)
                if key in focus and re.search(r"改名|更名|旧名|曾用名", text):
                    support.add(mid)

    while pending:
        for owner, mid in links.pop(pending.pop(), ()):
            support.add(mid)
            if owner in links:
                pending.add(owner)
    return support


def _separate_namesakes(entities, relations, facts, groups, anchors=None):
    """Project the same assignment onto full entities and per-edge endpoint stubs."""
    if not groups:
        return entities, relations
    reserved = set(groups) | {label for group in groups.values() for label in group.labels}
    projected = []
    for row in entities:
        group = groups.get(row.name)
        name = row.name
        original_aliases = _load_aliases(row.aliases)
        aliases = [alias for alias in original_aliases if alias not in reserved]
        if group:
            labels = set()
            for mid in _memory_ids(row):
                if mid not in facts or mid in group.proof_ids:
                    continue
                card, source = facts[mid]
                if group.name in card.content:
                    mentions = group.matches(card.content)
                    if len(mentions) != 1 or not mentions.issubset(group.matches(source)):
                        labels.clear()
                        break
                    labels.update(mentions)
            if len(labels) != 1:
                continue
            name = labels.pop()
            if anchors is not None:
                anchors[name] = min(row.id, anchors.get(name, row.id))
        elif len(aliases) == len(original_aliases):
            projected.append(row)
            continue
        # Detached projection: never change the stored spelling or its source evidence.
        projected.append(GraphEntity(
            id=row.id, persona_id=row.persona_id, name=name, aliases=_dump_aliases(aliases),
            description=row.description, entity_type="person" if group else row.entity_type,
            source_message_id_bound=row.source_message_id_bound, is_stub=row.is_stub,
            evidence_json=row.evidence_json,
        ))
    ids = {row.id for row in projected}
    return projected, [r for r in relations if r.source_id in ids and r.target_id in ids]


@session_kind_agnostic("只读当前人格在本批消息之前可见的实体名，不提供历史剧情")
def extraction_name_hints(persona_id, db, text, before_message_id, *, known_groups=None):
    """Only prompt with mentions, never attach historical aliases as fresh evidence."""
    sources = GraphSources()
    entities, _ = load_graph_view(persona_id, db, before_message_id, sources=sources)
    groups = find_namesakes(entities, sources.facts)
    if known_groups is not None:
        known_groups.update(groups)
    namesakes = {normalize_entity_name(name) for name in groups}
    _, keys, _ = _project_entities(entities, {})
    query = normalize_entity_name(text)
    owners = defaultdict(set)
    for row in entities:
        for name in [row.name, *_load_aliases(row.aliases)]:
            key = normalize_entity_name(name)
            if 1 < len(key) <= 50 and key in query:
                owners[key].add(keys[row.id])
    result = []
    for key in sorted(owners, key=lambda value: (-len(value), value))[:12]:
        # Supply only the spelling present in the new text, not an inferred legal name.
        result.append({"mention": key, "ambiguous": key in namesakes or len(owners[key]) > 1})
    return result


# Only explicit opposite states of the same ordered pair compete. Historical and
# planned cards never overwrite the latest confirmed state.
_STATE_FAMILY = {
    **{key: "knowledge" for key in KNOWLEDGE_RELATIONS},
    "safekeeps": "custody", "no_longer_safekeeps": "custody",
    "trusts": "trust", "distrusts": "trust",
    "likes": "preference", "dislikes": "preference",
    "lives_in": "residence", "no_longer_lives_in": "residence",
    "partner_of": "partnership", "former_partner_of": "partnership",
}


def _custody_state(kind, description, times, paired_transfer):
    # An event card can explicitly describe the resulting present-day custody.
    if not times or any(status != "historical" for status, _ in times):
        return False
    if kind not in {"holds", "safekeeps", "no_longer_safekeeps"}:
        return False
    if re.search(r"当时|曾经|那时|彼时|当年|原先|一度", description):
        return False
    if paired_transfer and all(not note for _, note in times):
        return True
    return bool(re.search(r"目前|现在|如今|现由|当前|今天.*(?:不再保管|交给.{1,24}保管)", description))


def _reconcile_descriptions(views, rows, keys, facts):
    """Project evidence-backed corrections over legacy entities without rewriting stored versions."""
    evidence = defaultdict(set)
    bounds = {}
    for row in rows:
        key = keys[row.id]
        evidence[key].update(_memory_ids(row))
        bounds[row.id] = row.source_message_id_bound or 0
    corrections = {}
    for key, view in views.items():
        support = [facts[mid][0].content for mid in view.memory_ids if mid in facts]
        safe = guard_description(view.description or "", support)
        if safe != view.description:
            views[key] = replace(view, description=safe)

    def source_bound(card):
        return card.source_message_id_bound or card.source_message_id or 0

    for mid, (card, source) in sorted(facts.items(), key=lambda item: source_bound(item[1][0])):
        if card.temporal_status == "planned" or card.memory_type in {"relationship", "emotion"}:
            continue
        bound = source_bound(card)
        for name, action in disputed_objects(card.content, source).items():
            clause = correction_clause(name, card.content, source)
            if not clause:
                continue
            for label in (name, action + name, action + name + "事件"):
                key = normalize_entity_name(label)
                if key not in views:
                    continue
                view = views[key]
                if bounds[view.id] < bound:
                    views[key] = replace(view, description=clause, memory_ids=(mid,))
                for prior_id in evidence[key]:
                    if prior_id not in facts:
                        continue
                    prior, _ = facts[prior_id]
                    if (source_bound(prior) < bound
                            and re.search(re.escape(action) + r"了?" + re.escape(name), prior.content)
                            and not re.search(r"另有其人|无关|未参与|未实际参与", prior.content)):
                        corrections[prior_id] = mid
    return corrections


def _restored_trust(description, times, evidence, source, target, character):
    """A past incident can establish a current attitude, but only for the stated pair."""
    if times != [("historical", "")] or "重新信任" not in description or not evidence:
        return False
    if re.search(r"曾经|当时|一度|那时|当年|并未|没有|可能|如果|打算|希望", description):
        return False
    role, text = evidence
    speaker = character if role == "assistant" else "用户"
    # Only accept a final declarative sentence, never a question or an earlier recollection.
    sentence = re.split(r"[。！？!?；;\n]", text.strip().rstrip("。"))[-1].strip()
    match = re.fullmatch(r"(?:现在|目前|如今|当前)[，, ]?(我|" + re.escape(source)
                         + r")(?:已经|已|又)?重新信任" + re.escape(target) + r"了?", sentence)
    return bool(match and (match[1] != "我" or speaker == source))


def _project_relations(relations, keys, sources, priority, character):
    temporal = sources.temporal
    effective = {}
    previous = {}
    latest = {}
    transfers = {}
    resulting_state = set()
    # A completed handover may be one historical event card containing both
    # the former custodian's release and the new custodian's acceptance.
    custody = defaultdict(set)
    for row in relations:
        kind = canonical_relation_key(row.relation_type or "")
        if kind in {"safekeeps", "no_longer_safekeeps"}:
            custody[(keys.get(row.target_id), _memory_ids(row))].add(kind)
    for row in sorted(relations, key=lambda r: (
        priority.get(r.persona_id, 999), -(r.source_message_id_bound or 0), -r.id
    )):
        source, target = keys.get(row.source_id), keys.get(row.target_id)
        if not source or not target:
            continue
        times = sorted({temporal[mid] for mid in _memory_ids(row) if mid in temporal})
        kind = canonical_relation_key(row.relation_type or "related")
        if source == target and kind in {"renamed_to", "doctor_of", "navigator_of", "mentor_of", "leader_of"}:
            continue
        if (kind, target) in {("doctor_of", "医生"), ("navigator_of", "领航员")}:
            kind = "occupation"
        family = _STATE_FAMILY.get(kind)
        paired = (kind in {"safekeeps", "no_longer_safekeeps"}
                  and len(custody[(target, _memory_ids(row))]) == 2)
        if (_custody_state(kind, row.description or "", times, paired)
                or (kind == "trusts" and _restored_trust(
                    row.description or "", times, sources.relations.get(row.id), source, target, character))):
            times = [("current", "")]
            resulting_state.add(row.id)
        current = bool(times) and all(status == "current" for status, _ in times)
        if current and kind in {"holds", "safekeeps"}:
            # Only a positive, explicit handover ends a previous custodian's role.
            # Ownership, co-custody and merely planned moves are independent.
            description = row.description or ""
            shared = re.search(r"共同|一起|轮流|分别", description)
            if not shared and target in transfers:
                holder, transfer = transfers[target]
                if source != holder and transfer.source_message_id_bound != row.source_message_id_bound:
                    previous[row.id] = transfer
            if not shared and re.search(r"交给|移交|接手|归还|还给|转交|交还|本人持有", description):
                transfers.setdefault(target, (source, row))
        if family and current:
            if family == "partnership":
                source, target = sorted((source, target))
            pair = (source, target)
            state = (family, pair)
            # Learning by disclosure and seeing the event can both be true.
            polarity = "aware" if family == "knowledge" and kind != "unaware_of" else kind
            latest_kind, newest = latest.setdefault(state, (polarity, row))
            if latest_kind != polarity and newest.source_message_id_bound != row.source_message_id_bound:
                previous[row.id] = newest
            # Notes vary across batches, but these are versions of one current state.
            times = [("current", "")]
        key = json.dumps([kind, times], ensure_ascii=False)
        effective.setdefault((source, key, target), row)
    return effective, previous, resulting_state


@session_kind_agnostic('按显式人格隔离图谱，调用方负责选择成员')
def retrieve_graph_recall(
    persona_id: int, query_text: str, db: Session, *, before_message_id: int | None = None,
    seed_memory_ids: tuple[int, ...] = (), include_context: bool = True,
) -> GraphRecall:
    """Match canonical names/aliases and return deterministic true 1/2-hop context."""
    if not query_text:
        return GraphRecall()

    query_key = normalize_entity_name(query_text)

    def matches_name(row):
        return any(key in query_key for key in _entity_match_keys(row))

    sources = GraphSources()
    entities, relations = load_graph_view(persona_id, db, before_message_id, sources=sources,
                                          matches_name=None if seed_memory_ids else matches_name)
    if not entities:
        return GraphRecall()

    fact_sources = sources.facts
    ancestor_ids = get_ancestor_persona_ids(persona_id, db) or [persona_id]
    persona_priority = {pid: index for index, pid in enumerate(ancestor_ids)}
    persona = db.get(SessionPersona, persona_id)
    character_name = persona.character.name if persona and persona.character else ""
    retired = {}
    groups = find_namesakes(entities, fact_sources, superseded=retired)
    relevant_groups = focus_namesakes(groups, query_text)
    proofs = {mid for group in relevant_groups for mid in group.proof_ids}
    proofs.update(new for old, new in retired.items() if old in seed_memory_ids)
    entities, relations = _separate_namesakes(entities, relations, fact_sources, groups)
    effective_entities, entity_keys, ambiguous = _project_entities(entities, persona_priority)
    corrections = _reconcile_descriptions(effective_entities, entities, entity_keys, fact_sources)
    matched_keys = set()
    seeds = {mid for mid in seed_memory_ids if mid not in retired and (mid not in fact_sources or not any(
        group.excludes(fact_sources[mid][0].content) for group in relevant_groups))}
    selected_people = {normalize_entity_name(label) for group in relevant_groups for label in group.selected}
    excluded = {normalize_entity_name(label) for group in relevant_groups
                for label in group.labels if label not in group.selected}
    # 语义命中卡关联的实体也可以成为种子；不要求用户问题写出实体名。
    seeded_keys = {entity_keys[entity.id] for entity in entities
                   if seeds.intersection(_memory_ids(entity))}
    for canonical_key, entity in effective_entities.items():
        if canonical_key in excluded:
            continue
        match_keys = (_entity_match_keys(entity) - ambiguous) | {canonical_key}
        if (canonical_key in selected_people or canonical_key in seeded_keys
                or any(key and key in query_key for key in match_keys)):
            matched_keys.add(canonical_key)
    if not matched_keys:
        return GraphRecall(identity_ids=tuple(sorted(proofs)), namesakes=relevant_groups,
                           retired_identities=tuple(retired))

    # A later description can have different support from a name change.
    # Recover the visible identity evidence itself, never infer a shared nickname.
    person_names = set()
    subject_names = set()
    focus = normalize_entity_name(query_text.split("\n", 1)[0])
    for key in matched_keys:
        entity = effective_entities[key]
        if entity.entity_type == "person":
            person_names.update(_entity_match_keys(entity) - ambiguous)
        elif entity.entity_type in {"object", "event", "place", "organization"}:
            names = _entity_match_keys(entity) - ambiguous
            if any(len(name) > 1 and name in focus for name in names):
                subject_names.update(names)
    identity_ids = proofs | _identity_support(entities, entity_keys, matched_keys, ambiguous, fact_sources, focus)
    effective_relations, previous, _ = _project_relations(
        relations, entity_keys, sources, persona_priority, normalize_entity_name(character_name))

    knowledge_owners = defaultdict(set)
    for (owner, _, _), row in effective_relations.items():
        if canonical_relation_key(row.relation_type) in KNOWLEDGE_RELATIONS:
            for mid in _memory_ids(row):
                knowledge_owners[mid].add(owner)
    named = set()
    knowledge_question = re.search(r"知情|知道|得知|目睹|亲眼|获悉|被告知|听说", focus)
    if knowledge_question:
        named = {key for key, view in effective_entities.items() if view.entity_type == "person"
                 and any(name in focus for name in _entity_match_keys(view) - ambiguous)}
    include_past = knowledge_question and re.search(r"过去|当时|之前|以前|曾经|当初|最初|何时|什么时候", focus)
    other_people = {mid for mid, owners in knowledge_owners.items() if named and named.isdisjoint(owners)}
    adjacency: dict[str, list[tuple[tuple[str, str, str], GraphRelation, str]]] = defaultdict(list)
    for triple, relation in effective_relations.items():
        knowledge_edge = canonical_relation_key(relation.relation_type) in KNOWLEDGE_RELATIONS
        if relation.id in previous and not (include_past and knowledge_edge):
            continue
        if (relation.importance or 0.0) < settings.APP_GRAPH_MIN_IMPORTANCE:
            continue
        source_key, _, target_key = triple
        if source_key in excluded or target_key in excluded or (
                named and source_key not in named and knowledge_edge):
            continue
        adjacency[source_key].append((triple, relation, target_key))
        adjacency[target_key].append((triple, relation, source_key))

    hub_keys = {normalize_entity_name("用户"), normalize_entity_name("user")}
    if character_name:
        hub_keys.add(normalize_entity_name(character_name))

    selected: dict[tuple[str, str, str], tuple[GraphRelation, int]] = {}
    first_hop_neighbors = set()
    for seed in sorted(matched_keys):
        for triple, relation, neighbor in adjacency.get(seed, []):
            selected.setdefault(triple, (relation, 1))
            if seed not in hub_keys and neighbor not in hub_keys:
                first_hop_neighbors.add(neighbor)

    for node in sorted(first_hop_neighbors):
        for triple, relation, _neighbor in adjacency.get(node, []):
            if triple not in selected:
                selected[triple] = (relation, 2)

    ranked = sorted(
        selected.items(),
        key=lambda item: (
            item[1][1],
            persona_priority.get(item[1][0].persona_id, 999),
            -(item[1][0].importance or 0.5),
            item[0][0],
            item[0][1],
            item[0][2],
            item[1][0].id,
        ),
    )[:max(0, settings.APP_GRAPH_MAX_RELATIONS)]
    described_keys = set(matched_keys)
    relation_lines = []
    memory_ids = []
    for (source_key, _relation_key, target_key), (relation, _hop) in ranked:
        described_keys.update((source_key, target_key))
        memory_ids.extend(_memory_ids(relation))
        if include_context:
            text = relation.description or (
                f"{effective_entities[source_key].name}与{effective_entities[target_key].name}的关系是: {relation.relation_type}")
            relation_lines.append(f"- {text}")

    described = sorted(
        (effective_entities[key] for key in described_keys if effective_entities[key].description),
        key=lambda view: (persona_priority.get(view.persona_id, 999), view.name.casefold(), view.id),
    )
    memory_ids.extend(mid for view in described for mid in view.memory_ids)
    sections = []
    if include_context and described:
        sections.append("实体定义:\n" + "\n".join(f"- {view.name}: {view.description}" for view in described))
    if relation_lines:
        sections.append("关系网:\n" + "\n".join(relation_lines))

    changed = {mid for row in relations if row.id in previous for mid in _memory_ids(row)}
    # An old mixed card can still rank first in Chroma. Carry its replacement
    # evidence even when the new wording has no lexical overlap with the query.
    updates = set()
    retired_clauses = set()
    for row in relations:
        successor = previous.get(row.id)
        if (successor is None or successor.id in previous
                or (successor.importance or 0.) < settings.APP_GRAPH_MIN_IMPORTANCE):
            continue
        for old in _memory_ids(row):
            for new in _memory_ids(successor):
                if old == new:
                    continue
                updates.add((old, new))
                if row.description and len(_memory_ids(successor)) == 1:
                    retired_clauses.add((old, new, row.description.rstrip("。；;")))
    return GraphRecall(
        context="\n\n".join(sections), memory_ids=tuple(dict.fromkeys(memory_ids)), relation_count=len(ranked),
        knowledge=tuple((mid, relation_label(row.relation_type))
                        for row in effective_relations.values()
                        if canonical_relation_key(row.relation_type) in KNOWLEDGE_RELATIONS and row.id not in previous
                        for mid in _memory_ids(row)),
        other_people_knowledge=tuple(sorted(other_people)),
        changed_memory_ids=tuple(sorted(changed)), corrections=tuple(sorted(corrections.items())),
        identity_ids=tuple(sorted(identity_ids)), person_names=tuple(sorted(person_names)),
        state_updates=tuple(sorted(updates)), subject_names=tuple(sorted(subject_names)),
        retired_clauses=tuple(sorted(retired_clauses)),
        namesakes=relevant_groups,
        retired_identities=tuple(retired),
    )


def _entity_anchors(entities, entity_keys, name_anchors, ambiguous):
    """Only live, unambiguous names can join their persistent spelling IDs."""
    anchors = {}
    for name, anchor in name_anchors.items():
        key = normalize_entity_name(name)
        anchors[key] = min(anchor, anchors.get(key, anchor))
    groups = defaultdict(set)
    for row in entities:
        group = groups[entity_keys[row.id]]
        group.add(anchors[normalize_entity_name(row.name)])
        for alias in _load_aliases(row.aliases):
            key = normalize_entity_name(alias)
            if key in anchors and key not in ambiguous and key not in {"用户", "user"}:
                group.add(anchors[key])
    return {key: sorted(ids) for key, ids in groups.items()}


@session_kind_agnostic('按显式人格隔离图谱，调用方负责选择成员')
def build_persona_knowledge_graph(
    persona_id: int,
    db: Session,
    *,
    before_message_id: int | None = None,
) -> dict:
    """Build a branch-aware read model of entities, relations, and supporting memories."""
    ancestor_ids = get_ancestor_persona_ids(persona_id, db) or [persona_id]
    persona_priority = {pid: index for index, pid in enumerate(ancestor_ids)}
    persona = db.get(SessionPersona, persona_id)
    character_name = persona.character.name if persona and persona.character else ""
    sources = GraphSources()
    entities, relations = load_graph_view(persona_id, db, before_message_id, sources=sources)
    fact_sources, name_anchors = sources.facts, sources.anchors
    if not entities:
        return {
            "default_focus_key": None,
            "stats": {
                "entity_count": 0,
                "relation_count": 0,
                "local_entity_count": 0,
                "inherited_entity_count": 0,
            },
            "entities": [],
            "relations": [],
            "evidence_memories": [],
        }

    groups = find_namesakes(entities, fact_sources)
    entities, relations = _separate_namesakes(entities, relations, fact_sources, groups, name_anchors)
    effective_entities, entity_keys, ambiguous = _project_entities(entities, persona_priority)
    anchors = _entity_anchors(entities, entity_keys, name_anchors, ambiguous)
    _reconcile_descriptions(effective_entities, entities, entity_keys, fact_sources)
    entity_memory_ids = {key: list(view.memory_ids) for key, view in effective_entities.items()}
    for group in groups.values():
        for label in group.labels:
            key = normalize_entity_name(label)
            # A namesake can exist before the first individual fact. Reserve a
            # JS-safe, negative ID independent of the common spelling's row ID.
            anchor = -1 - int.from_bytes(hashlib.sha256(key.encode()).digest()[:6], "big")
            anchors[key] = [anchor]
            if key not in effective_entities:
                proof = fact_sources[group.proof_ids[0]][0]
                effective_entities[key] = EntityView(anchor, proof.persona_id, label, None,
                                                       "person", "", group.proof_ids)
            entity_memory_ids.setdefault(key, []).extend(group.proof_ids)
    for row in sorted(
        entities,
        key=lambda item: (
            persona_priority.get(item.persona_id, 999),
            -(item.source_message_id_bound or 0),
            -item.id,
        ),
    ):
        key = entity_keys[row.id]
        if key in effective_entities:
            entity_memory_ids[key].extend(_memory_ids(row))

    temporal = sources.temporal
    effective_relations, previous, resulting_state = _project_relations(
        relations, entity_keys, sources, persona_priority, normalize_entity_name(character_name))

    degrees: dict[str, int] = defaultdict(int)
    relation_items = []
    used_support_ids = set()
    for (source_key, _relation_key, target_key), relation in effective_relations.items():
        source_entity = effective_entities[source_key]
        target_entity = effective_entities[target_key]
        degrees[source_key] += 1
        if target_key != source_key:
            degrees[target_key] += 1
        support_ids = list(dict.fromkeys(_memory_ids(relation)))
        used_support_ids.update(support_ids)
        statuses = [temporal[mid][0] for mid in support_ids if mid in temporal]
        notes = [temporal[mid][1].strip() for mid in support_ids if mid in temporal and temporal[mid][1].strip()]
        temporal_status = next((status for status in statuses if status and status != "unknown"), "unknown")
        temporal_note = notes[0] if notes else None
        if relation.id in resulting_state:
            temporal_status, temporal_note = "current", None
        # An explicit former office remains historical even on a mixed support card.
        if relation.id in previous or canonical_relation_key(relation.relation_type or "") in FORMER_ROLES:
            temporal_status = "historical"
            temporal_note = next((temporal[mid][1] for mid in support_ids
                                  if mid in temporal and temporal[mid][0] == "historical" and temporal[mid][1]), None)
        importance = max(0.0, min(1.0, float(relation.importance if relation.importance is not None else 0.5)))
        kind = canonical_relation_key(relation.relation_type or "related")
        label = relation_label(relation.relation_type or "related")
        if (kind, target_key) in {("doctor_of", "医生"), ("navigator_of", "领航员")}:
            label = relation_label("occupation")
        if kind in {"admitted", "not_participated_in"} and target_entity.entity_type == "object":
            # Include the action only when both the description and the cited message name it.
            _, source_text = sources.relations[relation.id]
            action = disputed_objects(relation.description or "", source_text).get(target_entity.name)
            if action:
                label += action
        relation_items.append({
            "id": relation.id,
            "source_key": source_key,
            "source_name": source_entity.name,
            "target_key": target_key,
            "target_name": target_entity.name,
            "relation_type": relation.relation_type or "related",
            "relation_label": label,
            "description": relation.description or "",
            "importance": importance,
            "temporal_status": temporal_status,
            "temporal_note": temporal_note,
            "is_local": relation.persona_id == persona_id,
            "memory_ids": support_ids,
        })

    relation_items.sort(
        key=lambda item: (
            -item["importance"],
            not item["is_local"],
            item["source_name"].casefold(),
            item["target_name"].casefold(),
            item["id"],
        )
    )

    entity_items = []
    for key, view in effective_entities.items():
        support_ids = list(dict.fromkeys(entity_memory_ids.get(key, [])))
        used_support_ids.update(support_ids)
        entity_items.append({
            "key": key,
            "id": view.id,
            "entity_id": anchors[key][0],
            "merged_entity_ids": anchors[key][1:],
            "name": view.name,
            "aliases": _load_aliases(view.aliases),
            "entity_type": view.entity_type or "concept",
            "description": view.description or "",
            "is_local": view.persona_id == persona_id,
            "degree": degrees.get(key, 0),
            "memory_ids": support_ids,
        })

    entity_items.sort(
        key=lambda item: (
            -item["degree"],
            not item["is_local"],
            item["name"].casefold(),
            item["id"],
        )
    )

    preferred_keys = []
    if character_name:
        preferred_keys.append(normalize_entity_name(character_name))
    preferred_keys.extend([normalize_entity_name("用户"), normalize_entity_name("user")])

    entity_by_key = {item["key"]: item for item in entity_items}
    default_focus_key = next(
        (key for key in preferred_keys if key in entity_by_key and entity_by_key[key]["degree"] > 0),
        entity_items[0]["key"] if entity_items else None,
    )

    evidence_memories = []
    for mid in sorted(used_support_ids, reverse=True):
        chunk = sources.memories.get(mid)
        if chunk is None:
            continue
        evidence_memories.append({
            "id": chunk.id,
            "content": chunk.content,
            "memory_type": chunk.memory_type.value if chunk.memory_type else "fact",
            "importance_score": float(chunk.importance_score if chunk.importance_score is not None else 0.5),
            "is_local": chunk.persona_id == persona_id,
            "created_at": chunk.created_at.isoformat() if chunk.created_at else None,
        })

    local_entity_count = sum(1 for item in entity_items if item["is_local"])
    return {
        "default_focus_key": default_focus_key,
        "stats": {
            "entity_count": len(entity_items),
            "relation_count": len(relation_items),
            "local_entity_count": local_entity_count,
            "inherited_entity_count": len(entity_items) - local_entity_count,
        },
        "entities": entity_items,
        "relations": relation_items,
        "evidence_memories": evidence_memories,
    }


@session_kind_agnostic('按显式人格隔离图谱，调用方负责选择成员')
def retrieve_graph_context(
    persona_id: int, query_text: str, db: Session, *, before_message_id: int | None = None,
) -> str:
    """Compatibility formatter; chat uses the shared fact records instead."""
    recalled = retrieve_graph_recall(persona_id, query_text, db, before_message_id=before_message_id)
    return recalled.context if recalled.relation_count else ""
