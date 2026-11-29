"""单聊消息管理子路由（编辑与删除）。"""

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from application.session_routes import SessionAPIRouter
from core.database import get_db
from schemas import MessageUpdate
import services.conversation.message_service as message_service

router = SessionAPIRouter()


@router.put("/messages/{message_id}")
def update_message(message_id: int, request: MessageUpdate, db: Session = Depends(get_db)):
    """编辑/更新单条聊天消息内容"""
    try:
        return message_service.update_message(message_id, request.content, db)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/messages/{message_id}")
@router.post("/messages/{message_id}/delete")
def delete_message(message_id: int, db: Session = Depends(get_db)):
    """
    删除单条聊天消息，并执行好感度与心情回滚缓冲，同时提供未提纯和认知指针的安全降级保护。
    """
    try:
        result = message_service.delete_message(message_id, db)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
