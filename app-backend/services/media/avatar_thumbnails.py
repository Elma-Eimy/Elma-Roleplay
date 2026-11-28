"""按需生成并缓存角色头像与立绘的 WebP 缩略图，不修改受管原图。"""

from __future__ import annotations

import os
from pathlib import Path
import re
import threading
import uuid
import warnings

from PIL import Image, ImageOps

from core.config import settings

THUMB_PRESETS: dict[str, tuple[tuple[int, int], int]] = {
    "sm": ((160, 160), 80),
    "card": ((512, 640), 82),
}
MAX_SOURCE_PIXELS = 25_000_000

_IMMUTABLE_NAME_PATTERNS = (
    re.compile(r"^card_[0-9a-f]{64}\.[a-z0-9]+$", re.I),
    re.compile(r"^portrait_[0-9a-f]{32}\.[a-z0-9]+$", re.I),
    re.compile(r"^charx_[0-9a-f]{32}\.[a-z0-9]+$", re.I),
    re.compile(r"^[0-9a-f]{8}_.+$", re.I),
)

_STRIPE_LOCKS = tuple(threading.Lock() for _ in range(64))
_DECODE_SEMAPHORE = threading.Semaphore(4)


class InvalidThumbnailPresetError(ValueError):
    """请求的缩略图预设不在白名单内。"""


class UnreadableAvatarImageError(ValueError):
    """源图片无法被 Pillow 安全解码为缩略图。"""


def avatar_root() -> Path:
    return Path(settings.STORAGE_UPLOAD_AVATAR_DIR).resolve()


def thumb_root() -> Path:
    # 独立于 avatars/ 存放，避免污染受管原图目录或干扰目录遍历。
    return (avatar_root().parent / "avatar_thumbs").resolve()


def is_safe_filename(filename: str) -> bool:
    if not isinstance(filename, str) or not filename:
        return False
    if filename in (".", "..") or "\x00" in filename:
        return False
    if "/" in filename or "\\" in filename:
        return False
    return Path(filename).name == filename


def is_immutable_avatar_name(filename: str) -> bool:
    if not is_safe_filename(filename):
        return False
    return any(pattern.fullmatch(filename) for pattern in _IMMUTABLE_NAME_PATTERNS)


def cache_control_for_avatar(filename: str) -> str:
    if is_immutable_avatar_name(filename):
        return "public, max-age=31536000, immutable"
    return "public, max-age=3600"


def resolve_source_avatar(filename: str) -> Path:
    if not is_safe_filename(filename):
        raise FileNotFoundError("Avatar file not found")
    root = avatar_root()
    raw = root / filename
    if raw.is_symlink():
        # 仍检查最终 resolve 结果不得越出受管原图根目录。
        pass
    candidate = raw.resolve()
    if candidate.parent != root or not candidate.is_file():
        raise FileNotFoundError("Avatar file not found")
    return candidate


def thumbnail_path(preset: str, filename: str) -> Path:
    if preset not in THUMB_PRESETS:
        raise InvalidThumbnailPresetError(f"Unsupported thumbnail preset: {preset}")
    if not is_safe_filename(filename):
        raise FileNotFoundError("Avatar file not found")
    base = thumb_root()
    preset_dir = base / preset
    if preset_dir.is_symlink():
        raise FileNotFoundError("Avatar file not found")
    target = preset_dir / f"{filename}.webp"
    if target.is_symlink():
        raise FileNotFoundError("Avatar file not found")
    target.relative_to(base)
    return target


def _lock_for(preset: str, filename: str) -> threading.Lock:
    index = sum((idx + 1) * ord(ch) for idx, ch in enumerate(f"{preset}:{filename}")) % len(_STRIPE_LOCKS)
    return _STRIPE_LOCKS[index]


def _is_fresh(target: Path, source: Path) -> bool:
    try:
        if not target.is_file():
            return False
        target_stat = target.stat()
        source_stat = source.stat()
    except OSError:
        return False
    return target_stat.st_size > 0 and target_stat.st_mtime_ns >= source_stat.st_mtime_ns


def _has_alpha(image: Image.Image) -> bool:
    return image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info)


def _render_webp(source: Path, target: Path, max_size: tuple[int, int], quality: int) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.parent.resolve() != (thumb_root() / target.parent.name).resolve():
        raise FileNotFoundError("Avatar file not found")
    temp_path = target.parent / f".{target.name}.{uuid.uuid4().hex}.tmp"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(source) as image:
                if image.width * image.height > MAX_SOURCE_PIXELS:
                    raise UnreadableAvatarImageError("图片像素超过缩略图处理上限")
                frames = getattr(image, "n_frames", 1)
                if frames > 1:
                    image.seek(1 if image.info.get("default_image") else 0)
                with ImageOps.exif_transpose(image) as oriented:
                    converted = oriented.convert("RGBA" if _has_alpha(oriented) else "RGB")
                    try:
                        converted.thumbnail(max_size, Image.Resampling.LANCZOS)
                        with open(temp_path, "wb") as handle:
                            converted.save(handle, format="WEBP", quality=quality, method=4)
                            handle.flush()
                    finally:
                        if converted is not oriented:
                            converted.close()
        os.replace(temp_path, target)
    except UnreadableAvatarImageError:
        temp_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        temp_path.unlink(missing_ok=True)
        raise UnreadableAvatarImageError("无法解码头像图片") from exc


def ensure_thumbnail(preset: str, filename: str) -> Path:
    if preset not in THUMB_PRESETS:
        raise InvalidThumbnailPresetError(f"Unsupported thumbnail preset: {preset}")
    source = resolve_source_avatar(filename)
    target = thumbnail_path(preset, filename)
    if _is_fresh(target, source):
        return target

    max_size, quality = THUMB_PRESETS[preset]
    lock = _lock_for(preset, filename)
    with lock:
        if _is_fresh(target, source):
            return target
        with _DECODE_SEMAPHORE:
            _render_webp(source, target, max_size, quality)
    return target


def delete_avatar_thumbnails(avatar_file: Path) -> int:
    """删除受管原图对应的派生缩略图文件。"""
    filename = avatar_file.name
    if not is_safe_filename(filename):
        return 0
    thumbs_base = (avatar_file.parent.parent / "avatar_thumbs").resolve()
    removed = 0
    for preset in THUMB_PRESETS:
        preset_dir = (thumbs_base / preset).resolve()
        candidate = (preset_dir / f"{filename}.webp").resolve()
        if candidate.parent != preset_dir:
            continue
        if candidate.is_file():
            candidate.unlink(missing_ok=True)
            removed += 1
    return removed
