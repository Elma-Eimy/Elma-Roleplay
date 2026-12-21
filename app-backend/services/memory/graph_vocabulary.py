"""Single vocabulary for extraction instructions, new edges and display labels."""

import re
import unicodedata

RELATION_LABELS = {
    "friend_of": "朋友", "partner_of": "恋人", "sibling_of": "兄弟姐妹", "spouse_of": "配偶",
    "parent_of": "是其父母之一", "mentor_of": "是其导师", "member_of": "隶属",
    "likes": "喜欢", "dislikes": "不喜欢", "loves": "爱", "has_crush_on": "暗恋",
    "former_partner_of": "前恋人", "identity_of": "真实身份", "renamed_to": "更名为",
    "distrusts": "不信任", "leader_of": "负责人", "captain_of": "船长",
    "no_longer_lives_in": "已迁出", "former_captain_of": "曾任船长", "former_leader_of": "前负责人", "team_leader_of": "队长",
    "doctor_of": "担任医生", "navigator_of": "领航员", "found": "找到", "handed_over": "移交",
    "cancelled_plan": "取消计划", "trusts": "信任", "fears": "害怕", "knows": "认识",
    "witnessed": "亲眼目睹", "was_told": "被告知", "aware_of": "已知情", "unaware_of": "尚不知情",
    "no_longer_safekeeps": "不再保管", "occupation": "职业", "owns": "拥有", "holds": "持有", "safekeeps": "保管", "cherishes": "珍藏",
    "lives_in": "居住于", "visited": "到访过", "frequents": "常去",
    "not_participated_in": "未参与", "unrelated_to": "与其无关", "admitted": "自认",
    "located_at": "位于", "participated_in": "参与", "experienced": "经历",
    "planned_with": "共同约定", "planned_for": "计划参加", "venue": "地点为",
    "promised_to": "承诺给", "promised_revisit": "约定重访",
}
KNOWLEDGE_RELATIONS = {"witnessed", "was_told", "aware_of", "unaware_of"}
FORMER_ROLES = {"former_captain_of", "former_leader_of"}
SYMMETRIC = {"former_partner_of", "friend_of", "partner_of", "sibling_of", "spouse_of", "planned_with"}
_ALIASES = {
    "formerly_captain_of": "former_captain_of", "former_ship_captain_of": "former_captain_of",
    "formerly_leader_of": "former_leader_of", "does_not_trust": "distrusts", "distrust": "distrusts",
    "attended": "participated_in", "took_part_in": "participated_in",
    "ex_partner_of": "former_partner_of", "breakup_with": "former_partner_of",
    "dating": "partner_of", "romantic_partner_of": "partner_of",
    "friend": "friend_of", "friends_with": "friend_of", "is_friend_of": "friend_of",
    "sibling": "sibling_of", "siblings": "sibling_of", "married_to": "spouse_of",
    "resides_in": "lives_in", "living_in": "lives_in", "located_in": "located_at",
    "fond_of": "likes", "like": "likes", "trust": "trusts", "owns_item": "owns",
    **{label: key for key, label in RELATION_LABELS.items()},
}
_INVERSE = {"owned_by": "owns", "child_of": "parent_of", "mentored_by": "mentor_of",
            "trusted_by": "trusts", "liked_by": "likes"}
# Historical rows retain their original endpoints, including inverse verbs.
_LEGACY_LABELS = {"owned_by": "归其所有", "child_of": "是其子女", "mentored_by": "师从",
                  "trusted_by": "受其信任", "liked_by": "被其喜欢", "related": "关联"}


def relation_key(raw: str) -> str:
    token = re.sub(r"[\s-]+", "_", unicodedata.normalize("NFKC", raw).strip().casefold())
    return _ALIASES.get(token, token)


def relation_label(raw: str) -> str:
    key = relation_key(raw)
    return RELATION_LABELS.get(key) or _LEGACY_LABELS.get(key) or raw


def canonical_edge(source: str, key: str, target: str) -> tuple[str, str, str]:
    if key in _INVERSE:
        return target, _INVERSE[key], source
    if key in SYMMETRIC and target < source:
        return target, key, source
    return source, key, target


