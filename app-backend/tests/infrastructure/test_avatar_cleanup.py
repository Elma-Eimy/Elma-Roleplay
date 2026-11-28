from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.infrastructure import outbox_worker


class AvatarCleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.avatar_root = Path(self.temp_dir.name) / "avatars"
        self.avatar_root.mkdir()
        self.root_patch = patch.object(
            outbox_worker.settings,
            "STORAGE_UPLOAD_AVATAR_DIR",
            str(self.avatar_root),
        )
        self.root_patch.start()

    def tearDown(self):
        self.root_patch.stop()
        self.temp_dir.cleanup()

    def test_delete_avatar_removes_unreferenced_managed_file(self):
        avatar = self.avatar_root / "character.png"
        avatar.write_bytes(b"png")
        sm_thumb = Path(self.temp_dir.name) / "avatar_thumbs" / "sm" / "character.png.webp"
        card_thumb = Path(self.temp_dir.name) / "avatar_thumbs" / "card" / "character.png.webp"
        sm_thumb.parent.mkdir(parents=True, exist_ok=True)
        card_thumb.parent.mkdir(parents=True, exist_ok=True)
        sm_thumb.write_bytes(b"webp-sm")
        card_thumb.write_bytes(b"webp-card")

        with patch.object(
            outbox_worker,
            "_avatar_is_still_referenced",
            return_value=False,
        ):
            outbox_worker.handle_delete_avatar(
                json.dumps({"file_path": str(avatar)})
            )

        self.assertFalse(avatar.exists())
        self.assertFalse(sm_thumb.exists())
        self.assertFalse(card_thumb.exists())

    def test_delete_avatar_keeps_file_still_referenced(self):
        avatar = self.avatar_root / "shared.png"
        avatar.write_bytes(b"png")
        sm_thumb = Path(self.temp_dir.name) / "avatar_thumbs" / "sm" / "shared.png.webp"
        sm_thumb.parent.mkdir(parents=True, exist_ok=True)
        sm_thumb.write_bytes(b"webp-sm")

        with patch.object(
            outbox_worker,
            "_avatar_is_still_referenced",
            return_value=True,
        ):
            outbox_worker.handle_delete_avatar(
                json.dumps({"file_path": str(avatar)})
            )

        self.assertTrue(avatar.exists())
        self.assertTrue(sm_thumb.exists())

    def test_delete_avatar_refuses_path_outside_managed_root(self):
        outside = Path(self.temp_dir.name) / "outside.png"
        outside.write_bytes(b"png")

        with patch.object(
            outbox_worker,
            "_avatar_is_still_referenced",
        ) as reference_check:
            outbox_worker.handle_delete_avatar(
                json.dumps({"file_path": str(outside)})
            )

        self.assertTrue(outside.exists())
        reference_check.assert_not_called()

    def test_delete_avatar_is_idempotent_when_file_is_missing(self):
        missing = self.avatar_root / "missing.png"
        orphan_thumb = Path(self.temp_dir.name) / "avatar_thumbs" / "card" / "missing.png.webp"
        orphan_thumb.parent.mkdir(parents=True, exist_ok=True)
        orphan_thumb.write_bytes(b"webp-orphan")

        with patch.object(
            outbox_worker,
            "_avatar_is_still_referenced",
            return_value=False,
        ):
            outbox_worker.handle_delete_avatar(
                json.dumps({"file_path": str(missing)})
            )

        self.assertFalse(orphan_thumb.exists())


if __name__ == "__main__":
    unittest.main()
