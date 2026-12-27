"""群聊创建与读取的 HTTP 契约；来源快照由服务端冻结。"""
import asyncio
import json
from fastapi import Depends, HTTPException, Query, Request, Path
from fastapi.responses import StreamingResponse
from uuid import UUID
from typing import Annotated, Literal
from sqlalchemy.orm import Session

from application.session_routes import GroupSessionAPIRouter
from core.database import get_db
from schemas import (GroupSessionCreate, GroupSessionTitleUpdate, GroupSessionPacingUpdate,
                     GroupSharedSettingUpdate, GroupMemberMuteUpdate, GroupMemberAdd,
                     GroupRoundSend, GroupRoundRegenerate, GroupRoundMutation, GroupCandidateCommand, GroupRequestResolution,
                     GroupPortraitChange, GroupRoleStateUpdate, GroupMemoryUpdate, SQLITE_INT_MAX)
from core.locking import GroupRuntimeOwner
from services.conversation.group import session_service as service
from services.conversation.group.history_service import list_group_rounds
from services.conversation.group.background_service import cancel_group_operation, submit_group_operation
from services.conversation.group.operation_service import accept_group_operation, resolve_group_request
from services.conversation.group import query_service as queries
from services.conversation.group.stream_hub import get_group_stream_hub
from services.conversation.group.role_state_service import update_group_member_role_state
from services.media.group_portraits import update_group_portrait
from services.memory.group_memory_view import update_member_memory, delete_member_memory

router = GroupSessionAPIRouter()
GroupResourceId = Annotated[int, Path(gt=0, le=SQLITE_INT_MAX)]


@router.get('/{session_id}/members/{persona_id}/memories')
def get_group_member_memories(session_id: GroupResourceId, persona_id: GroupResourceId,
    q: str = Query('', max_length=1000), scope: Literal['all', 'local', 'inherited'] = 'all',
    status: Literal['active', 'superseded', 'all'] = 'active',
    limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=SQLITE_INT_MAX), db: Session = Depends(get_db)):
    try:
        return queries.get_member_memories(session_id, persona_id, db, q=q, scope=scope, status=status,
                                           limit=limit, offset=offset)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.put('/{session_id}/members/{persona_id}/memories/{card_id}')
