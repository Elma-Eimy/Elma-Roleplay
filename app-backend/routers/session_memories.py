"""单聊记忆与认知子路由（提纯进度、手动触发与记忆 CRUD）。"""

from typing import Literal
from fastapi import Depends, HTTPException, Query
from sqlalchemy.orm import Session

from application.session_routes import SessionAPIRouter
from core.database import get_db
from schemas import MemoryCreateRequest, MemoryUpdateRequest
from services.conversation.session_access import get_single_session
import services.memory.cognition_service as cognition_service
import services.memory.session_memory_query_service as session_memory_query_service
import services.memory.session_memory_service as session_memory_service

router = SessionAPIRouter()


@router.get("/{session_id}/memory-processing")
def get_memory_processing_status(session_id: int, db: Session = Depends(get_db)):
    """只读本故事的提纯任务状态，不入队或调用模型。"""
    session = get_single_session(session_id, db)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.persona is None:
        raise HTTPException(status_code=409, detail="Session has no persona")
    from services.memory.memory_extraction_jobs import processing_status
    return {"session_id": session_id, **processing_status(session.persona.id, db)}


@router.post("/{session_id}/trigger_summary")
def trigger_memory_summary(session_id: int, db: Session = Depends(get_db)):
    """手动触发指定会话的记忆提纯流程"""
    session = get_single_session(session_id, db)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    from services.memory.memory_extraction_jobs import processing_status, request_capture
    if session.persona is None:
        raise HTTPException(status_code=409, detail="Session has no persona")
    request_capture(session.persona.id, db, force=True)
    state = processing_status(session.persona.id, db)

    return {
        "message": ("记忆提纯已完成" if state["status"] == "completed" else
                    "消息来源已变化，旧候选已取消" if state["status"] == "failed" else
                    "部分记忆待重试，将自动重试" if state["status"] == "retrying" else "记忆已接收，后台处理中"),
        "session_id": session_id,
        "extracted_count": 0,
        **state,
    }


@router.post("/{session_id}/trigger_cognition")
def trigger_cognition_update(session_id: int, db: Session = Depends(get_db)):
    """手动触发指定会话的认知状态更新"""
    session = get_single_session(session_id, db)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.persona:
        raise HTTPException(status_code=404, detail="Session has no persona")

    new_cognition = cognition_service.update_cognition_state(session.persona.id, db)

    return {
        "message": "认知更新已完成",
        "session_id": session_id,
        "cognition_state": new_cognition,
    }


@router.get("/{session_id}/knowledge-graph")
def get_session_knowledge_graph(session_id: int, db: Session = Depends(get_db)):
    """只读返回当前故事分支隔离后的知识图谱实体、关系与支撑记忆证据。"""
    try:
        return session_memory_query_service.query_session_knowledge_graph(
            session_id=session_id,
            db=db,
        )
    except session_memory_query_service.MemoryQueryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{session_id}/memories/{memory_id}")
def get_memory_detail(session_id: int, memory_id: int, db: Session = Depends(get_db)):
    try:
        return session_memory_query_service.query_memory_detail(session_id=session_id, memory_id=memory_id, db=db)
    except session_memory_query_service.MemoryQueryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{session_id}/memories")
def get_session_memories(
    session_id: int,
    q: str | None = Query(None, max_length=200, description="搜索关键词"),
    scope: Literal["all", "local", "inherited"] = Query("all"),
    status: Literal["active", "superseded", "all"] = Query("active"),
    limit: int = Query(20, ge=1, le=100, description="获取记忆卡片的条数限制"),
    offset: int = Query(0, ge=0, description="获取记忆卡片的偏移量"),
    db: Session = Depends(get_db)
):
    """获取指定故事线可见记忆；筛选与统计均在数据库分页前完成。"""
    try:
        return session_memory_query_service.query_session_memories(
            session_id=session_id,
            q=q,
            scope=scope,
            status=status,
            limit=limit,
            offset=offset,
            db=db,
        )
    except session_memory_query_service.MemoryQueryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{session_id}/memories")
def create_session_memory(session_id: int, request: MemoryCreateRequest, db: Session = Depends(get_db)):
    """手动在指定会话下添加一条事实记忆（写入 SQLite 和 ChromaDB）"""
    try:
        chunk = session_memory_service.create_memory(
            session_id=session_id,
            content=request.content,
            memory_type=request.memory_type,
            importance_score=request.importance_score,
            db=db,
        )
    except session_memory_service.SessionMemoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "message": "Memory added successfully",
        "memory": {
            "id": chunk.id,
            "content": chunk.content,
            "memory_type": chunk.memory_type.value,
            "importance_score": chunk.importance_score,
            "is_local": True,
            "created_at": chunk.created_at.isoformat() if chunk.created_at else None,
            "origin_session_id": chunk.origin_session_id,
            "source_start_message_id": chunk.source_start_message_id,
            "source_message_id": chunk.source_message_id,
            "supersedes_id": chunk.supersedes_id,
            "is_superseded": False,
        }
    }


@router.put("/{session_id}/memories/{memory_id}")
def update_session_memory(session_id: int, memory_id: int, request: MemoryUpdateRequest, db: Session = Depends(get_db)):
    """更新某条属于当前会话的本地记忆（继承的只读记忆不允许在此更新）"""
    try:
        updated_chunk = session_memory_service.update_memory(
            session_id=session_id,
            memory_id=memory_id,
            content=request.content,
            importance_score=request.importance_score,
            db=db,
        )
        return {
            "message": "Memory updated successfully",
            "memory": {
                "id": updated_chunk.id,
                "content": updated_chunk.content,
                "importance_score": updated_chunk.importance_score,
                "source_start_message_id": updated_chunk.source_start_message_id,
                "source_message_id": updated_chunk.source_message_id,
                "supersedes_id": updated_chunk.supersedes_id,
            }
        }
    except session_memory_service.InheritedMemoryMutationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except session_memory_service.ProtectedMemoryMutationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except session_memory_service.SessionMemoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{session_id}/memories/{memory_id}")
def delete_session_memory(session_id: int, memory_id: int, db: Session = Depends(get_db)):
    """删除属于当前会话的某条本地记忆（继承的只读记忆不允许在此删除）"""
    try:
        session_memory_service.delete_memory(session_id, memory_id, db)
    except session_memory_service.InheritedMemoryMutationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except session_memory_service.ProtectedMemoryMutationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except session_memory_service.SessionMemoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"message": "Memory deleted successfully", "memory_id": memory_id}
