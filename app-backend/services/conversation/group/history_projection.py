"""个人历史的可见范围与不可变投影；调用方持有读写事务。"""
import logging
from dataclasses import dataclass
from sqlalchemy import and_, func, or_
from core.models import (GroupRound, GroupRoundCandidate, GroupContentItem, GroupContentVisibility,
                         GroupPersonaOrigin, Session, SessionPersona)
from services.conversation.session_access import group_session_operation
from .guards import require_group
from .unit_protocol import ContentUnit
from . import unit_service as units

logger = logging.getLogger("services.conversation.group.history_service")


@dataclass(frozen=True)
class GroupHistoryItem:
    item_id: int
    round_id: int
    candidate_id: int
    round_index: int
    sequence: int
    kind: str
    speaker_persona_id: int | None
    content: str
    emotion_tag: str | None = None
    affection_change: int | None = None
    visible_units: tuple[ContentUnit, ...] = ()
    visible_passages: tuple[str, ...] = ()


def content_scope(round_, candidate, before_sequence):
    return or_(
        and_(GroupRound.round_index < round_.round_index, GroupRound.confirmed_at.isnot(None), GroupRound.discarded_at.is_(None),
             GroupRound.selected_candidate_id == GroupRoundCandidate.id,
             GroupRoundCandidate.status == "awaiting_confirmation"),
        and_(GroupRoundCandidate.id == candidate.id, GroupContentItem.sequence < before_sequence),
    )


@group_session_operation
def content_query(session_id, round_, candidate, before_sequence, db):
    require_group(session_id, db)
    return db.query(GroupContentItem, GroupRound).join(GroupRoundCandidate,
            GroupContentItem.candidate_id == GroupRoundCandidate.id).join(GroupRound,
            GroupRoundCandidate.round_id == GroupRound.id).filter(GroupRound.session_id == session_id,
                content_scope(round_, candidate, before_sequence))


@group_session_operation
def member_history(session_id, persona_id, round_, candidate, before_sequence, limit, db, *, own_patches=None):
    query = content_query(session_id, round_, candidate, before_sequence, db)
    legacy_visible = db.query(GroupContentVisibility.item_id).filter(
        GroupContentVisibility.item_id == GroupContentItem.id,
        GroupContentVisibility.recipient_persona_id == persona_id,
        GroupContentVisibility.decision == "visible").exists()
    visible = query.filter(or_(and_(GroupRoundCandidate.protocol_version == 1, legacy_visible),
        and_(GroupRoundCandidate.protocol_version == 2, units._has_visible_unit(persona_id, db))))
    # 缺行不兜底为公开；先走单次轻查询，仅在存在缺行时核对入群前/退场边界，不增加常规长历史查询次数。
    has_any_missing = query.outerjoin(
        GroupContentVisibility,
        and_(
            GroupContentVisibility.item_id == GroupContentItem.id,
            GroupContentVisibility.recipient_persona_id == persona_id,
        ),
    ).filter(GroupContentVisibility.item_id.is_(None)).first()
    if has_any_missing is not None:
        first_visible_item_id = db.query(func.min(GroupContentVisibility.item_id)).filter(
            GroupContentVisibility.recipient_persona_id == persona_id
        ).scalar()
        is_founding_member = False
        if first_visible_item_id is None:
            times = (
                db.query(GroupPersonaOrigin.captured_at, Session.created_at)
                .join(SessionPersona, SessionPersona.id == GroupPersonaOrigin.persona_id)
                .join(Session, Session.id == SessionPersona.session_id)
                .filter(GroupPersonaOrigin.persona_id == persona_id)
                .first()
            )
            is_founding_member = times is None or times[0] <= times[1]
        legacy_scope = (
            GroupContentItem.id >= first_visible_item_id
            if first_visible_item_id is not None
            else is_founding_member
        )
        snapshot_mentions_member = or_(
            GroupRoundCandidate.call_snapshot_json.contains(f'"persona_id":{persona_id}}}'),
            GroupRoundCandidate.call_snapshot_json.contains(f'"persona_id": {persona_id}}}'),
            GroupRoundCandidate.call_snapshot_json.contains(f'"persona_id":{persona_id},'),
            GroupRoundCandidate.call_snapshot_json.contains(f'"persona_id": {persona_id},'),
        )
        missing_filters = [GroupContentVisibility.item_id.is_(None)]
        if legacy_scope is False:
            missing_filters.append(
                and_(GroupRoundCandidate.call_snapshot_json.isnot(None), snapshot_mentions_member)
            )
        elif legacy_scope is True:
            missing_filters.append(
                or_(GroupRoundCandidate.call_snapshot_json.is_(None), snapshot_mentions_member)
            )
        else:
            missing_filters.append(
                or_(
                    and_(GroupRoundCandidate.call_snapshot_json.is_(None), legacy_scope),
                    and_(GroupRoundCandidate.call_snapshot_json.isnot(None), snapshot_mentions_member),
                )
            )
        missing = query.outerjoin(
            GroupContentVisibility,
            and_(
                GroupContentVisibility.item_id == GroupContentItem.id,
                GroupContentVisibility.recipient_persona_id == persona_id,
            ),
        ).filter(*missing_filters).first()
        if missing:
            logger.warning("群聊个人历史存在缺失知情记录，已按不可见处理")
    rows = visible.with_entities(
            GroupContentItem, GroupRound, GroupRoundCandidate.protocol_version, GroupRoundCandidate.dispatch_version
        ).order_by(GroupRound.round_index.desc(), GroupContentItem.sequence.desc()).limit(limit).all()
    ordered = list(reversed(rows))
    projections = units._member_projections_batch(ordered, persona_id, db)
    v2_author_items = [item for item, _, protocol_version, _ in ordered if protocol_version == 2]
    complete_author_ids = units._complete_author_visibilities_batch(v2_author_items, persona_id, db)
    result = []
    for item, owner, protocol_version, _ in ordered:
        v2 = protocol_version == 2
        visible_units, passages = projections.get(item.id, ((), ())) if v2 else ((), ())
        content = ("\n".join(passages) if v2 else
                   owner.user_content if item.kind == "user" else item.content)
        own_state_visible = item.speaker_persona_id == persona_id and (not v2 or item.id in complete_author_ids)
        # 仅供本人生成时示范，不把私有增量暴露给历史、记忆或其他成员。
        if own_patches is not None and own_state_visible and item.role_state_patch:
            own_patches[item.id] = item.role_state_patch
        result.append(GroupHistoryItem(item.id, owner.id, item.candidate_id, owner.round_index,
            item.sequence, item.kind, item.speaker_persona_id, content,
            item.emotion_tag if own_state_visible else None, item.affection_change if own_state_visible else None,
            visible_units, passages))
    return tuple(result)
