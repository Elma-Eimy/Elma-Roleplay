"""
会话接口路由 (Session Endpoints Router)

负责聚合单聊会话管理、聊天历史、立绘/角色状态、上下文压缩、Prompt 预览，
并挂载消息、记忆与记忆巩固子路由。
"""

from fastapi import Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from application.session_routes import SessionAPIRouter
from core import models
from core.config import settings
from core.database import get_db
from core.locking import cleanup_session_lock, get_session_lock, is_session_locked
from routers.session_consolidations import (
    _consolidation_response,
    apply_memory_consolidation,
    list_memory_consolidations,
    preview_memory_consolidation,
    review_memory_consolidation_group,
    router as session_consolidations_router,
    undo_memory_consolidation,
)
from routers.session_memories import (
    create_session_memory,
    delete_session_memory,
    get_memory_processing_status,
    get_session_memories,
    router as session_memories_router,
    trigger_cognition_update,
    trigger_memory_summary,
    update_session_memory,
)
from routers.session_messages import (
    delete_message,
    router as session_messages_router,
    update_message,
)
from schemas import PortraitSelectionUpdate, RoleStateUpdate, SessionCreate, SessionTitleUpdate
from services.conversation.session_access import get_single_session
import services.conversation.session_query_service as session_query_service
import services.conversation.session_service as session_service

router = SessionAPIRouter()


@router.get("/{session_id}/portrait")
def get_portrait_selection(session_id: int, db: Session = Depends(get_db)):
    from services.media.character_portraits import get_selection
    try:
        return get_selection(session_id, db)
    except LookupError as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.put("/{session_id}/portrait")
async def update_portrait_selection(session_id: int, request: PortraitSelectionUpdate, db: Session = Depends(get_db)):
    from services.media.character_portraits import update_selection, PortraitConflict
    lock = get_session_lock(session_id)
    if lock.locked():
        raise HTTPException(409, detail="当前故事正在生成回复，请完成后再切换立绘")
    await lock.acquire()
    try:
        return await run_in_threadpool(update_selection, session_id, request.portrait_id, request.expected_revision, db)
    except LookupError as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    except PortraitConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    finally:
        lock.release()


@router.get("/{session_id}/role-state")
def get_role_state(session_id: int, db: Session = Depends(get_db)):
    from services.conversation.role_state_service import get_state
    try:
        return get_state(session_id, db)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/{session_id}/role-state")
async def update_role_state(session_id: int, request: RoleStateUpdate, db: Session = Depends(get_db)):
    from services.conversation.role_state_service import update_state, StateConflict
    lock = get_session_lock(session_id)
    if lock.locked():
        raise HTTPException(status_code=409, detail="当前故事正在生成回复，请完成后再修改状态")
    await lock.acquire()
    try:
        return await run_in_threadpool(update_state, session_id, request.patch, request.expected_revision, db)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except StateConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        lock.release()


