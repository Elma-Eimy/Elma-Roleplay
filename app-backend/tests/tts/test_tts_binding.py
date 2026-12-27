"""真实 SQLite 会话交错写入，合成与预处理均使用离线替身。"""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.models import Base, ChatMessage, MessageRole, OutboxJob, Session
from routers.utils import text_to_speech
from schemas import TTSRequest
from services import tts_service
from services.conversation.message_service import update_message


class SpeechBindingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        engine = create_engine(f"sqlite:///{self.root / 'tts.db'}")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(bind=engine, autoflush=False)
        self.service = tts_service.TTSService()
        for p in (
            patch.multiple(tts_service.settings, TTS_ENABLED=True, TTS_CACHE_DIR=tmp.name,
                           MIMO_API_KEY="fixture", TTS_DEFAULT_VOICE="fixture"),
            patch.object(self.service, "preprocess_roleplay_text_llm", new=AsyncMock(return_value="台词")),
            patch.object(self.service, "preprocess_roleplay_text_llm_sync", return_value="台词"),
            patch.object(tts_service.httpx, "AsyncClient"),
            patch.object(self.service, "_get_client"),
            patch.object(tts_service.threading, "Thread"),
        ):
            p.start()
            self.addCleanup(p.stop)

    def message(self):
        with self.sessions() as db:
            obj = ChatMessage(session=Session(title="单聊"), role=MessageRole.assistant, content="旧正文")
            db.add(obj)
            db.commit()
            return obj.id

    def synthesize(self, db, mid, audio=b"new-audio"):
        with patch.object(tts_service, "request_speech_sync", return_value=audio):
            return self.service.generate_speech_sync("", message_id=mid, db=db)

    def test_edit_during_synthesis_rejects_stale_audio_and_preserves_new_binding(self):
        for mode in ("async", "sync"):
            for regenerate in (False, True):
                with self.subTest(mode=mode, regenerate=regenerate), self.sessions() as db:
                    mid = self.message()
                    new_url = None

                    def respond(*args, **kwargs):
                        nonlocal new_url
                        with self.sessions() as editor:
                            update_message(mid, "新正文", editor)
                            if regenerate:
                                new_url = self.synthesize(editor, mid)
                        return b"stale-audio"

                    if mode == "async":
                        with patch.object(tts_service, "request_speech_async", new=AsyncMock(side_effect=respond)), \
                             patch.object(tts_service.TTSService, "get_instance", return_value=self.service), \
                             self.assertRaises(HTTPException) as error:
                            asyncio.run(text_to_speech(TTSRequest(text="", message_id=mid), db))
                        self.assertEqual(409, error.exception.status_code)
                    else:
                        with patch.object(tts_service, "request_speech_sync", side_effect=respond), \
                             self.assertRaises(tts_service.SpeechBindingConflict):
                            self.service.generate_speech_sync("", message_id=mid, db=db)
                    self.assertFalse(db.in_transaction())
                    message = db.get(ChatMessage, mid)
                    self.assertEqual(("新正文", new_url), (message.content, message.audio_path))
                    files = list(self.root.glob(f"msg_{mid}_*.mp3"))
                    self.assertEqual([b"new-audio"] if regenerate else [], [p.read_bytes() for p in files])
                    if regenerate:
                        self.assertEqual(Path(new_url).name, files[0].name)

    def test_edit_clears_binding_that_arrived_after_read_and_old_cleanup_cannot_delete_replacement(self):
        mid = self.message()
        with self.sessions() as editor, self.sessions() as writer:
            stale = editor.get(ChatMessage, mid)
            self.assertIsNone(stale.audio_path)
            old = self.synthesize(writer, mid, b"old-audio")
            update_message(mid, "新正文", editor)
            self.assertIsNone(stale.audio_path)
            job = editor.query(OutboxJob).filter_by(task_type="delete_audio").one()
            self.assertEqual([old], json.loads(job.payload)["file_paths"])
            new = self.synthesize(editor, mid)
            self.assertNotEqual(old, new)
            self.assertEqual(new, stale.audio_path)
            with patch.object(tts_service, "request_speech_async") as provider:
                self.assertEqual(new, asyncio.run(self.service.generate_speech_async("", message_id=mid, db=editor)))
                provider.assert_not_called()
            self.assertEqual(b"new-audio", (self.root / Path(new).name).read_bytes())

    def test_changed_binding_is_detected_even_if_the_original_orm_instance_is_refreshed(self):
        mid = self.message()
        with self.sessions() as db, self.sessions() as writer:
            prepared = self.service._prepare_speech("", "slow", 1, mid, db)
            current = self.synthesize(writer, mid)
            db.refresh(prepared.message)
            with self.assertRaises(tts_service.SpeechBindingConflict):
                self.service._save_speech(prepared, b"late", mid, db)
            self.assertEqual(current, db.get(ChatMessage, mid).audio_path)
            self.assertFalse(Path(prepared.cache.filepath).exists())

    def test_deletion_during_synthesis_does_not_publish_a_file(self):
        mid = self.message()
        with self.sessions() as db, self.sessions() as writer:
            prepared = self.service._prepare_speech("", "slow", 1, mid, db)
            writer.delete(writer.get(ChatMessage, mid))
            writer.commit()
            with self.assertRaises(tts_service.SpeechBindingConflict):
                self.service._save_speech(prepared, b"late", mid, db)
            self.assertFalse(db.in_transaction())
            self.assertFalse(Path(prepared.cache.filepath).exists())
