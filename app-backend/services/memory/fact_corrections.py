"""Conservative, evidence-local handling of admissions and subsequent corrections."""
import re

from services.memory.memory_facts import uncertain_fact

_ADMISSION = re.compile(r"承认|认错|认罪|自称|被指控|涉嫌|遭指控|被指认|供认")
_CLEARANCE = re.compile(r"另有其人|被(?:迫|胁迫|逼迫)(?:而)?(?:认错|认罪|承认)|指控不实|洗清嫌疑")
_ACTION = re.compile(r"伪造|盗走|偷走|盗窃|偷窃|篡改|损毁|破坏|泄露|窃取|调包|冒领|销毁|诈骗|袭击")
_DOUBT = re.compile(
    r"如果|假如|也许|可能|据说|听说|猜测|尚未|并未|未能|是否|怀疑|传闻|假设|并不|不实|否认|尚无|并非另有|不是另有|[?？]|吗"
    r"|(?:没有|没|无|缺乏)(?:任何|确凿|充分)?(?:证据|依据)"
    r"|(?:没有|没|未|不能|无法|难以|待|尚需)(?:查明|查清|核实|证实|证明|确认|确定)"
)
_CORRECTION = re.compile(r"查明|查清|核实|证实|更正|澄清|纠正|另有其人|实为|并非.+而是|不是.+而是")


_ACTION_OBJECT = re.compile(
    r"(?P<action>" + _ACTION.pattern + r")(?:了)?(?P<object>[一-鿿]{2,12}?)(?=的另有其人|另有其人|事件|一事|[。；;，,！]|$)"
)


def disputed_objects(content, source):
    """Recover an omitted object only when the same action and noun occur in both texts."""
    if uncertain_fact(content) or not disputed_action(content):
        return {}
    original = {(m["action"], m["object"]) for m in _ACTION_OBJECT.finditer(source)}
    result = {}
    for match in _ACTION_OBJECT.finditer(content):
        action, name = match["action"], match["object"]
        if (action, name) not in original or re.search(r"自己|对方|这个|那个|的人|的事|之后|行为", name):
            continue
        result[name] = action
    return result


def disputed_action(text):
    return bool(_ADMISSION.search(text) or _CLEARANCE.search(text))


def unsupported_participation(edge, support):
    description = edge["description"]
    if _CLEARANCE.search(description):
        return True
    target = edge["target"].removesuffix("事件").removesuffix("案")
    for card in support:
        for sentence in re.split(r"[。；;！]", card.get("content", "")):
            if edge["source"] in sentence and target and target in sentence and disputed_action(sentence):
                return True
    return False


def guard_description(description, support):
    """Never convert an admission or accusation into an unqualified assertion."""
    if not description:
        return description
    parts = [x for x in re.split(r"[。；;]", description) if x]
    kept = []
    for clause in parts:
        actions = _ACTION.findall(clause)
        if actions and not disputed_action(clause) and not re.search(r"不是|并非|没有|未曾|无关|未(?:实际)?参与", clause):
            if any(disputed_action(text) and any(action in text for action in actions) for text in support):
                continue
        kept.append(clause)
    return description if len(kept) == len(parts) else "；".join(kept)


def correction_clause(name, content, source):
    """Only a named correction attested in both the card and public source may refresh a dossier."""
    if len(name) < 2 or uncertain_fact(content):
        return ""

    def clauses(text):
        for sentence in re.split(r"[。；;！\n]", text):
            if name not in sentence or _DOUBT.search(sentence) or not _CORRECTION.search(sentence):
                continue
            for clause in re.split(r"[，,]", sentence):
                if name not in clause:
                    continue
                for action in _ACTION.findall(clause):
                    result = re.search(re.escape(action) + r"(?:了|的)?(?:这张|这枚|该)?" + re.escape(name)
                                       + r"(?:的|的真凶|的人|者|一事)?另有其人$", clause)
                    if result:
                        yield action, result[0]
                # Exact wording is required for open-ended attribute corrections.
                if re.match(r"(?:经?核实|更正|澄清|查明|查清|证实)?[：:]?" + re.escape(name)
                            + r"(?:的[\u4e00-\u9fff]{1,8})?(?:实为|实际是|应为|正确的|并非.+而是|不是.+而是)", clause):
                    yield clause, clause

    keys = {key for key, _ in clauses(source)}
    return next((clause for key, clause in clauses(content) if key in keys), "")
