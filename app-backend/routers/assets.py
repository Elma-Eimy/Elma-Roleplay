"""Public avatar thumbnail endpoints."""

from fastapi import HTTPException
from fastapi.responses import FileResponse

from application.session_routes import SessionAPIRouter
from services.media.avatar_thumbnails import (
    InvalidThumbnailPresetError,
    UnreadableAvatarImageError,
    cache_control_for_avatar,
    ensure_thumbnail,
)

router = SessionAPIRouter()


@router.get("/assets/avatar-thumbs/{preset}/{filename}")
def get_avatar_thumbnail(preset: str, filename: str):
    """按需生成并返回公开 WebP 缩略图。"""
    try:
        thumb_path = ensure_thumbnail(preset, filename)
    except (InvalidThumbnailPresetError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Avatar thumbnail not found") from exc
    except UnreadableAvatarImageError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return FileResponse(
        thumb_path,
        media_type="image/webp",
        headers={"Cache-Control": cache_control_for_avatar(filename)},
    )
