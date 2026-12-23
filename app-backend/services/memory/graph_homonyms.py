"""Separate namesakes only when a visible card and its public source agree."""
import re
from collections import defaultdict
from dataclasses import dataclass, replace

from services.memory.memory_facts import uncertain_fact


@dataclass(frozen=True)
class Namesakes:
    name: str
    labels: tuple[str, ...]
    proofs: tuple[tuple[int, str], ...]
    selected: tuple[str, ...] = ()

    @property
    def proof_ids(self):
        return tuple(mid for mid, _ in self.proofs)

    def matches(self, text):
        return {label for label in self.labels if label in text or any(
            self.name + left + label.removesuffix(self.name) + right in text
            for left, right in (("（", "）"), ("(", ")")))}

    def excludes(self, content):
        if self.name not in content:
            return False
        mentioned = self.matches(content)
        return not mentioned or not mentioned.issubset(self.selected)


def focus_namesakes(groups, query):
    """Use one decision for lexical, graph and semantic hits. Never guess from multiple people."""
    question, *history = query.splitlines() or [""]
    active = [group for group in groups.values() if group.name in question]
    if active:
        result = []
        for group in active:
            selected = group.matches(question)
            if not selected and re.search(r"(?:两位|两个|两名|所有|各位)" + re.escape(group.name)
                                          + "|" + re.escape(group.name) + r"(?:分别|各自|们)", question):
                selected = set(group.labels)
            result.append(replace(group, selected=tuple(sorted(selected))))
        return tuple(result)
    if not re.search(r"他|她|这位|那位|这个人|那个人|刚才|后来呢|然后呢", question):
        return ()
    for line in reversed(history):
        if not line.startswith(("用户：", "助手：")):
            continue
        mentioned = [group for group in groups.values() if group.name in line]
        if mentioned:
            labels = mentioned[0].matches(line)
            if len(mentioned) == len(labels) == 1 and not re.search(r"[他她]们", question):
                return (replace(mentioned[0], selected=tuple(labels)),)
            return tuple(mentioned)
    return ()


def _statements(name, text):
    """Extract only standalone, definite sentences; preserve the attested clause."""
    if text.count(name) < 2:
        return {}
    label = r"[一-鿿A-Za-z0-9]{1,12}" + re.escape(name)
    pattern = (rf"(?:(?:经核实|查明|更正|证实)[，,:：]?)?({label})(?:和|与|、)({label})"
               r"(?:(不是同一个人|是同名的?两个人|是两个同名的人|同名不同人)|(?:其实|原来|确实)?是同一个人)")
    result = {}
    for sentence in re.split(r"[。！；;\n]", text):
        match = re.fullmatch(pattern, sentence.strip())
        if not match or re.search(r"可能|如果|听说|据说|传闻|猜测|假如|也许|怀疑|尚未|并未", sentence):
            continue
        left, right, separate = match.groups()
        if left not in right and right not in left:
            result[(tuple(sorted((left, right))), bool(separate))] = sentence.strip() + "。"
    return result


def _verified(name, content, source):
    clauses = _statements(name, content)
    original = _statements(name, source)
    return {key: sentence for key, sentence in clauses.items()
            if key in original and (key[0], not key[1]) not in original and (key[0], not key[1]) not in clauses}


def find_namesakes(entities, facts, *, superseded=None):
    names = {row.name for row in entities if row.entity_type == "person"
             and 2 <= len(row.name) <= 30 and row.name not in {"用户", "user"}}
    history = defaultdict(list)
    for mid, (card, source) in facts.items():
        if (card.temporal_status == "planned" or uncertain_fact(card.content)
                or not any(word in card.content for word in ("同名", "同一个人"))):
            continue
        for name in names:
            for (pair, separate), sentence in _verified(name, card.content, source).items():
                bound = card.source_message_id_bound or card.source_message_id or 0
                history[name, pair].append((bound, mid, separate, sentence))
    labels, proofs = defaultdict(set), defaultdict(set)
    for (name, pair), versions in history.items():
        _, latest, separate, sentence = max(versions)
        if superseded is not None:
            for _, mid, prior, _ in versions:
                if prior != separate:
                    superseded[mid] = latest
        if separate:
            labels[name].update(pair)
            proofs[name].add((latest, sentence))
    return {name: Namesakes(name, tuple(sorted(values)), tuple(sorted(proofs[name])))
            for name, values in labels.items()}


def guard_namesake_writes(cards, nodes, public_messages, known):
    """Carry comparison constraints across separately queued components, never into model input."""
    labels = {name: set(group.labels) for name, group in known.items()}
    names = set(known) | {node["name"] for node in nodes if node.get("entity_type") == "person"
                          and 2 <= len(node["name"]) <= 30 and node["name"] not in {"用户", "user"}}
    for card in cards:
        if uncertain_fact(card["content"]) or card.get("temporal_status") == "planned":
            continue
        source = public_messages.get(card["source_message_id"], "")
        for name in names:
            for pair, separate in _verified(name, card["content"], source):
                labels.setdefault(name, set()).update(pair)
                card.setdefault("_identity_pairs", {})[name] = list(pair)
    for card in cards:
        relevant = {name: sorted(values) for name, values in labels.items() if name in card["content"]}
        if relevant:
            card["_namesake_labels"] = relevant


def compatible_person(card, candidate):
    for name, labels in card.get("_namesake_labels", {}).items():
        pair = card.get("_identity_pairs", {}).get(name)
        if pair:
            # Do not overwrite unrelated details on an old mixed proof.
            prior = _statements(name, candidate["content"])
            if not any(tuple(pair) == key[0] and clause.rstrip("。") == candidate["content"].strip().rstrip("。")
                       for key, clause in prior.items()):
                return False
            continue
        group = Namesakes(name, tuple(labels), ())
        matches = group.matches(card["content"])
        if len(matches) != 1 or matches != group.matches(candidate["content"]):
            return False
    return True
