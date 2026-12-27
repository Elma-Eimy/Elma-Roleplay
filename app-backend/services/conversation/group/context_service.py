"""在同一读快照中装配个人历史、自己的候选状态和模型参数。"""
import copy
import json
from dataclasses import dataclass
from types import SimpleNamespace

from sqlalchemy import and_, func, text
from sqlalchemy.orm import selectinload

from services.memory.group_member_insights import member_insights
from services.memory.group_memory_index import SemanticQuery, unified_memories
from services.memory.group_memory_recall import recall_inherited_memories
from core.config import settings
from core.models import GroupContentItem, GroupContentVisibility, GroupRound, GroupRoundCandidate, SessionPersona
from .unit_service import _complete_author_visibilities_batch
from .history_projection import member_history, content_query
from .context_compression import read_group_context_state
from . import guards
from services.conversation.chat_engine import _prepare_generation_kwargs
from services.conversation.prompting.compiler import build_group_messages
from services.conversation.role_state_schema import decode_state, encode_state, merge_state
from services.conversation.session_access import group_session_operation
from .session_service import GroupSessionValidationError


@dataclass(frozen=True)
class GroupMemberContext:
    candidate_id: int
    revision: int
    next_sequence: int
    speaker_name: str
    state_json: str
    messages_json: str
    generation_json: str
    protocol_version: int = 1
    shared_chat: bool = False
    token_estimate: dict | None = None
    cache_breakpoints: tuple[int, ...] | None = None


def _initial_member_role_state(persona, group):
    initial = json.loads(persona.group_origin.initial_state_json)
    initial_role_state = initial["role_state"]
    if persona.role_state_base is not None and persona.role_state_base != encode_state(initial_role_state):
        return decode_state(persona.role_state_base), initial
    state = copy.deepcopy(initial_role_state)
    if group.shared_setting:
        # 共同设定可长达 20000 字，是背景文本，不能塞入限长 300 字的 scene。
        state.pop("scene", None)
    return state, initial


def _member_state(persona, group, round_, candidate, before_sequence, db):
    if persona.group_origin is None:
        raise GroupSessionValidationError("群聊成员缺少人格起点")
    state, initial = _initial_member_role_state(persona, group)
    affection, mood = initial["affection_score"] or 0, initial["current_mood"]
    rows = content_query(session_id=group.id, round_=round_, candidate=candidate, before_sequence=before_sequence, db=db).join(
        GroupContentVisibility, and_(GroupContentVisibility.item_id == GroupContentItem.id,
            GroupContentVisibility.recipient_persona_id == persona.id,
            GroupContentVisibility.decision == "visible")).filter(
        GroupContentItem.speaker_persona_id == persona.id).with_entities(
        GroupContentItem, GroupRoundCandidate.protocol_version).order_by(
        GroupRound.round_index, GroupContentItem.sequence).all()
    v2_items = [item for item, protocol_version in rows if protocol_version == 2]
    complete_ids = _complete_author_visibilities_batch(v2_items, persona.id, db)
    rows_by_candidate = {}
    for item, protocol_version in rows:
        if protocol_version == 2 and item.id not in complete_ids:
            continue
        rows_by_candidate.setdefault(item.candidate_id, []).append(item)

    prior_candidates = []
    if round_ is not None:
        prior_candidates = (
            db.query(GroupRoundCandidate)
            .join(GroupRound, GroupRoundCandidate.round_id == GroupRound.id)
            .filter(
                GroupRound.session_id == group.id,
                GroupRound.round_index < round_.round_index,
                GroupRound.confirmed_at.isnot(None),
                GroupRound.discarded_at.is_(None),
                GroupRound.selected_candidate_id == GroupRoundCandidate.id,
                GroupRoundCandidate.status == "awaiting_confirmation",
            )
            .order_by(GroupRound.round_index)
            .all()
        )
    ordered_candidates = [*prior_candidates, *([candidate] if candidate is not None else [])]
    pid_key = str(persona.id)
    has_later_in_current = (
        candidate is not None
        and db.query(GroupContentItem.id)
        .filter(GroupContentItem.candidate_id == candidate.id, GroupContentItem.sequence >= before_sequence)
        .first()
        is not None
    )
    for cand in ordered_candidates:
        for item in rows_by_candidate.get(cand.id, ()):
            if item.role_state_patch:
                state = merge_state(state, decode_state(item.role_state_patch), check_limit=False)
            affection += item.affection_change or 0
            if item.emotion_tag:
                mood = item.emotion_tag
        if cand.role_state_manual_json and (cand is not candidate or not has_later_in_current):
            manual_map = decode_state(cand.role_state_manual_json)
            manual_patch = manual_map.get(pid_key)
            if isinstance(manual_patch, dict) and manual_patch:
                state = merge_state(state, manual_patch, check_limit=False)
    return state, SimpleNamespace(parent_persona_id=None, cognition_state=initial["cognition_state"],
        affection_score=affection, current_mood=mood,
        current_scenario_override=group.shared_setting or initial["current_scenario_override"])


