"""群聊建库、来源故事与成员快照夹具。"""

import asyncio
import atexit
from dataclasses import replace
from pathlib import Path
import shutil
import tempfile
import threading

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

from core.models import Base, Character, Session, SessionPersona, ChatMessage, MessageRole, MemoryChunk, MemoryType
from services.conversation.group import session_service as service
from services.conversation.group.session_service import GroupSessionDraft, GroupMember

_TEMPLATE_LOCK = threading.Lock()
_TEMPLATE_DIR: tempfile.TemporaryDirectory | None = None
_TEMPLATE_DB: Path | None = None


def _cleanup_template():
    global _TEMPLATE_DIR, _TEMPLATE_DB
    if _TEMPLATE_DIR is not None:
        _TEMPLATE_DIR.cleanup()
        _TEMPLATE_DIR = None
        _TEMPLATE_DB = None


atexit.register(_cleanup_template)


def _get_template_db() -> Path:
    global _TEMPLATE_DIR, _TEMPLATE_DB
    with _TEMPLATE_LOCK:
        if _TEMPLATE_DB is not None and _TEMPLATE_DB.is_file():
            return _TEMPLATE_DB
        _TEMPLATE_DIR = tempfile.TemporaryDirectory(prefix="group-fixture-template-")
        template_path = Path(_TEMPLATE_DIR.name) / "template.db"
        engine = create_engine("sqlite:///" + template_path.as_posix(), connect_args={"check_same_thread": False})
        try:
            @event.listens_for(engine, "connect")
            def foreign_keys(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")

            Base.metadata.create_all(engine)
            sessions = sessionmaker(bind=engine, autoflush=False)
            db = sessions()
            try:
                db.add_all([Character(id=i, name=f"actor{i}", description="fixture", scenario="town", first_mes="hello") for i in (1, 2, 3)])
                db.add(Session(id=10, title="source"))
                db.flush()
                db.add(SessionPersona(id=100, session_id=10, character_id=1, affection_score=37,
                             current_mood="开心", cognition_state="knows user", current_scenario_override="library"))
                db.add_all([ChatMessage(id=1, session_id=10, role=MessageRole.user, content="first"),
                            ChatMessage(id=2, session_id=10, role=MessageRole.assistant, content="confirmed"),
                            ChatMessage(id=3, session_id=10, role=MessageRole.user, content="next"),
                            ChatMessage(id=4, session_id=10, role=MessageRole.assistant, content="latest",
                                        role_state_patch='{"scene":"current room"}')])
                db.flush()
                db.add_all([
                    MemoryChunk(id=1, persona_id=100, content="confirmed fact", memory_type=MemoryType.fact,
                                origin_session_id=10, source_message_id=2, importance_score=0.9),
                    MemoryChunk(id=2, persona_id=100, content="unconfirmed fact", memory_type=MemoryType.fact,
                                origin_session_id=10, source_message_id=4),
                    MemoryChunk(id=3, persona_id=100, content="manual fact", memory_type=MemoryType.fact),
                ])
                db.commit()
            finally:
                db.close()
        finally:
            engine.dispose()
        _TEMPLATE_DB = template_path
        return _TEMPLATE_DB


class GroupSessionFixture:
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        db_path = Path(self.directory.name) / "test.db"
        shutil.copyfile(_get_template_db(), db_path)
        self.engine = create_engine("sqlite:///" + db_path.as_posix(), connect_args={"check_same_thread": False})
        self.addCleanup(self.engine.dispose)

        @event.listens_for(self.engine, "connect")
        def foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

        self.sessions = sessionmaker(bind=self.engine, autoflush=False)
        self.db = self.sessions()
        self.addCleanup(self.db.close)
        self.cards = GroupSessionDraft((GroupMember(1), GroupMember(2)))
        self.imported = replace(self.cards, members=(GroupMember(1, "single_snapshot", 10), GroupMember(2)))

    def create(self, draft=None):
        return asyncio.run(service.create_group_session(draft or self.imported, self.db))

    def snapshot(self):
        return {table: self.db.execute(text('SELECT * FROM "' + table + '" ORDER BY 1')).all()
                for table in Base.metadata.tables}