GRAPH_PROMPT = """
2. entities：重要实体数组。每项含 name（正式名称，用户统一写“用户”）、entity_type（person 人物、place 地点、object 物品、event 事件或约定、organization 组织、concept 其他）、aliases（仅本批明确同一身份的昵称或简称，去重，不收代词和泛称）、description（简短客观中文，写明主体，保留限定条件）、memory_indices。
3. relations：关系数组。每项含 source、target（复用实体正式名称）、relation_type、description（中文完整事实，保留方向、否定和时间）、importance（0 到 1）、memory_indices。
【图谱事实与证据】
知情范围：只用本批明确公开的原话。每人每事独立成卡，保留获知方式和传话人。关系方向都从知情或不知情的人指向具名事件或秘密。亲眼目睹用 witnessed，被明确告知用 was_told，明确知道但未说明途径用 aware_of，明确尚不知道用 unaware_of。knows 只表示认识某人。例：“林夏告诉了沈宁撤离计划”应写 沈宁 was_told 撤离计划，原话保留在卡中。被告知不证明亲历或消息为真。不能因在场、认识、关系亲近、计划告知或没提到某人推断其知情与否。尚不知情与后来获知分开记录，区分历史经历和当前状态。
同名人物：原文明说“医生林夏和记者林夏不是同一个人”时，将这句区别按原话独立保存为 fact，列出 person 实体林夏并引用该卡。各人的事实分别成卡，正文和关系描述保留原文的完整限定称呼，实体 name 和关系端点仍写共同姓名，各自只引用自己的卡。不得把两人的限定称呼互列为别名。只提到共同姓名且无法判断是谁时不建边。转职、兼职和加入新组织本身不能证明有两个人。
身份纠正：若原文明确核实这两个称呼其实指同一个人，也按原话独立成卡，保留两个完整限定称呼，列出共同姓名的 person 并引用该卡。疑问、猜测和传闻不算纠正。
跨批实体：原文明示更名时，用新正式名称作 name，旧名放入 aliases，并单独保存这张身份记忆。昵称与正式名的对应也需要明确依据，不能仅凭同名猜测。后续只出现昵称时保留原称呼，不要把历史提示里的身份写入新事实。同一昵称对应多人且本批无法判定是谁时，不建该人物的边。
人物职业用 人物 occupation 职业，禁止把自己作为职业、职务或更名关系的另一端。移交事件和当前保管状态分卡：新保管人 safekeeps 物品、原保管人 no_longer_safekeeps 物品，时间 current，所有权单列。出示物品不等于拥有，使用 holds。遭指控或被迫承认不代表实际参与，指控只记 reported，不生成 participated_in。
事实纠错：区分“确实听见某人承认”和“此人做过”。目击承认只记录发言及来源，不证明其参与。指控、传言、误认和自认不得写进实体名称、别名或描述成为定论，不得据此连参与边。
事件名称只写行为和对象，禁止在名称中暗示尚未证实或已被洗清的责任人。涉及具名物品时单列 object，不能只列 event。
明确查清、更正或撤销时，单独记录核实结论，写明被纠正的对象、行为与否定范围。同步列出本批直接涉及的原物品、人物或地点，用本批澄清卡更新其描述，不能只创建事件节点。不得推测未公布的责任人，也不把纠错和新的态度混在一张卡里。
例如“看见林岚承认盗走银印”只能记承认经过，不能描述银印为“林岚盗走的物品”。若后续“查明盗走银印的另有其人，林岚被迫认错”，银印描述更新为“盗走银印的另有其人”，林岚未实际参与，不连盗窃边。若同时恢复信任，另记 current 关系。
关系变化：信任与不信任、成为恋人与分手等持续变化用 relationship、state、current，明确写出双方和方向；分手后用 former_partner_of，复合后用 partner_of。不同方向、身份对应、独立关系必须分卡，不让单条变化覆盖其他事实。
每个实体和每条关系的 memory_indices 必须是直接支持该项的 memories 原数组下标列表（从 0 开始），不得用消息 ID。一个记忆可以支持多个实体和多条关系；不为凑数量新增卡或边。不同时间状态分开引用。没有依据返回空数组。
每个端点都应列在 entities，包括用户和角色（person）、有名称的约定或行程（event）。不确定代词所指就省略该边。具体职务优先于泛化的 member_of，词典没有精确词就自定义。信任和不信任分别按说话主体定向，不能推导对方也如此。
逐条对照描述：明确取消或未成行，只保留取消事实或 cancelled_plan，不得生成参与、到访或仍在计划的边；“如果下雨就取消”仍是计划。否定或猜测不能写成肯定边。曾任职务仅关联 historical 卡，不能引用现职卡。
优先使用以下关系词，括号内是含义：""" + "、".join(
    f"{key}({label})" for key, label in RELATION_LABELS.items()
) + """
对称关系只写一次：""" + "、".join(sorted(SYMMETRIC)) + """。其余从主体指向对象，如拥有者 owns 物品、父母 parent_of 子女、参与者 participated_in 事件、事件 venue 地点。没有准确词时用简短英文 snake_case，不能牺牲原意。
正例：记忆[0]“林晚把自己的银项链交给用户代管”，可写 林晚 owns 银项链、用户 safekeeps 银项链，各引用 [0]；记忆[1]“两人约定毕业在旧车站重逢”（planned），可写 林晚 planned_for 毕业重逢、用户 planned_for 毕业重逢、毕业重逢 venue 旧车站，各引用 [1]。
反例：代管不等于赠送，不能写用户 owns 银项链；约定不能写 visited 或已重逢。传闻、猜测、假装、否认均不能升格为事实；“她猜他暗恋自己”不生成 has_crush_on；“曾是恋人”仅能引用 historical 卡，不得推断当前仍相恋。不要把示例写入结果。
"""
