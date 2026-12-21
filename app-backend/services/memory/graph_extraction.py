"""Validate model output before buffering events or scheduling candidate writes."""

import math
import re
from collections import Counter

from services.memory.fact_corrections import correction_clause, disputed_objects, guard_description, unsupported_participation
from services.memory.memory_facts import uncertain_fact
from services.memory.graph_service import GENERIC_ALIAS_KEYS, normalize_entity_name, sanitize_entity_aliases
from services.memory.graph_vocabulary import (
    FORMER_ROLES, KNOWLEDGE_RELATIONS, RELATION_LABELS, canonical_edge, relation_key,
)

_TYPES = {
    "person": "person", "人物": "person", "character": "person", "role": "person", "user": "person",
    "place": "place", "location": "place", "地点": "place", "scene": "place",
    "object": "object", "item": "object", "物品": "object", "artifact": "object", "prop": "object",
    "event": "event", "事件": "event", "incident": "event",
    "organization": "organization", "组织": "organization", "group": "organization", "faction": "organization",
    "concept": "concept", "概念": "concept",
}
_GENERIC = GENERIC_ALIAS_KEYS | {"我", "你", "我们", "你们", "i", "you", "we", "角色本人"}


def _text(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def _name(value):
    name = _text(value)
    key = normalize_entity_name(name)
    return name if key and key not in _GENERIC and len(name) <= 100 else ""


def _entity(item, stats):
    name = _name(item.get("name"))
    if not name:
        stats["invalid_name"] += 1
        return None
    result = {"name": name}
    kind = _text(item.get("entity_type")).casefold()
    if kind in _TYPES:
        result["entity_type"] = _TYPES[kind]
    else:
        # Let the writer inherit an existing type or fall back to concept.
        stats["unknown_entity_type"] += 1
    aliases = item.get("aliases", [])
    if not isinstance(aliases, list):
        stats["invalid_aliases"] += 1
        aliases = []
    clean = sanitize_entity_aliases([_name(alias) for alias in aliases], name)
    if len(clean) != len(aliases):
        stats["aliases_removed"] += len(aliases) - len(clean)
    return {**result, "aliases": clean}


def _relation(item, stats):
    source, target = _name(item.get("source")), _name(item.get("target"))
    if not source or not target:
        stats["invalid_endpoint"] += 1
        return None
    key = relation_key(_text(item.get("relation_type")))
    if len(key) > 50 or not re.fullmatch(r"[^\W\d_]\w*", key):
        stats["invalid_relation_type"] += 1
        return None
    source, key, target = canonical_edge(source, key, target)
    if key in {"doctor_of", "navigator_of", "renamed_to", "leader_of", "mentor_of"} and (
            normalize_entity_name(source) == normalize_entity_name(target)):
        stats["invalid_self_relation"] += 1
        return None
    if key not in RELATION_LABELS:
        stats["custom_relation"] += 1
    try:
        value = item.get("importance", 0.5)
        score = float(value)
        if isinstance(value, bool) or not math.isfinite(score):
            raise ValueError
    except (ValueError, TypeError, OverflowError):
        stats["invalid_importance"] += 1
        score = 0.5
    if not 0 <= score <= 1:
        stats["clamped_importance"] += 1
    return {"source": source, "target": target, "relation_type": key,
            "importance": max(0.0, min(1.0, score))}


_CANCELLED = re.compile(r"(?:已经|已|决定|正式|被)取消|取消了|未成行|未能成行|did not take place|was cancel(?:l)?ed", re.I)
_ABSENT = re.compile(r"未(?:曾|能)?(?:参加|参与|前往|到访|抵达)|没有(?:参加|参与|前往|到访)|没去|无人前往|did not (?:attend|visit|go)", re.I)
_CONDITIONAL = re.compile(r"如果|假如|倘若|若|万一|除非|是否|尚未|没有取消|未取消|并非|取消了?吗|[?？]")
_DENIED = {
    "trusts": r"(?:不再|并不|不|从未)信任",
    "likes": r"(?:并不|不|从未)喜欢",
    "has_crush_on": r"否认(?:自己)?暗恋|从未暗恋",
    "partner_of": r"不是恋人|从未交往|没有交往",
}


def _conflict(edge, support):
    """Reject narrow contradictions, without rewriting the supporting memory."""
    key = edge["relation_type"]
    statuses = {card.get("temporal_status") for card in support}
    description = edge["description"]
    if key == "participated_in" and unsupported_participation(edge, support):
        return "unconfirmed_participation"
    if key not in {"identity_of", "reported", "claimed", "admitted"}:
        # Reporting a confession is not independent evidence of the underlying act.
        if re.search(r"被指控|被迫承认|据说|涉嫌|承认(?:自己)?(?:曾经|曾|参与|做过|伪造|偷|盗|诈骗|欺骗|犯)", description):
            return "unconfirmed_participation"
        if len(support) == 1 and key not in {"trusts", "distrusts"}:
            content = support[0].get("content", "")
            if (edge["source"] in content and edge["target"] in content
                    and re.search(r"(?:看见|听到|听见|目睹).{0,15}承认", content)):
                return "unconfirmed_participation"
    if key == "owns" and re.search(r"出示|展示|代管", description) and not re.search(r"所有权|拥有|属于", description):
        return "unconfirmed_ownership"
    if key in FORMER_ROLES:
        if "planned" in statuses:
            return "former_as_planned"
        if "current" in statuses and not any(
            edge["source"] in clause and edge["target"] in clause
            and re.search(r"曾任|曾经是|以前是|卸任|离任|前任", clause)
            for card in support for clause in re.split(r"[。；;！]", card.get("content", ""))
        ):
            return "former_as_current"
    if key in {"captain_of", "leader_of", "team_leader_of"} and "current" in statuses:
        if re.search(r"已卸任|已经卸任|已离任|曾任", description):
            return "former_as_current"
    if key in {"visited", "participated_in", "planned_for", "planned_with", "promised_revisit"}:
        occurred = key in {"visited", "participated_in"}
        if occurred and statuses == {"planned"}:
            return "planned_as_occurred"
        # Never scan an unrelated batch for a cancellation. Scope card fallback to
        # a single explicitly referenced event and a matching endpoint.
        clauses = re.split(r"[。；;！\n]", description)
        if len(support) == 1:
            content = support[0].get("content", "")
            clauses.extend(c for c in re.split(r"[。；;！\n]", content)
                           if edge["target"] in c and edge["source"] in c)
        for clause in clauses:
            if _CONDITIONAL.search(clause):
                continue
            if _CANCELLED.search(clause) or (occurred and _ABSENT.search(clause)):
                return "cancelled_or_absent"
    if key in _DENIED:
        # A change such as “此前不信任，现在信任” is not a negation of current trust.
        last = re.split(r"[，,。；;！\n]|但|如今|现在", description.rstrip("。！"))[-1]
        if re.search(_DENIED[key], last):
            return "negated_relation"
    return None


def _knowledge_clause(edge, support, public_messages):
    """Require a complete statement in both the indexed card and its public source."""
    if len(support) != 1 or not public_messages or edge["source"] == edge["target"]:
        return None
    card = support[0]
    if card.get("temporal_status") == "planned":
        return None
    person, topic = re.escape(edge["source"]), re.escape(edge["target"])
    patterns = {
        "aware_of": rf"{person}(?:已经|已|现在|终于|才)?(?:知道|得知|知晓)了?{topic}",
        "unaware_of": rf"{person}(?:尚|还|仍|并)?(?:不知道|不知晓|未得知){topic}",
        "witnessed": rf"{person}(?:曾|曾经)?(?:亲眼(?:看见|见到|看到)|亲眼目睹|目睹)了?{topic}",
        "was_told": rf"(?:(?P<speaker>[一-鿿A-Za-z]{{1,12}})(?:告诉|告知)了?{person}|{person}被告知了?){topic}",
    }
    pattern = patterns[edge["relation_type"]]
    start, end = card.get("source_start_message_id"), card.get("source_message_id")
    if type(start) is not int or type(end) is not int:
        return None

    def sentences(text):
        return {part.strip() for part in re.split(r"[。！；;\n]|【公开】", text)}

    original = {part for mid, text in public_messages.items() if start <= mid <= end
                for part in sentences(text)}
    for clause in sorted(sentences(card["content"]) & original):
        match = re.fullmatch(pattern, clause)
        if not match:
            continue
        speaker = match.groupdict().get("speaker") or ""
        if speaker == edge["source"] or re.search(
                r"不|没|未|别|打算|计划|准备|希望|将|想|要|会|可能|如果|假如|听说|据说|猜测|否认|让|请|应该|可以", speaker):
            continue
        return clause + "。"
    return None


def validate_graph_output(entities, relations, cards, *, public_messages=None):
    """Return only public fields. Never accept model-supplied internal evidence bindings."""
    retained = {card["_extraction_index"]: card for card in cards}
    remap = {idx: card["_extraction_index"] for card in cards for idx in card.get("_absorbed_indices", ())}
    stats = Counter()

    unconfirmed_events = set()

    def clean(items, field, normalize):
        result = []
        if not isinstance(items, list):
            stats["invalid_" + field] += 1
            return result
        seen = set()
        for item in items:
            if not isinstance(item, dict):
                stats["invalid_item"] += 1
                continue
            if "memory_indices" not in item:
                stats["legacy_batch"] += 1
                refs = sorted(retained)
            else:
                refs = item["memory_indices"]
            if not isinstance(refs, list) or not refs or any(
                type(i) is not int or remap.get(i, i) not in retained for i in refs
            ):
                stats["invalid_evidence"] += 1
                continue
            if any(uncertain_fact(retained[remap.get(i, i)].get("content", "")) for i in refs):
                stats["unconfirmed_claim"] += 1
                continue
            row = normalize(item, stats)
            if row is None:
                continue
            row["memory_indices"] = sorted({remap.get(i, i) for i in refs})
            row["description"] = _text(item.get("description"))
            if field == "entities":
                texts = [retained[i].get("content", "") for i in row["memory_indices"]]
                safe = guard_description(row["description"], texts)
                if safe != row["description"]:
                    stats["unsupported_description"] += 1
                    row["description"] = safe
            if field == "relations":
                support = [retained[i] for i in row["memory_indices"]] if "memory_indices" in item else []
                if row["relation_type"] in KNOWLEDGE_RELATIONS:
                    clause = _knowledge_clause(row, support, public_messages)
                    if not clause:
                        stats["unsupported_knowledge"] += 1
                        continue
                    row["description"] = clause
                reason = _conflict(row, support)
                if reason:
                    if reason == "unconfirmed_participation" and row["relation_type"] == "participated_in":
                        unconfirmed_events.add(normalize_entity_name(row["target"]))
                    stats[reason] += 1
                    continue
                if row["relation_type"] in FORMER_ROLES and any(c.get("temporal_status") == "current" for c in support):
                    stats["mixed_role_time"] += 1
            if not row["description"]:
                stats["missing_description"] += 1
            # Keep distinct evidence, aliases and descriptions even for identical endpoints.
            signature = tuple(tuple(v) if isinstance(v, list) else v for v in row.values())
            if signature in seen:
                stats["duplicate"] += 1
                continue
            seen.add(signature)
            result.append(row)
        return result

    nodes = clean(entities, "entities", _entity)
    edges = clean(relations, "relations", _relation)
    # A discarded accusation must not leave a standalone event named as a fact.
    if unconfirmed_events:
        linked = {normalize_entity_name(edge[end]) for edge in edges for end in ("source", "target")}
        excluded = unconfirmed_events - linked
        nodes = [node for node in nodes if node.get("entity_type") != "event"
                 or normalize_entity_name(node["name"]) not in excluded]
    if not stats["legacy_batch"]:
        # Keep the full description on ALL its evidence. A separate alias-only
        # record can survive an unrelated change of job, attitude or residence.
        for node in list(nodes):
            if len(node["memory_indices"]) < 2 or not node["aliases"]:
                continue
            for index in node["memory_indices"]:
                card = retained[index]
                if card.get("memory_type") != "fact":
                    continue
                content = card["content"]
                aliases = [alias for alias in node["aliases"] if any(
                    node["name"] in part and alias in part
                    and re.search(r"昵称|又名|也叫|称作|称为|叫作|改名|更名|原名|曾用名|简称|小名", part)
                    for part in re.split(r"[。；;！]", content)
                )]
                if aliases:
                    nodes.append({**node, "aliases": aliases, "description": "",
                                  "_identity_only": True, "memory_indices": [index]})
    return nodes, edges, dict(stats)


def split_mixed_offices(cards, entities, relations, stats, *, next_index, limit):
    """Split only a self-contained former-office suffix, after validating original indices."""
    if not stats.get("mixed_role_time") or stats.get("legacy_batch"):
        return
    for card in list(cards):
        if len(cards) >= limit:
            break
        if (card["memory_type"] != "fact" or card["temporal_status"] != "current"
                or card.get("_absorbed_indices") or card.get("_retention") == "transient"):
            continue
        index = card["_extraction_index"]
        direct = [r for r in relations if r["memory_indices"] == [index]]
        former = [r for r in direct if r["relation_type"] in FORMER_ROLES]
        if len(former) != 1:
            continue
        past = former[0]
        current = [r for r in direct if r["relation_type"] in {"leader_of", "team_leader_of", "captain_of"}
                   and r["source"] != past["source"]]
        if not current:
            continue
        # Never manufacture text from an edge. Copy only complete clauses of the original card.
        text = card["content"]
        match = re.search(r"[，,；;。]\s*(" + re.escape(past["source"]) +
                          r"(?:曾任|曾经是|以前是)[^。；;，,]+(?:[，,][^。；;，,]*(?:卸任|离任))?。?)$", text)
        if not match or past["target"] not in match[1]:
            continue
        before, history = text[:match.start()], match[1]
        if not all(r["source"] in before and r["target"] in before for r in current):
            continue
        if any(r["source"] in history for r in current):
            continue
        cards.append({**card, "content": history, "temporal_status": "historical",
                      "temporal_note": None, "_extraction_index": next_index})
        card["content"] = before + "。"
        for item in entities + relations:
            if index not in item["memory_indices"]:
                continue
            if item is past:
                item["memory_indices"] = [next_index]
            elif item not in current:
                # Ambiguous descriptions/aliases still require both halves of the original evidence.
                item["memory_indices"].append(next_index)
        next_index += 1
        stats["split_role_time"] = stats.get("split_role_time", 0) + 1


def _neutralize_attribution(nodes, edges, cards, messages, card, action, name):
    """Remove unproven blame from a third party's non-involvement statement."""
    source = messages.get(card["source_message_id"], "")
    pattern = r"(?:看见|听见|目睹|^)([一-鿿]{2,6}?)承认(?:自己)?" + re.escape(action) + r"了?" + re.escape(name)
    for actor in re.findall(pattern, card["content"]):
        if actor not in source:
            continue
        old = "与" + actor + action + name
        neutral = "与" + action + name
        affected = set()
        for item in cards:
            original = messages.get(item["source_message_id"], "")
            if "无关" in original and old in item["content"] and "无关" in item["content"]:
                item["content"] = item["content"].replace(old, neutral)
                affected.add(item["_extraction_index"])
        for item in [*nodes, *edges]:
            if affected.intersection(item["memory_indices"]) and "无关" in item["description"]:
                item["description"] = item["description"].replace(old, neutral)


def refresh_corrected_entities(nodes, edges, cards, hints, public_messages, stats):
    """Append a version backed solely by this correction, even if the model only named the event."""
    names = {hint["mention"] for hint in hints if not hint["ambiguous"]}
    names.update(node["name"] for node in nodes if node.get("entity_type") == "object")
    for card in cards:
        if card.get("memory_type") in {"relationship", "emotion"}:
            continue
        if card.get("temporal_status") == "planned" or card.get("_retention") == "transient":
            continue
        source = public_messages.get(card["source_message_id"], "")
        index = card["_extraction_index"]
        objects = disputed_objects(card["content"], source)
        for name, action in objects.items():
            _neutralize_attribution(nodes, edges, cards, public_messages, card, action, name)
            for node in nodes:
                old = node["name"]
                neutral = action + name + ("事件" if old.endswith("事件") else "")
                if (node.get("entity_type") != "event" or index not in node["memory_indices"]
                        or old == neutral or not old.endswith(neutral)):
                    continue
                actor = old[:-len(neutral)]
                if actor not in card["content"]:
                    continue
                node["name"] = neutral
                node["aliases"] = [a for a in node["aliases"] if actor not in a]
                for edge in edges:
                    for end in ("source", "target"):
                        if edge[end] == old:
                            edge[end] = neutral
                stats["neutral_event_name"] = stats.get("neutral_event_name", 0) + 1
        for name in sorted(names | objects.keys()):
            clause = correction_clause(name, card["content"], source)
            if not clause:
                continue
            existing = next((node for node in nodes if node["name"] == name
                             and node["memory_indices"] == [index] and not node.get("_identity_only")), None)
            if existing:
                existing["description"] = clause
            else:
                node = {"name": name, "description": clause, "memory_indices": [index], "aliases": []}
                if name in objects:
                    node["entity_type"] = "object"
                nodes.append(node)
            stats["corrected_descriptions"] = stats.get("corrected_descriptions", 0) + 1