def _member_memories(persona_id, round_, candidate, rows, requests, basis, db, distances, *, insights=()):
    # 持久候选沿用接受时的策略；内部 v2 原型没有调用快照。
    if candidate.protocol_version != 2:
        return []
    policy = json.loads(candidate.call_snapshot_json) if candidate.call_snapshot_json else {}
    if candidate.call_snapshot_json and not policy.get("inherited_recall", False):
        return []
    if basis:
        passages = [unit["text"] for unit in basis["units"]] if "units" in basis else [basis["content"]]
        for row in reversed(rows):
            if row.round_id == round_.id and row.kind == "user":
                parts = row.visible_passages or (row.content,)
                passages.extend(parts)
    else:
        passages = [request["content"] for request in requests]
        for row in reversed(rows[-3:]):
            if row.round_id == round_.id:
                parts = row.visible_passages if row.kind == "user" else tuple(unit.text for unit in row.visible_units)
                passages.extend(parts or (row.content,))
    passages = [p for p in passages if isinstance(p, str) and p.strip()]
    if "group_card_limit" in policy:
        return unified_memories(persona_id, round_.round_index, policy["group_card_limit"], passages, db, distances,
                                facts=policy.get('fact_recall', False), insights=insights)
    return recall_inherited_memories(persona_id, passages, db)


@group_session_operation
def build_member_context(session_id, persona_id, candidate_id, expected_revision, db, *, model=None,
                         generation_parameters_json=None, history_limit=None, scope=None, preview=False):
    def read(distances):
        return _read_context(session_id, persona_id, candidate_id, expected_revision, db, model,
                             generation_parameters_json, history_limit, scope, distances, preview)
    context = read(None)
    if isinstance(context, SemanticQuery):
        # Embedding 期间不持有数据库事务，重读时复核候选 revision 与成员归属。
        return read(context.distances())
    return context


