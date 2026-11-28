from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from application.factory import create_app
from core.config import settings
from services.media import avatar_thumbnails


def _make_png_bytes(size=(800, 1200), color=(40, 120, 160, 200), mode="RGBA") -> bytes:
    buf = io.BytesIO()
    with Image.new(mode, size, color) as img:
        img.save(buf, format="PNG")
    return buf.getvalue()


def _make_animated_gif_bytes(size=(400, 400)) -> bytes:
    buf = io.BytesIO()
    frames = [
        Image.new("RGB", size, (255, 0, 0)),
        Image.new("RGB", size, (0, 255, 0)),
    ]
    try:
        frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], loop=0)
    finally:
        for frame in frames:
            frame.close()
    return buf.getvalue()


def _make_exif_rotated_jpeg_bytes() -> bytes:
    # 制作 200x100 横图并写入 Orientation=6（顺时针旋转 90 度），转正后应为 100x200 竖图。
    buf = io.BytesIO()
    with Image.new("RGB", (200, 100), (180, 90, 60)) as img:
        exif = img.getexif()
        exif[274] = 6
        img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


class AvatarThumbnailTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.assets_dir = Path(self.temp_dir.name) / "assets"
        self.avatar_root = self.assets_dir / "avatars"
        self.avatar_root.mkdir(parents=True)
        self.root_patch = patch.object(
            avatar_thumbnails.settings,
            "STORAGE_UPLOAD_AVATAR_DIR",
            str(self.avatar_root),
        )
        self.root_patch.start()
        self.original_api_key = settings.ACCESS_API_KEY
        settings.ACCESS_API_KEY = "thumb-test-key"
        self.client = TestClient(create_app())

    def tearDown(self):
        self.client.close()
        settings.ACCESS_API_KEY = self.original_api_key
        self.root_patch.stop()
        self.temp_dir.cleanup()

    def test_public_webp_thumbnail_generations_and_cache_headers(self):
        immutable_name = f"card_{'a' * 64}.png"
        plain_name = "manual.png"
        (self.avatar_root / immutable_name).write_bytes(_make_png_bytes((1000, 1400)))
        (self.avatar_root / plain_name).write_bytes(_make_png_bytes((100, 80)))

        # 无 X-API-Key 也可公开读取缩略图，且按 preset 缩放而不放大原小图。
        sm_res = self.client.get(f"/assets/avatar-thumbs/sm/{immutable_name}")
        self.assertEqual(200, sm_res.status_code)
        self.assertEqual("image/webp", sm_res.headers["content-type"])
        self.assertEqual("public, max-age=31536000, immutable", sm_res.headers["cache-control"])
        with Image.open(io.BytesIO(sm_res.content)) as sm_img:
            self.assertEqual("WEBP", sm_img.format)
            self.assertLessEqual(max(sm_img.size), 160)
            self.assertEqual("RGBA", sm_img.mode)

        card_res = self.client.get(f"/assets/avatar-thumbs/card/{plain_name}")
        self.assertEqual(200, card_res.status_code)
        self.assertEqual("public, max-age=3600", card_res.headers["cache-control"])
        with Image.open(io.BytesIO(card_res.content)) as card_img:
            self.assertEqual((100, 80), card_img.size)

        # 缩略图落在平级 avatar_thumbs 目录，不污染 avatars 原图目录。
        self.assertEqual({immutable_name, plain_name}, {p.name for p in self.avatar_root.iterdir()})
        self.assertTrue((self.assets_dir / "avatar_thumbs" / "sm" / f"{immutable_name}.webp").is_file())

    def test_cached_thumbnail_is_reused_and_rebuilt_when_source_is_newer(self):
        name = "portrait_" + ("b" * 32) + ".png"
        src = self.avatar_root / name
        src.write_bytes(_make_png_bytes((600, 600), (10, 20, 30, 255)))

        first = self.client.get(f"/assets/avatar-thumbs/sm/{name}")
        self.assertEqual(200, first.status_code)
        thumb = self.assets_dir / "avatar_thumbs" / "sm" / f"{name}.webp"
        thumb_mtime = thumb.stat().st_mtime_ns

        second = self.client.get(f"/assets/avatar-thumbs/sm/{name}")
        self.assertEqual(200, second.status_code)
        self.assertEqual(thumb_mtime, thumb.stat().st_mtime_ns)

        # 源图被更新（mtime 更晚）时，应自动重建缩略图。
        src.write_bytes(_make_png_bytes((600, 600), (240, 200, 20, 255)))
        newer_ns = thumb_mtime + 2_000_000_000
        os.utime(src, ns=(newer_ns, newer_ns))
        rebuilt = self.client.get(f"/assets/avatar-thumbs/sm/{name}")
        self.assertEqual(200, rebuilt.status_code)
        self.assertNotEqual(first.content, rebuilt.content)

    def test_animated_gif_and_exif_rotation(self):
        gif_name = "12345678_anim.gif"
        jpg_name = "12345678_photo.jpg"
        (self.avatar_root / gif_name).write_bytes(_make_animated_gif_bytes())
        (self.avatar_root / jpg_name).write_bytes(_make_exif_rotated_jpeg_bytes())

        gif_res = self.client.get(f"/assets/avatar-thumbs/sm/{gif_name}")
        self.assertEqual(200, gif_res.status_code)
        with Image.open(io.BytesIO(gif_res.content)) as gif_thumb:
            self.assertEqual((160, 160), gif_thumb.size)
            self.assertFalse(getattr(gif_thumb, "is_animated", False))

        jpg_res = self.client.get(f"/assets/avatar-thumbs/card/{jpg_name}")
        self.assertEqual(200, jpg_res.status_code)
        with Image.open(io.BytesIO(jpg_res.content)) as jpg_thumb:
            self.assertEqual((100, 200), jpg_thumb.size)

    def test_concurrent_generation_produces_valid_webp(self):
        name = "87654321_concurrent.png"
        (self.avatar_root / name).write_bytes(_make_png_bytes((900, 900)))

        def fetch():
            res = self.client.get(f"/assets/avatar-thumbs/card/{name}")
            return res.status_code, res.content

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda _: fetch(), range(6)))

        for status, body in results:
            self.assertEqual(200, status)
            with Image.open(io.BytesIO(body)) as img:
                self.assertEqual((512, 512), img.size)

    def test_rejects_invalid_preset_traversal_missing_and_corrupt_files(self):
        (self.avatar_root / "broken.png").write_bytes(b"not-an-image")
        outside = Path(self.temp_dir.name) / "secret.png"
        outside.write_bytes(_make_png_bytes((120, 120)))

        self.assertEqual(404, self.client.get("/assets/avatar-thumbs/xl/broken.png").status_code)
        self.assertEqual(404, self.client.get("/assets/avatar-thumbs/sm/missing.png").status_code)
        self.assertEqual(404, self.client.get("/assets/avatar-thumbs/sm/..%2Fsecret.png").status_code)
        self.assertEqual(422, self.client.get("/assets/avatar-thumbs/sm/broken.png").status_code)

        # 确认符号链接越界也会被拒绝。
        symlink_path = self.avatar_root / "link.png"
        try:
            symlink_path.symlink_to(outside)
        except OSError:
            pass
        else:
            self.assertEqual(404, self.client.get("/assets/avatar-thumbs/sm/link.png").status_code)

    def test_static_avatars_mount_applies_tiered_cache_control(self):
        # StaticFiles 绑定到 app-backend/assets，写一个临时文件测完即删。
        backend_avatars = Path(__file__).resolve().parents[2] / "assets" / "avatars"
        immutable = backend_avatars / f"portrait_{'c' * 32}.png"
        plain = backend_avatars / "test_plain_cache.png"
        immutable.write_bytes(_make_png_bytes((64, 64)))
        plain.write_bytes(_make_png_bytes((64, 64)))
        try:
            res_imm = self.client.get(f"/assets/avatars/{immutable.name}")
            self.assertEqual(200, res_imm.status_code)
            self.assertEqual("public, max-age=31536000, immutable", res_imm.headers.get("cache-control"))

            res_plain = self.client.get(f"/assets/avatars/{plain.name}")
            self.assertEqual(200, res_plain.status_code)
            self.assertEqual("public, max-age=3600", res_plain.headers.get("cache-control"))
        finally:
            immutable.unlink(missing_ok=True)
            plain.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