async def update_group_member_memory(session_id: GroupResourceId, persona_id: GroupResourceId,
                                     card_id: GroupResourceId, body: GroupMemoryUpdate,
                                     db: Session = Depends(get_db)):
    try:
        return await update_member_memory(session_id, persona_id, card_id, body.content, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.post('/{session_id}/members/{persona_id}/memories/{card_id}/delete')
async def delete_group_member_memory(session_id: GroupResourceId, persona_id: GroupResourceId,
                                     card_id: GroupResourceId, db: Session = Depends(get_db)):
    try:
        return await delete_member_memory(session_id, persona_id, card_id, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.get('/{session_id}/members/{persona_id}/compile_prompt')
def compile_group_member_prompt(session_id: GroupResourceId, persona_id: GroupResourceId,
                                db: Session = Depends(get_db)):
    try:
        return queries.compile_member_prompt(session_id, persona_id, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


def _http_error(exc):
    return HTTPException(404 if isinstance(exc, service.GroupSessionNotFound) else 422, detail=str(exc))


def _available(result, request):
    owner = getattr(request.app.state, "group_runtime_owner", None)
    ready = bool(isinstance(owner, GroupRuntimeOwner) and owner.active and owner.accepting)
    result["can_generate"] = ready
    if not ready and "current" in result:
        result["current"]["capabilities"].update(can_send=False, can_regenerate=False)
        for candidate in result.get("candidates", [result.get("candidate")]):
            if candidate:
                candidate["can_resume"] = False
    return result


@router.post("")
async def create_group_session(request: GroupSessionCreate, http: Request, db: Session = Depends(get_db)):
    draft = service.GroupSessionDraft(
        members=tuple(service.GroupMember(member.character_id, member.origin.mode, member.origin.source_session_id,
                                          member.greeting_index, member.greeting_content)
                      for member in request.members), title=request.title,
        user_nickname=request.user_nickname, shared_setting=request.shared_setting, pacing=request.pacing,
    )
    try:
        return _available(await service.create_group_session(draft, db), http)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.get("")
def list_group_sessions(http: Request, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=SQLITE_INT_MAX),
                        db: Session = Depends(get_db)):
    result = service.list_group_sessions(db, limit=limit, offset=offset)
    for item in result["sessions"]:
        _available(item, http)
    return result


@router.get("/{session_id}")
def get_group_session(session_id: GroupResourceId, http: Request, db: Session = Depends(get_db)):
    try:
        return _available(service.get_group_session_detail(session_id, db), http)
    except service.GroupSessionNotFound as exc:
        raise _http_error(exc) from exc


@router.put("/{session_id}/title")
async def rename_group_session(session_id: GroupResourceId, body: GroupSessionTitleUpdate, db: Session = Depends(get_db)):
    try:
        return await service.rename_group_session(session_id, body.title, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.put("/{session_id}/pacing")
async def update_group_pacing(session_id: GroupResourceId, body: GroupSessionPacingUpdate, db: Session = Depends(get_db)):
    try:
        return await service.update_group_session_pacing(session_id, body.pacing, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.put("/{session_id}/shared-setting")
async def update_group_shared_setting(session_id: GroupResourceId, body: GroupSharedSettingUpdate,
                                      db: Session = Depends(get_db)):
    try:
        return await service.update_group_shared_setting(session_id, body.shared_setting, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.put("/{session_id}/members/{persona_id}/mute")
async def set_group_member_mute(session_id: GroupResourceId, persona_id: GroupResourceId,
                                body: GroupMemberMuteUpdate, db: Session = Depends(get_db)):
    try:
        return await service.set_group_member_muted(session_id, persona_id, body.is_muted, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.post("/{session_id}/members")
async def add_group_member(session_id: GroupResourceId, body: GroupMemberAdd, http: Request,
                           db: Session = Depends(get_db)):
    member = service.GroupMember(body.character_id, body.origin.mode, body.origin.source_session_id)
    try:
        return _available(await service.add_group_member(session_id, member, db), http)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.post("/{session_id}/members/{persona_id}/leave")
async def leave_group_member(session_id: GroupResourceId, persona_id: GroupResourceId, http: Request,
                             db: Session = Depends(get_db)):
    try:
        return _available(await service.archive_group_member(session_id, persona_id, db), http)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.post("/{session_id}/members/{persona_id}/restore")
async def restore_group_member(session_id: GroupResourceId, persona_id: GroupResourceId, http: Request,
                               db: Session = Depends(get_db)):
    try:
        return _available(await service.restore_group_member(session_id, persona_id, db), http)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.post("/{session_id}/delete")
async def delete_group_session(session_id: GroupResourceId, db: Session = Depends(get_db)):
    try:
        return await service.delete_group_session(session_id, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.get("/{session_id}/portraits")
def get_group_portraits(session_id: GroupResourceId, db: Session = Depends(get_db)):
    try:
        return queries.get_group_portraits(session_id, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.put("/{session_id}/members/{persona_id}/portrait")
async def set_group_portrait(session_id: GroupResourceId, persona_id: GroupResourceId,
                            body: GroupPortraitChange, db: Session = Depends(get_db)):
    expected = (body.expected_group_revision, body.observed_round_id,
                body.observed_candidate_id, body.observed_candidate_revision)
    try:
        return await update_group_portrait(session_id, persona_id, body.portrait_id, expected, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.put("/{session_id}/members/{persona_id}/role-state")
async def set_group_member_role_state(session_id: GroupResourceId, persona_id: GroupResourceId,
                                      body: GroupRoleStateUpdate, db: Session = Depends(get_db)):
    expected = (body.expected_group_revision, body.observed_round_id,
                body.observed_candidate_id, body.observed_candidate_revision)
    try:
        return await update_group_member_role_state(session_id, persona_id, body.patch, expected, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.get("/{session_id}/rounds")
def get_group_rounds(session_id: GroupResourceId, http: Request, limit: int = Query(20, ge=1, le=100),
                     offset: int = Query(0, ge=0, le=SQLITE_INT_MAX), db: Session = Depends(get_db)):
    try:
        return _available(list_group_rounds(session_id, db, limit=limit, offset=offset), http)
    except service.GroupSessionNotFound as exc:
        raise _http_error(exc) from exc


async def _generate(session_id, kind, body, http, db, round_id=None):
    owner = getattr(http.app.state, "group_runtime_owner", None)
    if not isinstance(owner, GroupRuntimeOwner) or not owner.active:
        raise HTTPException(503, detail="群聊执行服务不可用")
    options = body.model_dump()
    request_id = str(options.pop("client_request_id"))
    revision = options.pop("expected_group_revision")
    try:
        receipt = await submit_group_operation(session_id, request_id, kind, revision, db,
            runtime=owner, round_id=round_id, http_resources=True, **options)
        return {**receipt, "request_id": request_id, "kind": kind}
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(422, detail="模型选择或持久参数无效") from exc


@router.post("/{session_id}/rounds", status_code=202)
async def send_group_round(session_id: GroupResourceId, body: GroupRoundSend, http: Request, db: Session = Depends(get_db)):
    return await _generate(session_id, "send", body, http, db)


@router.post("/{session_id}/rounds/{round_id}/regenerate", status_code=202)
async def regenerate_group_round(session_id: GroupResourceId, body: GroupRoundRegenerate, http: Request,
                                 round_id: int = Path(gt=0, le=SQLITE_INT_MAX), db: Session = Depends(get_db)):
    return await _generate(session_id, "regenerate", body, http, db, round_id)


@router.post("/{session_id}/rounds/{round_id}/resume", status_code=202)
async def resume_group_round(session_id: GroupResourceId, body: GroupCandidateCommand, http: Request,
                             round_id: int = Path(gt=0, le=SQLITE_INT_MAX), db: Session = Depends(get_db)):
    try:
        queries.require_shared_resume(session_id, body.target_candidate_id, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc
    return await _generate(session_id, "resume", body, http, db, round_id)


async def _mutate(session_id, round_id, kind, body, db):
    options = body.model_dump()
    request_id = str(options.pop("client_request_id"))
    revision = options.pop("expected_group_revision")
    try:
        receipt = await accept_group_operation(session_id, request_id, kind, revision, db, round_id=round_id, **options)
        return {**receipt, "request_id": request_id, "kind": kind}
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.post("/{session_id}/rounds/{round_id}/select-candidate")
async def select_group_candidate(session_id: GroupResourceId, body: GroupCandidateCommand,
                                 round_id: int = Path(gt=0, le=SQLITE_INT_MAX), db: Session = Depends(get_db)):
    return await _mutate(session_id, round_id, "select", body, db)


@router.post("/{session_id}/rounds/{round_id}/discard")
async def discard_group_round(session_id: GroupResourceId, body: GroupRoundMutation,
                              round_id: int = Path(gt=0, le=SQLITE_INT_MAX), db: Session = Depends(get_db)):
    return await _mutate(session_id, round_id, "discard", body, db)


@router.get("/{session_id}/requests/{client_request_id}")
def get_group_request(session_id: GroupResourceId, client_request_id: UUID, http: Request, db: Session = Depends(get_db)):
    try:
        return _available(queries.get_group_request(session_id, str(client_request_id), db), http)
    except service.GroupSessionNotFound as exc:
        raise _http_error(exc) from exc


@router.post("/{session_id}/requests/{client_request_id}/resolve")
async def resolve_missing_group_request(session_id: GroupResourceId, client_request_id: UUID,
                                        body: GroupRequestResolution, db: Session = Depends(get_db)):
    try:
        return await resolve_group_request(session_id, client_request_id, body.expected_group_revision, db)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.get("/{session_id}/requests/{client_request_id}/stream")
async def stream_group_request(session_id: GroupResourceId, client_request_id: UUID, http: Request,
                               db: Session = Depends(get_db)):
    request_id = str(client_request_id)
    try:
        detail = queries.get_group_request(session_id, request_id, db)
    except service.GroupSessionNotFound as exc:
        raise _http_error(exc) from exc

    sse_headers = {
        "X-Accel-Buffering": "no",
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
    }

    if detail["status"] in ("succeeded", "failed"):
        terminal = {
            "event": "done",
            "operation_id": detail["operation_id"],
            "round_id": detail["round_id"],
            "candidate_id": detail["candidate_id"],
            "status": detail["status"],
            "finish_reason": detail["candidate"].get("finish_reason"),
            "error_code": detail.get("error_code"),
            "revision": detail["candidate"].get("revision"),
        }

        async def completed_stream():
            yield f"data: {json.dumps(terminal, ensure_ascii=False)}\n\n"

        return StreamingResponse(completed_stream(), media_type="text/event-stream", headers=sse_headers)

    owner = getattr(http.app.state, "group_runtime_owner", None)
    subscription = None
    if isinstance(owner, GroupRuntimeOwner) and owner.active:
        subscription = get_group_stream_hub(owner).subscribe(session_id, request_id)

    if subscription is None:
        async def fallback_stream():
            yield f"data: {json.dumps({'event': 'fallback', 'reason': 'stream_unavailable'}, ensure_ascii=False)}\n\n"

        return StreamingResponse(fallback_stream(), media_type="text/event-stream", headers=sse_headers)

    initial_event, queue, unsubscribe = subscription

    async def event_generator():
        try:
            yield f"data: {json.dumps(initial_event, ensure_ascii=False)}\n\n"
            if queue is None:
                return
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                if event is None:
                    break
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                if event.get("event") in ("done", "fallback"):
                    break
        except asyncio.CancelledError:
            pass
        finally:
            unsubscribe()

    return StreamingResponse(event_generator(), media_type="text/event-stream", headers=sse_headers)


@router.post("/{session_id}/operations/{operation_id}/cancel")
async def cancel_group_request(session_id: GroupResourceId, operation_id: GroupResourceId, http: Request,
                               db: Session = Depends(get_db)):
    owner = getattr(http.app.state, "group_runtime_owner", None)
    if not isinstance(owner, GroupRuntimeOwner) or not owner.active:
        raise HTTPException(503, detail="群聊执行服务不可用")
    try:
        return _available(await cancel_group_operation(session_id, operation_id, db, runtime=owner), http)
    except (service.GroupSessionNotFound, service.GroupSessionValidationError) as exc:
        raise _http_error(exc) from exc


@router.get("/{session_id}/rounds/{round_id}/candidates")
def get_group_candidates(session_id: GroupResourceId, http: Request, round_id: int = Path(gt=0, le=SQLITE_INT_MAX),
                          limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=SQLITE_INT_MAX), db: Session = Depends(get_db)):
    try:
        return _available(queries.list_group_candidates(session_id, round_id, db, limit=limit, offset=offset), http)
    except service.GroupSessionNotFound as exc:
        raise _http_error(exc) from exc


@router.get("/{session_id}/rounds/{round_id}/candidates/{candidate_id}")
def get_group_candidate(session_id: GroupResourceId, http: Request, round_id: int = Path(gt=0, le=SQLITE_INT_MAX),
                         candidate_id: int = Path(gt=0, le=SQLITE_INT_MAX), db: Session = Depends(get_db)):
    try:
        return _available(queries.get_group_candidate(session_id, round_id, candidate_id, db), http)
    except service.GroupSessionNotFound as exc:
        raise _http_error(exc) from exc
