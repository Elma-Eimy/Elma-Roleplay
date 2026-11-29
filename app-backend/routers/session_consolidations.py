"""单聊记忆巩固子路由（列表、预览、应用、审阅与撤销）。"""

from fastapi import Depends, HTTPException, Query
from sqlalchemy.orm import Session

from application.session_routes import SessionAPIRouter
from core.database import get_db
from schemas import (
    MemoryConsolidationApplyRequest,
    MemoryConsolidationPreviewRequest,
    MemoryConsolidationReviewRequest,
)
import services.memory.memory_consolidation_service as memory_consolidation_service
import services.memory.session_memory_service as session_memory_service

router = SessionAPIRouter()


def _consolidation_response(action, *args):
    try:
        return action(*args)
    except session_memory_service.SessionMemoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except memory_consolidation_service.ConsolidationConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except memory_consolidation_service.ConsolidationModelError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/{session_id}/memory-consolidations")
def list_memory_consolidations(session_id: int, limit: int = Query(10, ge=1, le=20), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    return _consolidation_response(memory_consolidation_service.list_batches, session_id, db, limit, offset)


@router.post("/{session_id}/memory-consolidations/preview")
def preview_memory_consolidation(session_id: int, request: MemoryConsolidationPreviewRequest, db: Session = Depends(get_db)):
    return _consolidation_response(memory_consolidation_service.preview, session_id, request.after_id, db, request.mode)


@router.post("/{session_id}/memory-consolidations/{batch_id}/apply")
def apply_memory_consolidation(session_id: int, batch_id: int, request: MemoryConsolidationApplyRequest, db: Session = Depends(get_db)):
    return _consolidation_response(memory_consolidation_service.apply, session_id, batch_id, request.group_ids, db, request.expected_revision)


@router.put("/{session_id}/memory-consolidations/{batch_id}/groups/{group_id}")
def review_memory_consolidation_group(session_id: int, batch_id: int, group_id: int, request: MemoryConsolidationReviewRequest, db: Session = Depends(get_db)):
    return _consolidation_response(memory_consolidation_service.review_group, session_id, batch_id, group_id, request, db)


@router.post("/{session_id}/memory-consolidations/{batch_id}/undo")
def undo_memory_consolidation(session_id: int, batch_id: int, db: Session = Depends(get_db)):
    return _consolidation_response(memory_consolidation_service.undo, session_id, batch_id, db)
