"""会话容器、上下文检查点、子人格与聊天消息模型。"""

from sqlalchemy import (
    Column, JSON, Integer, String, Text, Boolean,
    ForeignKey, DateTime, Enum as SAEnum, Index, CheckConstraint, UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from core.models.base import Base, MessageRole


# ──────────────────────────────────────────────
# 2. 会话表 (Session)
#    时间线容器。parent_session_id 记录"从哪条线继承而来"
# ──────────────────────────────────────────────

class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (CheckConstraint("kind IN ('single', 'group')", name="ck_sessions_kind"),
                      CheckConstraint("group_pacing IN ('concise', 'balanced', 'lively')", name="ck_sessions_group_pacing"),
                      Index("uq_sessions_id_kind", "id", "kind", unique=True),
                      {"sqlite_autoincrement": True})

    id                = Column(Integer, primary_key=True, index=True)
    kind = Column(String(10), nullable=False, default="single", server_default="single")
    group_revision = Column(Integer, CheckConstraint("group_revision >= 0", name="ck_group_revision"),
                            nullable=False, default=0, server_default="0")
    group_pacing = Column(String(20), nullable=False, default="balanced", server_default="balanced")
    shared_setting = Column(Text, nullable=True)
    user_nickname = Column(String(50), nullable=True)
    parent_session_id = Column(
        Integer,
        ForeignKey("sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    # 创建分支时所选择的父会话消息。父历史注入必须严格限制在该消息之前，
    # 避免父会话后续产生的内容泄漏到已经分叉的子时间线。
    # 旧数据无法可靠反推分叉点，因此允许为 NULL，并在上下文组装时安全降级为
    # 不注入额外父历史。
    fork_message_id = Column(
        Integer,
        ForeignKey(
            "chat_messages.id",
            name="fk_sessions_fork_message_id_chat_messages",
            ondelete="SET NULL",
            use_alter=True,
        ),
        nullable=True,
        index=True,
    )

    title      = Column(String(50), default="New Story")
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    # 关联
    personas = relationship(
        "SessionPersona",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="SessionPersona.member_slot",
    )

    @property
    def persona(self):
        """兼容单聊读取；群聊必须显式选择成员。"""
        if self.kind not in (None, "single"):
            return None
        return next((item for item in self.personas if item.member_slot in (None, 0)), None)

    messages = relationship(
        "ChatMessage",
        back_populates="session",
        foreign_keys="ChatMessage.session_id",
        cascade="all, delete-orphan",
        order_by="ChatMessage.id"  # 重构改进：使用主键排序，彻底防范 SQLite 并发插入微秒级排序错乱
    )
    children_sessions = relationship(
        "Session",
        backref="parent_session",
        remote_side=[id]
    )
    context_checkpoints = relationship(
        "ContextCheckpoint", cascade="all, delete-orphan", back_populates="session",
    )


class ContextCheckpoint(Base):
    """会话前缀的压缩版本；来源摘要用于拒绝已修改或删除的历史。"""
    __tablename__ = "context_checkpoints"
    __table_args__ = (
        UniqueConstraint("session_id", "source_count", "source_hash", name="uq_context_checkpoint_source"),
        CheckConstraint("source_count > 0", name="ck_context_checkpoint_count"),
    )

    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    source_count = Column(Integer, nullable=False)
    source_hash = Column(String(64), nullable=False)
    source_message_id = Column(Integer, nullable=True)
    summary = Column(Text, nullable=False)
    model = Column(String(200), nullable=False)
    created_at = Column(DateTime, nullable=False, default=func.now())
    session = relationship("Session", back_populates="context_checkpoints")


# ──────────────────────────────────────────────
# 3. 子人格/动态状态表 (SessionPersona)
#    单聊拥有 slot 0；群聊成员使用 slot >= 1（活跃成员 2–5 名）。
#
#    parent_persona_id 构成继承链：
#      session1.persona(id=1)
#        └── session2.persona(id=2, parent_persona_id=1)
#              └── session3.persona(id=3, parent_persona_id=2)
#
#    RAG 检索时沿链向上取所有祖先的 MemoryChunk，
#    实现跨会话的记忆透传。
# ──────────────────────────────────────────────

class SessionPersona(Base):
    __tablename__ = "session_personas"
    __table_args__ = (
        UniqueConstraint("session_id", "member_slot", name="uq_personas_session_slot"),
        UniqueConstraint("session_id", "character_id", name="uq_personas_session_character"),
        CheckConstraint("member_slot >= 0", name="ck_personas_member_slot"),
        CheckConstraint(
            "member_slot > 0 OR (is_muted = 0 AND left_at IS NULL)",
            name="ck_personas_single_active",
        ),
        Index("uq_personas_session_id_id", "session_id", "id", unique=True),
    )

    id           = Column(Integer, primary_key=True, index=True)
    member_slot = Column(Integer, nullable=False, default=0, server_default="0")
    is_muted    = Column(Boolean, nullable=False, default=False, server_default="0")
    left_at     = Column(DateTime, nullable=True)
    session_id   = Column(
        Integer,
        ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False
    )
    character_id = Column(
        Integer,
        ForeignKey("characters.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # 继承链：指向上一代 Persona（NULL 表示从角色蓝图全新创建）
    parent_persona_id = Column(
        Integer,
        ForeignKey("session_personas.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    # ── 动态运行状态 ──

    # 好感度（继承时复制父值作为初始值，之后在本会话中独立累积）
    affection_score = Column(Integer, default=0)

    # 大模型定期提炼写入的角色认知摘要。
    # 职责：描述"角色此刻对自己/世界/用户的整体认知"，直接组装进 System Prompt。
    # 区别于 MemoryChunk：这是宏观认知总结，MemoryChunk 是可检索的具体事件记录。
    cognition_state = Column(Text, nullable=True)

    # 场景覆盖（覆盖 Character.scenario，例如角色从"学校"走到"医院"）
    current_scenario_override = Column(Text,   nullable=True)

    # 当前心情标签，如 "开心" / "恐惧" / "平静"
    current_mood = Column(String(50), nullable=True)

    # 分支创建时的独立状态快照；之后沿本地有效消息增量重放。
    role_state_base = Column(Text, nullable=True)
    # 分支冻结继承摘要与未压缩原文，不再依赖祖先后续修改。
    context_base = Column(Text, nullable=True)
    # 0 表示沿用头像；消息上的 NULL 表示该节点没有修改选择。
    portrait_base = Column(Integer, nullable=False, default=0, server_default="0")

    # ── 进度追踪指针 ──

    # 记忆提纯进度：上一次 summarize_and_store_memory 处理到的最后一条消息 ID
    # NULL 表示该 Persona 从未进行过记忆提纯
    last_summarized_msg_id = Column(
        Integer,
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True
    )

    # 认知更新进度：上一次 update_cognition_state 处理到的最后一条消息 ID
    # NULL 表示该 Persona 从未进行过认知更新
    last_cognition_update_msg_id = Column(
        Integer,
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True
    )

    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    # 关联
    session   = relationship("Session",   back_populates="personas")
    character = relationship("Character", back_populates="personas")
    memories  = relationship(
        "MemoryChunk",
        back_populates="persona",
        cascade="all, delete-orphan",
        order_by="MemoryChunk.created_at"
    )
    group_origin = relationship("GroupPersonaOrigin", back_populates="persona", uselist=False,
                                cascade="all, delete-orphan")
    inherited_memory_snapshots = relationship("GroupInheritedMemorySnapshot", back_populates="persona",
                                              cascade="all, delete-orphan")
    children_personas = relationship(
        "SessionPersona",
        backref="parent_persona",
        remote_side=[id]
    )


# ──────────────────────────────────────────────
# 5. 消息表 (ChatMessage)
#    每条聊天记录，是生成 MemoryChunk 的原材料。
# ──────────────────────────────────────────────

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id         = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer,
        ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    role    = Column(SAEnum(MessageRole), nullable=False)
    content = Column(Text, nullable=False)
    reasoning_content = Column(Text, nullable=True)  # AI 深度思考的过程文本

    # 消息级微状态（溯源用，不参与 RAG）
    emotion_tag      = Column(String(50),  nullable=True)  # 发出本条消息时角色的情绪标签
    affection_change = Column(Integer, nullable=True)  # 本条消息带来的好感度变动量（正/负）
    turn_status = Column(JSON(none_as_null=True), nullable=True)  # 用户消息记录生成前好感度和心情
    role_state_patch = Column(Text, nullable=True)  # 本轮 LLM 状态增量
    role_state_manual = Column(Text, nullable=True)  # 此剧情节点之后的手动校正
    portrait_selection = Column(Integer, nullable=True)
    audio_path       = Column(String(255), nullable=True)  # 该条消息的 TTS 音频文件本地相对路径/URL

    # Swipe 候选回复支持
    parent_id  = Column(Integer, ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=True, index=True)
    is_active  = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime, default=func.now())

    __table_args__ = (
        Index(
            "ix_chat_messages_session_active_created_id",
            session_id,
            is_active,
            created_at.desc(),
            id.desc(),
        ),
    )

    # 关联
    session       = relationship(
        "Session",
        back_populates="messages",
        foreign_keys=[session_id],
    )
    memory_chunks = relationship(
        "MemoryChunk",
        back_populates="source_message",
        foreign_keys="MemoryChunk.source_message_id",
    )
    memory_chunks_started = relationship(
        "MemoryChunk",
        back_populates="source_start_message",
        foreign_keys="MemoryChunk.source_start_message_id",
    )