@router.post("/create")
def create_session(request: SessionCreate, db: Session = Depends(get_db)):
    """
    创建新的对话会话。
    不指定 parent_session_id 则从角色设定全新创建；指定则从父会话分支继承。
    """
    try:
        result = session_service.create_session_service(
            character_id=request.character_id,
            parent_session_id=request.parent_session_id,
            title=request.title,
            greeting_index=request.greeting_index,
            start_message_id=request.start_message_id,
            db=db
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("")
def list_sessions(
    character_id: int = Query(..., description="筛选指定角色的会话"),
    include_last_message: bool = Query(True, description="是否返回最后一条有效消息"),
    limit: int = Query(50, ge=1, le=100, description="限制返回数量"),
    offset: int = Query(0, ge=0, description="偏移量"),
    db: Session = Depends(get_db),
):
    """获取某个角色的会话列表、最后有效消息和标准分页信息。"""
    return session_query_service.get_character_sessions(
        character_id=character_id,
        include_last_message=include_last_message,
        limit=limit,
        offset=offset,
        db=db,
    )


@router.get("/recent")
def list_recent_sessions(
    limit: int = Query(50, ge=1, le=100, description="每页返回的会话数量"),
    offset: int = Query(0, ge=0, description="分页偏移量"),
    db: Session = Depends(get_db),
):
    """获取首页最近会话及其角色、最后一条有效消息摘要。"""
    return session_query_service.get_recent_sessions(limit=limit, offset=offset, db=db)


@router.get("/{session_id}")
def get_session_detail(session_id: int, db: Session = Depends(get_db)):
    """获取会话详情（含 Persona 完整状态 + Character 基本信息）"""
    result = session_query_service.get_session_detail(session_id, db)
    if result is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return result


@router.get("/{session_id}/context-compression")
def get_context_compression(session_id: int, db: Session = Depends(get_db)):
    from services.conversation.context_compression import context_status
    try:
        return context_status(session_id, db)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{session_id}/history")
def get_session_history(
    session_id: int,
    limit: int = Query(None, ge=1, description="获取聊天历史记录的条数限制"),
    before_id: int = Query(None, description="仅获取此消息ID之前的历史消息"),
    db: Session = Depends(get_db),
):
    """获取会话的聊天历史"""
    # 状态先于历史读取；生成在查询期间结束时，保守要求客户端再读取一次，
    # 避免把旧历史与刚释放的锁组合成“已完成”的响应。
    was_generating = is_session_locked(session_id)
    # 动态应用配置文件的默认拉取值与上限控制
    fetch_limit = limit if (isinstance(limit, int) and limit is not None) else settings.APP_HISTORY_FETCH_DEFAULT
    fetch_limit = min(fetch_limit, settings.APP_HISTORY_FETCH_MAX)

    fetch_before_id = before_id if isinstance(before_id, int) else None
    page = session_query_service.get_session_history_page(session_id, db, fetch_limit, fetch_before_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Session not found")
    messages, candidate_groups = page

    session_history = []
    for m in messages:
        msg_dict = {
            "id": m.id,
            "role": m.role.value,
            "content": m.content,
            "reasoning_content": m.reasoning_content,
            "emotion_tag": m.emotion_tag,
            "affection_change": m.affection_change,
            "created_at": m.created_at.isoformat() if m.created_at else None,
            "parent_id": m.parent_id,
            "is_active": m.is_active,
            "audio_path": m.audio_path,
        }

        if m.role.value == "assistant":
            # 查找此轮对话的所有候选回复列表
            candidates = candidate_groups.get(m.parent_id) or [m]

            msg_dict["candidates"] = [
                {
                    "id": c.id,
                    "content": c.content,
                    "reasoning_content": c.reasoning_content,
                    "emotion_tag": c.emotion_tag,
                    "affection_change": c.affection_change,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "audio_path": c.audio_path,
                }
                for c in candidates
            ]

            active_idx = 0
            for idx, c in enumerate(candidates):
                if c.id == m.id:
                    active_idx = idx
                    break
            msg_dict["active_index"] = active_idx

        session_history.append(msg_dict)

    return {
        "session_id": session_id,
        "messages": session_history,
        "is_generating": was_generating or is_session_locked(session_id),
    }


@router.put("/{session_id}/title")
def update_session_title(
    session_id: int,
    request: SessionTitleUpdate,
    db: Session = Depends(get_db)
):
    """更新指定会话的标题"""
    try:
        return session_service.update_session_title(session_id, request.title, db)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{session_id}")
@router.post("/{session_id}/delete")
def delete_session(session_id: int, db: Session = Depends(get_db)):
    """
    安全删除会话。
    直接导入会话业务层的 safe_delete_session 执行。
    """
    try:
        result = session_service.safe_delete_session(session_id, db)
        # 清理内存中残留的对应异步锁，防止长期运行后内存缓慢增长
        cleanup_session_lock(session_id)
        return {"message": "Session deleted successfully", **result}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{session_id}/compile_prompt")
async def compile_session_prompt(
    session_id: int,
    user_nickname: str = "用户",
    db: Session = Depends(get_db)
):
    """
    预览/编译当前会话的最近一次大模型 Prompt 组装。
    """
    import services.conversation.context_assembler as context_assembler
    from services.conversation.prompting.compiler import compile_system_prompt
    from services.conversation.prompting.token_estimator import estimate_prompt_tokens

    session = get_single_session(session_id, db)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    persona = session.persona
    if not persona:
        raise HTTPException(status_code=404, detail="Session has no persona")

    character = persona.character
    if not character:
        raise HTTPException(status_code=404, detail="Character not found")

    # 1. 查找最后一条用户消息
    last_user_msg = (
        db.query(models.ChatMessage)
        .filter(
            models.ChatMessage.session_id == session_id,
            models.ChatMessage.role == models.MessageRole.user,
            models.ChatMessage.is_active == True
        )
        .order_by(models.ChatMessage.id.desc())
        .first()
    )

    if not last_user_msg:
        # 如果没有用户消息，只有系统开场白，直接组装 System Prompt 和首条消息
        system_prompt = compile_system_prompt(character, persona, user_nickname)
        first_assistant_msg = (
            db.query(models.ChatMessage)
            .filter(
                models.ChatMessage.session_id == session_id,
                models.ChatMessage.role == models.MessageRole.assistant,
                models.ChatMessage.is_active == True
            )
            .order_by(models.ChatMessage.id.asc())
            .first()
        )
        messages = [{"role": "system", "content": system_prompt}]
        if first_assistant_msg:
            emo = first_assistant_msg.emotion_tag or "平静"
            change = first_assistant_msg.affection_change or 0
            formatted_xml = f"<reply>{first_assistant_msg.content}</reply>\n<status emotion=\"{emo}\" affection_change=\"{int(change)}\"/>"
            messages.append({"role": "assistant", "content": formatted_xml})
        return {
            "messages": messages,
            "token_estimate": estimate_prompt_tokens(messages),
        }

    # 2. 直接调用 context_assembler 进行 100% 同源拼装
    messages = await context_assembler.assemble_prompt_context(
        session_id=session_id,
        character=character,
        persona=persona,
        user_msg=last_user_msg,
        old_reply=None,
        db=db,
        user_nickname=user_nickname
    )

    return {
        "messages": messages,
        "token_estimate": estimate_prompt_tokens(messages),
    }


router.include_router(session_messages_router)
router.include_router(session_memories_router)
router.include_router(session_consolidations_router)
