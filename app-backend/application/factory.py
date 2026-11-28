"""Compose the HTTP application without starting migrations or workers."""

from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

from services.media.avatar_thumbnails import cache_control_for_avatar


class CachedStaticFiles(StaticFiles):
    """为受管不可变头像静态资源补充长缓存头。"""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        normalized = path.replace("\\", "/").lstrip("/")
        if response.status_code == 200 and normalized.startswith("avatars/"):
            filename = Path(normalized).name
            if filename:
                response.headers.setdefault("Cache-Control", cache_control_for_avatar(filename))
        return response


def create_app() -> FastAPI:
    from core.auth import verify_api_key
    from routers import characters_router, chat_router, lorebooks_router, sessions_router, utils_router
    from routers.assets import router as assets_router
    from routers.audio import router as audio_router
    from routers.group_sessions import router as group_sessions_router
    from application.lifecycle import lifespan
    from application.session_routes import SingleChatRoute, validate_session_routes

    app = FastAPI(title="AI Roleplay Backend", version="2.0", lifespan=lifespan)
    app.router.route_class = SingleChatRoute
    from services.conversation.session_access import SessionKindConflict

    @app.exception_handler(SessionKindConflict)
    async def session_kind_conflict(request, exc):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    from application.charx_upload import CharxUploadMiddleware
    app.add_middleware(CharxUploadMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=".*",
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    assets = Path(__file__).resolve().parents[1] / "assets"
    (assets / "avatars").mkdir(parents=True, exist_ok=True)
    (assets / "avatar_thumbs").mkdir(parents=True, exist_ok=True)
    # 缩略图动态路由需在 StaticFiles 挂载前注册，并保持公开免鉴权访问。
    app.include_router(assets_router)
    app.mount("/assets", CachedStaticFiles(directory=assets), name="assets")
    dependencies = [Depends(verify_api_key)]
    app.include_router(audio_router, dependencies=dependencies)
    app.include_router(utils_router, dependencies=dependencies)
    app.include_router(characters_router, prefix="/characters", tags=["characters"], dependencies=dependencies)
    app.include_router(sessions_router, prefix="/sessions", tags=["sessions"], dependencies=dependencies)
    app.include_router(group_sessions_router, prefix="/group-sessions", tags=["group-sessions"], dependencies=dependencies)
    app.include_router(chat_router, prefix="/chat", tags=["chat"], dependencies=dependencies)
    app.include_router(lorebooks_router, prefix="/lorebooks", tags=["lorebooks"], dependencies=dependencies)
    validate_session_routes(app)
    return app