def _read_context(session_id, persona_id, candidate_id, expected_revision, db, model,
                  generation_parameters_json, history_limit, scope, distances, preview=False):
    guards.require_group(session_id, db)
    guards.require_clean_transaction(db)
    guards.positive(persona_id, "成员")
    db.rollback()
    db.expire_all()
    db.execute(text("BEGIN"))
    try:
        if preview:
            from services.conversation.session_access import SessionKindConflict
            candidate = db.get(GroupRoundCandidate, candidate_id)
            if candidate is None or candidate.session_id != session_id:
                raise GroupSessionValidationError('候选不属于本群')
            round_ = db.get(GroupRound, candidate.round_id)
            if candidate.revision != expected_revision or round_.selected_candidate_id != candidate.id:
                raise SessionKindConflict('剧情已变化，请刷新后查看提示词')
        else:
            round_, candidate = guards.require_writable_candidate(session_id, candidate_id, expected_revision, db, scope=scope)
        persona = db.get(SessionPersona, persona_id)
        if persona is None or persona.session_id != session_id:
            raise GroupSessionValidationError("发言成员不属于本群")
        group = guards.require_group(session_id, db)
        last_sequence = db.query(func.max(GroupContentItem.sequence)).filter_by(candidate_id=candidate_id).scalar()
        if last_sequence is None:
            raise GroupSessionValidationError("候选缺少用户内容项")
        before = last_sequence + 1
        policy = json.loads(candidate.call_snapshot_json or '{}')
        base_limit = min(500, max(1, settings.APP_CONTEXT_HISTORY_LIMIT if history_limit is None else history_limit))
        limit = base_limit
        if policy.get('reply_target'):
            limit = min(500, max(limit, base_limit + before - 1 if policy.get('shared_chat') else before))
        context_summary, uncovered_count = (
            read_group_context_state(session_id, round_.round_index, db, preserve_recent=True, history_limit=base_limit,
                                     persona_id=persona_id)
            if policy.get('shared_chat')
            else (None, 0)
        )
        if policy.get('shared_chat'):
            # 首批未满、压缩失败或旧摘要失效时，按个人可见性取回尚无摘要覆盖的原文。
            limit = min(500, max(limit, uncovered_count + before)) if context_summary else 500
        own_patches = {}
        rows = member_history(session_id, persona_id, round_, candidate, before,
            limit, db, own_patches=own_patches)
        from .turn_plan import _pending_requests, _current_basis
        requests = _pending_requests(round_, candidate, persona_id, before, db)
        basis = _current_basis(session_id, persona_id, round_, candidate, before, db, preview=preview)
        if basis is not None and json.loads(candidate.call_snapshot_json or '{}').get('reply_target'):
            basis['turn_reply_number'] = db.query(GroupContentItem.id).filter_by(
                candidate_id=candidate.id, kind='utterance', speaker_persona_id=persona_id).filter(
                    GroupContentItem.sequence < before).count() + 1
        if not rows and not requests:
            raise GroupSessionValidationError("没有可见内容，不能生成角色发言")
        state, state_persona = _member_state(persona, group, round_, candidate, before, db)
        members = (db.query(SessionPersona).options(selectinload(SessionPersona.character))
                   .filter_by(session_id=session_id).order_by(SessionPersona.member_slot).all())
        names = {member.id: member.character.name for member in members}
        roster = [{"persona_id": member.id, "name": names[member.id], "is_muted": bool(member.is_muted)}
                  for member in members if member.left_at is None]
        insights = member_insights(persona.id, round_, candidate, db, with_history=True)
        memories = _member_memories(persona.id, round_, candidate, rows, requests, basis, db, distances,
                                    insights=insights)
        if isinstance(memories, SemanticQuery):
            return memories
        from .session_service import public_greetings
        greetings = public_greetings(group)
        messages = build_group_messages(persona.character, state_persona, rows, names, own_patches=own_patches,
            persona_id=persona_id, user_nickname=group.user_nickname,
            shared_setting=group.shared_setting, greetings=greetings, current_role_state=state,
            active_members=roster if policy.get('shared_chat') else None,
            protocol_version=1 if policy.get('shared_chat') else candidate.protocol_version,
            current_round_id=round_.id, turn_requests=requests, response_basis=basis, inherited_memories=memories,
            insights=insights, context_summary=context_summary)
        # 所有 ORM 读取与参数准备在事务内完成，外部调用仅使用序列化快照。
        kwargs = (_prepare_generation_kwargs(persona.character, messages, model=model) if generation_parameters_json is None
                  else {**json.loads(generation_parameters_json), "messages": messages})
        from ..prompting.token_estimator import estimate_prompt_tokens
        return GroupMemberContext(candidate.id, candidate.revision, before, persona.character.name,
            json.dumps(state, ensure_ascii=False), json.dumps(messages, ensure_ascii=False), json.dumps(kwargs, ensure_ascii=False), candidate.protocol_version,
            policy.get('shared_chat', False), token_estimate=estimate_prompt_tokens(messages) if preview else None,
            cache_breakpoints=getattr(messages, "cache_breakpoints", None))
    finally:
        db.rollback()
