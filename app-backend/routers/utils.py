from datetime import date
from typing import Optional
from fastapi import UploadFile, File, HTTPException, Depends
import os
import uuid
from sqlalchemy.orm import Session
from core.database import get_db
from core.config import settings
from schemas import SettingsUpdate, TTSRequest
from services.tts_service import TTSService, SpeechBindingConflict
from services.conversation.session_access import SessionKindConflict

from application.session_routes import SessionAPIRouter

router = SessionAPIRouter()

UPLOAD_DIR = "./assets/avatars"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# 头像上传允许的文件类型与大小限制
ALLOWED_AVATAR_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_AVATAR_SIZE_BYTES = settings.SECURITY_MAX_CARD_SIZE_MB * 1024 * 1024
@router.get("/")
def read_root():
    return {"status": "Core Engine is running"}

@router.post("/upload/avatar")
def upload_avatar(file: UploadFile = File(...)):
    """通用头像上传接口"""
    # 校验文件扩展名
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_AVATAR_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型 '{ext}'。仅支持: {', '.join(ALLOWED_AVATAR_EXTENSIONS)}"
        )

    try:
        # 校验文件大小（读入内存后检查，避免写入超大文件）
        content = file.file.read()
        if len(content) > MAX_AVATAR_SIZE_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"文件过大，最大允许 {MAX_AVATAR_SIZE_BYTES // 1024 // 1024} MB。"
            )

        filename = os.path.basename(file.filename or "avatar.png")
        if not filename:
            filename = "avatar.png"
        # 加 UUID 短码前缀，防止同名头像相互覆盖
        unique_filename = f"{uuid.uuid4().hex[:8]}_{filename}"
        file_path = os.path.join(UPLOAD_DIR, unique_filename)
        with open(file_path, "wb") as buffer:
            buffer.write(content)

        return {"message": "Avatar uploaded successfully", "avatar_path": file_path}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to upload avatar: {str(e)}")


@router.get("/utils/settings")
def get_settings():
    """获取当前允许由前端动态修改的对话与检索参数值。"""
    from services.infrastructure.model_capabilities import model_catalog
    config = settings.snapshot()
    return {
        "chat_thinking_mode": config.LLM_CHAT_THINKING_MODE,
        "translation_thinking_mode": config.LLM_TRANSLATION_THINKING_MODE,
        "translation_reasoning_effort": config.LLM_TRANSLATION_REASONING_EFFORT,
        "default_chat_model": config.LLM_DEFAULT_CHAT_MODEL,
        "model_profiles": config.LLM_MODEL_PROFILES,
        "model_catalog": model_catalog(config),
        "translation_model": config.LLM_TRANSLATION_MODEL,
        "memory_model": config.LLM_MEMORY_MODEL,
        "memory_thinking_mode": config.LLM_MEMORY_THINKING_MODE,
        "memory_reasoning_effort": config.LLM_MEMORY_REASONING_EFFORT,
        "tts_preprocess_model": config.LLM_TTS_PREPROCESS_MODEL,
        "tts_thinking_mode": config.LLM_TTS_THINKING_MODE,
        "tts_reasoning_effort": config.LLM_TTS_REASONING_EFFORT,
        "group_director_model": config.LLM_GROUP_DIRECTOR_MODEL,
        "group_director_thinking_mode": config.LLM_GROUP_DIRECTOR_THINKING_MODE,
        "group_director_reasoning_effort": config.LLM_GROUP_DIRECTOR_REASONING_EFFORT,
        "temperature": config.LLM_TEMPERATURE,
        "reasoning_mode": config.LLM_REASONING_MODE,
        "context_history_limit": config.APP_CONTEXT_HISTORY_LIMIT,
        "compression_min_batch_messages": config.APP_COMPRESSION_MIN_BATCH_MESSAGES,
        "lorebook_cache_friendly": config.APP_LOREBOOK_CACHE_FRIENDLY,
        "claude_prompt_cache": config.LLM_CLAUDE_PROMPT_CACHE,
        "retrieval_top_k": config.APP_RETRIEVAL_TOP_K,
        "retrieval_context_turns": config.APP_RETRIEVAL_CONTEXT_TURNS,
        "retrieval_query_max_chars": config.APP_RETRIEVAL_QUERY_MAX_CHARS,
        "retrieval_min_importance": config.APP_RETRIEVAL_MIN_IMPORTANCE,
        "retrieval_max_distance": config.APP_RETRIEVAL_MAX_DISTANCE,
        "lorebook_scan_depth": config.APP_LOREBOOK_SCAN_DEPTH,
        "lorebook_token_budget": config.APP_LOREBOOK_TOKEN_BUDGET,
        "lorebook_max_recursive_passes": config.APP_LOREBOOK_MAX_RECURSIVE_PASSES,
        "cognition_max_words": config.APP_COGNITION_MAX_WORDS,
        "retrieval_half_life_turns": config.APP_RETRIEVAL_HALF_LIFE_TURNS,
        "retrieval_candidate_multiplier": config.APP_RETRIEVAL_CANDIDATE_MULTIPLIER,
        "max_tokens": config.LLM_MAX_TOKENS,
        "top_p": config.LLM_TOP_P,
        "presence_penalty": config.LLM_PRESENCE_PENALTY,
        "frequency_penalty": config.LLM_FREQUENCY_PENALTY,
        "repetition_penalty": config.LLM_REPETITION_PENALTY,
        "reasoning_effort": config.LLM_REASONING_EFFORT
    }


@router.put("/utils/settings")
def update_settings(request: SettingsUpdate):
    """动态修改对话与检索配置（内存即时生效，并自动持久化写入 config.yaml）。"""
    updates = request.model_dump(exclude_unset=True)
    if not updates:
        return {"message": "No settings to update", "updated": {}}

    try:
        settings.update_and_persist(updates)
        return {
            "message": "Settings updated and persisted successfully",
            "updated": updates
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update settings: {str(e)}")


@router.post("/utils/tts")
async def text_to_speech(request: TTSRequest, db: Session = Depends(get_db)):
    """
    文字转语音合成接口（云端 MIMO-v2.5-tts API）
    """
    try:
        tts_service = TTSService.get_instance()
        audio_url = await tts_service.generate_speech_async(
            text=request.text,
            voice=request.voice,
            speed=request.speed or 1.0,
            message_id=request.message_id,
            db=db
        )
        return {"audio_url": audio_url}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except (SessionKindConflict, SpeechBindingConflict) as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"语音合成失败: {str(e)}")



@router.get("/utils/dashboard/token-usage")
def get_token_usage_dashboard(
    days: int = 30,
    tz_offset_minutes: int = 0,
    task_type: Optional[str] = None,
    model: Optional[str] = None,
    end_date: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """聚合指定时间窗口与筛选条件下的 Token 消耗与 Prompt Caching 账本数据。"""
    from services.infrastructure.usage_dashboard_service import (
        get_token_usage_dashboard as aggregate_token_usage,
    )

    parsed_end_date: Optional[date] = None
    if isinstance(end_date, str) and end_date.strip():
        try:
            parsed_end_date = date.fromisoformat(end_date.strip())
            if parsed_end_date.isoformat() != end_date.strip():
                raise ValueError("non-canonical date")
        except ValueError as exc:
            raise HTTPException(
                status_code=400, detail="end_date 格式必须为 YYYY-MM-DD"
            ) from exc

    try:
        return aggregate_token_usage(
            db,
            days=days,
            tz_offset_minutes=tz_offset_minutes,
            task_type=task_type,
            model=model,
            end_date=parsed_end_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
