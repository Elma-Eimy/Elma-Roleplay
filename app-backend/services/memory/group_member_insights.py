"""将已确认的个人认识按发生轮次投影到本人的角色输入。"""
import json
import unicodedata

from sqlalchemy import func

from core.models import GroupMemberInsight, GroupMemoryCapture, GroupRound, SessionPersona
from services.conversation.session_access import check_chat_arguments, group_session_operation


def allowed_targets(record, persona_id, *, structured=False):
    speaker = record["speaker_id"]
    targets = ["self"] if not structured or speaker == persona_id else []
    if speaker is None and record["kind"] == "speech":
        targets.append("user")
    # 角色台词分段后仍可依据本人提出的计划形成评价，事实卡继续保留 planned 状态。
    spoken_plan = structured and record["kind"] == "plan" and record.get("assertion_kind") == "plan"
    if (speaker is not None and speaker != persona_id
            and (record["kind"] in ("speech", "action", "utterance") or spoken_plan)):
        targets.append(speaker)
    return targets


def insight_instructions(evidence):
    """只把可见记录的内部编号放进提示，原文和角色资料仍留在输入数据中。"""
    owner = evidence["persona_id"]
    own_refs = [r["ref"] for r in evidence["records"] if r["speaker_id"] == owner]
    if not own_refs:
        return "本轮本人没有记录。insights 必须为空数组，旁听内容仅按原说话人记入 cards。"
    guide = f"本次只为 persona_id={owner} 提纯。"
    choices = [{"target": target, "ref": refs} for target, refs in evidence["relationship_refs"].items()]
    if not choices:
        return guide + "没有可配对的更早对象言行，insights 仅允许 self 或留空。"
    return guide + (
        '先找本人对某人明确表达的新判断，把评价原话放进 reaction；再找被评价者先前自己的原话作为外层引文。'
        '评价某项提议时，target 指向实际提出它的成员，引用该成员的提议原文。不要归给提问者或交代背景的人。'
        '可评价对方说出的 plan，保留计划性质，不能写成已执行。'
        '只记录本人对这个对象的判断。两人对第三人的看法相近，不能据此推断两人互相认可。'
        '逐条检查本人评价指向谁，不能截取同一句对甲的评价再用来评价乙。分工、复述和附和本身不算关系变化。'
        '格式 {"target":对象,"ref":"对象的ref","quote":"对象原文短句","reaction":{"ref":"本人ref","quote":"本人评价短句"},"content":"本人对该对象的新判断"}。'
        '两处引文分属不同人，各摘对应 ref 内最短的充分原文，不能跨段。缺一就省略。'
        f'严格按以下范围配对。外层 target 和 ref 只能从 {json.dumps(choices)} 选取。'
        f'本人记录 {json.dumps(own_refs)} 只能用于 reaction.ref 或 self，绝不能用作关系印象外层 ref。')


def _validate_reaction(reaction, records, persona_id, source):
    if not isinstance(reaction, dict) or set(reaction) != {"ref", "quote"}:
        raise ValueError("关系印象缺少本人反应")
    ref, quote = reaction["ref"], reaction["quote"]
    owner = records.get(ref) if isinstance(ref, str) else None
    if (not owner or owner["speaker_id"] != persona_id
            or owner["kind"] not in ("speech", "utterance", "action", "thought", "plan")
            or "sequence" not in source or owner.get("sequence", -1) <= source["sequence"]
            or not isinstance(quote, str) or not quote.strip() or len(quote) > 200 or quote not in owner["text"]):
        raise ValueError("关系印象须引用本人随后作出的反应")


def _validated_insight(row, records, persona_id, index, *, structured):
    fields = {"target", "content", "ref", "quote"}
    if not isinstance(row, dict) or not fields <= set(row):
        raise ValueError("个人认知字段无效")
    content, ref, quote = (row[key] for key in ("content", "ref", "quote"))
    if not all(isinstance(v, str) and v.strip() for v in (content, ref, quote)):
        raise ValueError("个人认知缺少文本")
    source = records.get(ref)
    if not source or len(content) > 240 or len(quote) > 200 or quote not in source["text"]:
        raise ValueError(f"insights 第 {index} 条长度或引文与 ref 不符")
    target = row["target"]
    if source["speaker_id"] is not None and target == str(source["speaker_id"]):
        target = source["speaker_id"]
    if type(target) not in (str, int) or target not in allowed_targets(source, persona_id, structured=structured):
        raise ValueError(f"insights 第 {index} 条 target 不在所引用记录的 allowed_targets 内")
    if structured and target != "self":
        fields.add("reaction")
        _validate_reaction(row.get("reaction"), records, persona_id, source)
    if set(row) != fields:
        raise ValueError("个人认知字段无效")
    target_id = None
    if target == "self":
        kind = "cognition"
    elif target == "user":
        kind = "user"
    else:
        kind, target_id = "member", target
    return dict(kind=kind, target_persona_id=target_id, content=content, ref=ref, quote=quote)


