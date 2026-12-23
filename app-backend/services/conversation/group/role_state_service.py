"""群聊成员状态手动校正；遵循与立绘一致的轮次与候选版本边界。"""
import json
from datetime import datetime

from core.models import SessionPersona
from services.conversation.role_state_schema import encode_state, merge_state, validate_patch
from services.conversation.session_access import SessionKindConflict, check_chat_arguments, group_session_operation
from . import context_service, guards, operation_service as operations
from .session_service import GroupSessionNotFound, GroupSessionValidationError, _begin_write, _locked_write


@group_session_operation
async def update_group_member_role_state(session_id: int, persona_id: int, patch: dict, expected: tuple, db):
    with db.no_autoflush:
        check_chat_arguments({"session_id": session_id, "persona_id": persona_id}, db, kind="group")
        guards.require_group(session_id, db)
    guards.require_clean_transaction(db)
    try:
        clean_patch = validate_patch(patch, manual=True)
    except (ValueError, TypeError) as exc:
        raise GroupSessionValidationError(str(exc)) from exc
    return await _locked_write([session_id], _update, session_id, persona_id, clean_patch, expected, db)


def _merge_manual_tombstones(existing: dict, patch: dict) -> dict:
    """合并手动校正补丁时保留 null 清除墓碑，供后续跨轮重放。"""
    manual = dict(existing) if isinstance(existing, dict) else {}
    if "scene" in patch:
        manual["scene"] = patch["scene"]
    if "time" in patch:
        manual["time"] = patch["time"]
    actors = dict(manual.get("characters") or {})
    for name, fields in patch.get("characters", {}).items():
        actor = dict(actors.get(name) or {})
        actor.update(fields)
        actors[name] = actor
    if actors:
        manual["characters"] = actors
    return manual


def _update(session_id, persona_id, clean_patch, expected, db):
    try:
        _begin_write(db)
        group = guards.require_group(session_id, db)
        member = db.get(SessionPersona, persona_id)
        if member is None or member.session_id != session_id:
            raise GroupSessionNotFound("成员不属于本群或不存在")
        if member.left_at is not None:
            raise GroupSessionValidationError("已退场成员不能修改角色状态")
        if member.group_origin is None:
            raise GroupSessionValidationError("群聊成员缺少人格起点")
        latest = operations._latest(session_id, db)
        selected = operations._observed(group, latest, expected, db)
        if latest is not None and (latest.confirmed_at is not None or selected is None or selected.status != "awaiting_confirmation"):
            raise SessionKindConflict("只能校正无轮次起步或最新未确认成功候选的成员状态")
        if selected is not None:
            current_state, _ = context_service._member_state(member, group, latest, selected, 2**63 - 1, db)
        else:
            current_state, _ = context_service._initial_member_role_state(member, group)
        try:
            merged = merge_state(current_state, clean_patch)
        except (ValueError, TypeError) as exc:
            raise GroupSessionValidationError(str(exc)) from exc

        now = datetime.utcnow()
        if selected is not None:
            all_manual = json.loads(selected.role_state_manual_json or "{}")
            pid_key = str(persona_id)
            all_manual[pid_key] = _merge_manual_tombstones(all_manual.get(pid_key), clean_patch)
            selected.role_state_manual_json = json.dumps(all_manual, ensure_ascii=False, sort_keys=True)
            selected.revision += 1
        else:
            member.role_state_base = encode_state(merged)
        group.group_revision += 1
        group.updated_at = now
        result = {
            "session_id": session_id,
            "persona_id": persona_id,
            "state": merged,
            "group_revision": group.group_revision,
            "candidate_revision": selected.revision if selected is not None else None,
        }
        db.commit()
        return result
    except BaseException:
        db.rollback()
        raise
