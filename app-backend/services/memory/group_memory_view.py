"""按成员浏览及手动维护已确认的群聊记忆，复用索引正文、事实有效性与 Outbox 同步。"""
from datetime import datetime
import json
from sqlalchemy import text
from core.models import GroupRecallCard, OutboxJob, SessionPersona
from services.conversation.session_access import SessionKindConflict, group_session_operation, check_chat_arguments
from services.conversation.group import guards
from services.conversation.group.execution_scope import has_active_operation
from services.conversation.group.session_service import (
    GroupSessionNotFound, GroupSessionValidationError, _begin_write, _locked_write
)
from services.memory.group_memory_index import CARD_ROWS
from services.memory.group_memory_facts import effective_facts


def _member_card_items(persona_id, db):
    rows = [dict(row) for row in db.execute(text(CARD_ROWS + ' AND d.persona_id=:pid ORDER BY d.id'),
                                          {'pid': persona_id}).mappings()]
    # 全卡替换与分段更正都只来自该成员、已确认采用的来源。
    rows = [row for row in rows if row['content']]
    by_id = {row['id']: row for row in rows}
    retired = {}
    for link in db.execute(text(
        'SELECT id,replaces_id FROM group_recall_cards WHERE persona_id=:pid AND deleted_at IS NULL AND replaces_id IS NOT NULL'),
        {'pid': persona_id}):
        old, new = by_id.get(link.replaces_id), by_id.get(link.id)
        if old is None or new is None or (new['round_index'] or 0) <= (old['round_index'] or 0):
            continue
        key = (old['content'].strip(), old['memory_type'], old['temporal_status'], old['temporal_note'] or '')
        retired[key] = max(retired.get(key, 0), new['round_index'])
    visible = [row for row in rows if (row['round_index'] or 0) >= retired.get(
        (row['content'].strip(), row['memory_type'], row['temporal_status'], row['temporal_note'] or ''), 0)]
    active = {row['id']: row for row in effective_facts(visible)}
    items = []
    for row in rows:
        effective = active.get(row['id'])
        item = effective or row
        if not item.get('content'):
            continue
        items.append(dict(id=row['id'], content=item['content'], memory_type=row['memory_type'] or 'fact',
            importance_score=row['importance_score'] if row['importance_score'] is not None else 0.8,
            is_local=row['round_index'] is not None, is_superseded=effective is None,
            created_at=None, indexed=bool(row['indexed'])))
    return items


@group_session_operation
def list_member_memories(persona_id, db, *, q='', scope='all', status='active', limit=20, offset=0):
    check_chat_arguments({'persona_id': persona_id}, db, kind='group')
    items = _member_card_items(persona_id, db)
    query = q.strip().casefold()
    items = [row for row in items if not query or query in row['content'].casefold()]
    facets = dict(effective_total=sum(not row['is_superseded'] for row in items),
        local_active=sum(row['is_local'] and not row['is_superseded'] for row in items),
        inherited_active=sum(not row['is_local'] and not row['is_superseded'] for row in items),
        superseded=sum(row['is_superseded'] for row in items))
    selected = [row for row in reversed(items)
        if (scope == 'all' or row['is_local'] == (scope == 'local'))
        and (status == 'all' or row['is_superseded'] == (status == 'superseded'))]
    return dict(items=selected[offset:offset+limit], total=len(selected), limit=limit, offset=offset,
                has_more=offset+limit < len(selected), facets=facets)


def _require_editable_local_card(session_id, persona_id, card_id, db):
    group = guards.require_group(session_id, db)
    member = db.get(SessionPersona, persona_id)
    if member is None or member.session_id != session_id:
        raise GroupSessionNotFound("成员不属于本群或不存在")
    if member.left_at is not None:
        raise SessionKindConflict("已退场成员的记忆为只读归档，恢复归队后可编辑")
    if has_active_operation(session_id, db):
        raise SessionKindConflict("群聊存在活动操作，暂不能修改记忆")
    card = db.get(GroupRecallCard, card_id)
    if card is None or card.persona_id != persona_id or card.deleted_at is not None:
        raise GroupSessionNotFound("记忆不存在或已删除")
    if card.capture_id is None:
        raise SessionKindConflict("入群继承记忆为只读快照，不能修改")
    entry = next((item for item in _member_card_items(persona_id, db) if item["id"] == card_id), None)
    if entry is None:
        raise SessionKindConflict("未确认或不可见的记忆不能修改")
    if entry["is_superseded"]:
        raise SessionKindConflict("历史原卡不能修改或删除")
    return group, card


@group_session_operation
async def update_member_memory(session_id: int, persona_id: int, card_id: int, content: str, db):
    with db.no_autoflush:
        check_chat_arguments({"session_id": session_id, "persona_id": persona_id}, db, kind="group")
        guards.require_group(session_id, db)
    guards.require_clean_transaction(db)
    if not isinstance(content, str) or not 1 <= len(content.strip()) <= 500:
        raise GroupSessionValidationError("记忆内容需要 1–500 字")
    clean = content.strip()
    return await _locked_write([session_id], _update_memory, session_id, persona_id, card_id, clean, db)


def _update_memory(session_id, persona_id, card_id, clean, db):
    try:
        _begin_write(db)
        group, card = _require_editable_local_card(session_id, persona_id, card_id, db)
        now = datetime.utcnow()
        card.manual_content = clean
        card.indexed = False
        db.add(OutboxJob(task_type="sync_group_card", payload=json.dumps({"id": card.id})))
        group.updated_at = now
        db.flush()
        updated = next(item for item in _member_card_items(persona_id, db) if item["id"] == card.id)
        db.commit()
        return {"message": "记忆已更新", "memory": updated}
    except BaseException:
        db.rollback()
        raise


@group_session_operation
async def delete_member_memory(session_id: int, persona_id: int, card_id: int, db):
    with db.no_autoflush:
        check_chat_arguments({"session_id": session_id, "persona_id": persona_id}, db, kind="group")
        guards.require_group(session_id, db)
    guards.require_clean_transaction(db)
    return await _locked_write([session_id], _delete_memory, session_id, persona_id, card_id, db)


def _delete_memory(session_id, persona_id, card_id, db):
    try:
        _begin_write(db)
        group, card = _require_editable_local_card(session_id, persona_id, card_id, db)
        now = datetime.utcnow()
        card.deleted_at = now
        card.indexed = False
        db.add(OutboxJob(task_type="sync_group_card", payload=json.dumps({"id": card.id})))
        group.updated_at = now
        db.commit()
        return {"deleted_memory_id": card.id, "persona_id": persona_id}
    except BaseException:
        db.rollback()
        raise