def _normalized(content):
    return "".join(unicodedata.normalize("NFKC", content).split()).rstrip("。.")


def _repeats(insight, previous):
    text = _normalized(insight["content"])
    for old in previous:
        # 个人认识不可换类别重发。不同关系对象可以有相同的判断。
        if "cognition" not in (old["kind"], insight["kind"]):
            if (old["kind"], old.get("persona_id", old.get("target_persona_id"))) != (
                    insight["kind"], insight["target_persona_id"]):
                continue
        if _normalized(old["content"]) == text:
            return True
    return False


def validated_insights(rows, evidence, *, skip_invalid=False, previous=None):
    if not isinstance(rows, list) or len(rows) > 4:
        if skip_invalid:
            return []
        raise ValueError("个人认知数量无效")
    records = {record["ref"]: record for record in evidence["records"]}
    structured = evidence.get("schema_version") == 2
    if previous is None:
        previous = evidence.get("perspective", {}).get("previous_insights", [])
    result = []
    targets = set()
    for index, row in enumerate(rows, 1):
        try:
            insight = _validated_insight(row, records, evidence["persona_id"], index, structured=structured)
            if structured and (_repeats(insight, previous) or _repeats(insight, result)):
                raise ValueError("重复已有认识或关系印象")
            target = insight["kind"], insight["target_persona_id"]
            if insight["kind"] != "cognition" and target in targets:
                raise ValueError("同轮关系对象重复")
        except ValueError:
            if not skip_invalid:
                raise
            continue
        targets.add(target)
        result.append(insight)
    return result


@group_session_operation
def member_insights(persona_id, round_, candidate, db, *, with_history=False):
    check_chat_arguments({"persona_id": persona_id}, db, kind="group")
    if not candidate.insight_watermark:
        return []
    return _prior_insights(persona_id, round_, db, ceiling=candidate.insight_watermark, with_history=with_history)


def validated_capture_insights(rows, evidence, round_, db):
    # 后台可能在候选冻结之后才写完前轮。仅在持有写锁时判重，不改变角色可读快照。
    previous = _prior_insights(evidence["persona_id"], round_, db, ceiling=None)
    return validated_insights(rows, evidence, skip_invalid=True, previous=previous)


def _prior_insights(persona_id, round_, db, *, ceiling, with_history=False):
    insight, capture = GroupMemberInsight, GroupMemoryCapture
    # 重试可能晚于后续轮次完成，按故事顺序选各关系对象最近的印象。
    rank = func.row_number().over(partition_by=(insight.kind, insight.target_persona_id),
        order_by=(GroupRound.round_index.desc(), insight.id.desc())).label("rank")
    ranked = (db.query(insight.id.label("id"), insight.kind.label("kind"), GroupRound.round_index, rank)
        .join(capture, capture.id == insight.capture_id).join(GroupRound, GroupRound.id == capture.round_id)
        .filter(capture.session_id == round_.session_id, capture.persona_id == persona_id,
                GroupRound.round_index < round_.round_index, GroupRound.confirmed_at.isnot(None),
                GroupRound.discarded_at.is_(None), GroupRound.selected_candidate_id == capture.candidate_id))
    if ceiling is not None:
        ranked = ranked.filter(insight.id <= ceiling)
    ranked = ranked.subquery()
    rows = (db.query(insight, SessionPersona, ranked.c.round_index, ranked.c.rank)
        .select_from(insight).join(ranked, ranked.c.id == insight.id)
        .outerjoin(SessionPersona, SessionPersona.id == insight.target_persona_id)
        .filter((ranked.c.rank <= (2 if with_history else 1)) |
                ((ranked.c.kind == "cognition") & (ranked.c.rank <= 4)))
        .order_by(insight.kind, ranked.c.rank.desc(), insight.target_persona_id).all())
    # 每个关系对象的第 2 条先于第 1 条出现。旧判断只随角色上下文提供，面板和写入判重仍看最新一条。
    previous, result = {}, []
    for row, target, turn, position in rows:
        entry = dict(kind=row.kind, content=row.content)
        if with_history and row.kind != "cognition":
            key = row.kind, row.target_persona_id
            if position == 2:
                previous[key] = dict(round_index=turn, content=row.content)
                continue
            entry["round_index"] = turn
            if key in previous and _normalized(previous[key]["content"]) != _normalized(row.content):
                entry["earlier"] = previous[key]
        if target:
            entry.update(persona_id=target.id, name=target.character.name)
        result.append(entry)
    return result
