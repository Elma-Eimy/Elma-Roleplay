"""记忆提纯队列、进行中事件、语义记忆片、记忆整理与知识图谱模型。"""

from sqlalchemy import (
    Column, Integer, String, Text, Float, Boolean,
    ForeignKey, DateTime, Enum as SAEnum, Index, text
)
from sqlalchemy.orm import relationship, backref
from sqlalchemy.sql import func

from core.models.base import Base, MemoryType


# ──────────────────────────────────────────────
# 4. 记忆片段表 (MemoryChunk)
#    RAG 的基础数据层。每条记录在 ChromaDB 中有一个对应的 document。
#
#    关联规则：
#      persona_id        → 该记忆"属于"哪个 Persona（用于 ChromaDB collection 路由）
#      origin_session_id → 该记忆"产生于"哪个 Session（跨会话后不变，用于溯源展示）
#      source_start_message_id / source_message_id → 来源消息范围（起点 / 终点）
#
#    ChromaDB 关联：
#      collection_name = f"persona_{persona_id}"
#      document_id     = f"mem_{id}"（同步存入 chroma_doc_id 字段）
# ──────────────────────────────────────────────

class MemoryExtractionJob(Base):
    """已提取候选及其重试状态，与长期记忆分开持久化。"""
    __tablename__ = "memory_extraction_jobs"
    __table_args__ = (Index("uq_memory_job_processing_persona", "persona_id", unique=True,
                           sqlite_where=text("status = 'processing'")), {"sqlite_autoincrement": True})

    id = Column(Integer, primary_key=True)
    persona_id = Column(Integer, ForeignKey("session_personas.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(20), nullable=False, default="candidates")
    dedupe_key = Column(String(80), nullable=True, unique=True)
    status = Column(String(20), nullable=False, default="pending", server_default="pending", index=True)
    payload_json = Column(Text, nullable=False)
    attempts = Column(Integer, nullable=False, default=0, server_default="0")
    run_after = Column(DateTime, nullable=False, default=func.now(), server_default=func.now())
    lease_until = Column(DateTime, nullable=True)
    lease_token = Column(String(40), nullable=True)
    last_error_code = Column(String(80), nullable=True)
    written_count = Column(Integer, nullable=False, default=0, server_default="0")
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=func.now(), server_default=func.now())
    persona = relationship("SessionPersona", backref=backref("extraction_jobs", cascade="all, delete-orphan"))


class MemoryEventBuffer(Base):
    """仅属于本故事的进行中事件；来源指纹与图谱候选随摘要保存。"""
    __tablename__ = "memory_event_buffers"
    __table_args__ = {"sqlite_autoincrement": True}

    id = Column(Integer, primary_key=True)
    persona_id = Column(Integer, ForeignKey("session_personas.id", ondelete="CASCADE"), nullable=False, index=True)
    payload_json = Column(Text, nullable=False)
    age_batches = Column(Integer, nullable=False, default=1, server_default="1")
    status = Column(String(20), nullable=False, default="open", server_default="open", index=True)
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime, nullable=False, default=func.now())
    persona = relationship("SessionPersona", backref=backref("event_buffers", cascade="all, delete-orphan"))


class MemoryChunk(Base):
    __tablename__ = "memory_chunks"

    id         = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("memory_event_buffers.id", ondelete="SET NULL"), nullable=True, index=True)
    persona_id = Column(
        Integer,
        ForeignKey("session_personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # 记忆产生于哪个 Session（继承到新 Session 后此字段保持原值，用于显示记忆来源）
    origin_session_id = Column(
        Integer,
        ForeignKey("sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    # 可追溯到哪条原始消息
    source_start_message_id = Column(
        Integer,
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True
    )

    # 兼容旧数据：source_message_id 继续表示来源范围的结束消息
    source_message_id = Column(
        Integer,
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True
    )

    # 非外键的来源上界：消息删除后仍用于分支隔离，不能将来源丢失当成手动无来源。
    source_message_id_bound = Column(
        Integer, nullable=True,
        default=lambda context: context.get_current_parameters().get("source_message_id"),
    )

    # 可选的直接前一版本。它只表达“当前这条记忆替代哪一条”，不把旧记忆
    # 全局标记为失效；是否隐藏旧记忆由当前 Persona 继承链动态解析，保证兄弟
    # 分支互不污染。
    supersedes_id = Column(
        Integer,
        ForeignKey("memory_chunks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # 整理产物与原卡分开保存；可见性由当前故事的整理快照决定。
    consolidation_id = Column(Integer, ForeignKey("memory_consolidations.id", ondelete="CASCADE"), nullable=True, index=True)

    content          = Column(Text,              nullable=False)           # 记忆的自然语言描述
    memory_type      = Column(SAEnum(MemoryType), nullable=False)
    # 故事内时间语义，不按服务器日期推断计划是否兑现；旧卡保持 unknown。
    temporal_status = Column(String(20), nullable=False, default="unknown", server_default="unknown")
    temporal_note = Column(String(120), nullable=True)
    source_evidence_json = Column(Text, nullable=True)
    importance_score = Column(Float,             default=0.5)             # 0.0~1.0，检索过滤用

    # ChromaDB 的 document_id，格式固定为 f"mem_{id}"，写入后不再修改
    chroma_doc_id = Column(String(50), nullable=True, unique=True)

    created_at = Column(DateTime, default=func.now())

    __table_args__ = (
        Index(
            "ix_memory_chunks_persona_created_id",
            persona_id,
            created_at.desc(),
            id.desc(),
        ),
    )

    # 关联
    persona        = relationship("SessionPersona", back_populates="memories")
    source_start_message = relationship(
        "ChatMessage",
        back_populates="memory_chunks_started",
        foreign_keys=[source_start_message_id],
    )
    source_message = relationship(
        "ChatMessage",
        back_populates="memory_chunks",
        foreign_keys=[source_message_id],
    )
    supersedes = relationship(
        "MemoryChunk",
        remote_side=[id],
        foreign_keys=[supersedes_id],
        backref="replacement_memories",
    )


# ──────────────────────────────────────────────
# 4.5 可撤销的记忆整理
# ──────────────────────────────────────────────

class MemoryConsolidation(Base):
    __tablename__ = "memory_consolidations"

    id = Column(Integer, primary_key=True)
    persona_id = Column(Integer, ForeignKey("session_personas.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="preview")
    # 保存模型建议和来源快照；应用时重新校验，不接受客户端提供的新正文。
    preview_json = Column(Text, nullable=False)
    selected_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=func.now(), nullable=False)


class MemoryConsolidationSource(Base):
    __tablename__ = "memory_consolidation_sources"

    summary_id = Column(Integer, ForeignKey("memory_chunks.id", ondelete="CASCADE"), primary_key=True)
    source_id = Column(Integer, ForeignKey("memory_chunks.id", ondelete="CASCADE"), primary_key=True, index=True)


class MemoryConsolidationScope(Base):
    __tablename__ = "memory_consolidation_scopes"

    persona_id = Column(Integer, ForeignKey("session_personas.id", ondelete="CASCADE"), primary_key=True)
    consolidation_id = Column(Integer, ForeignKey("memory_consolidations.id", ondelete="CASCADE"), primary_key=True, index=True)


class MemoryConsolidationScan(Base):
    """仅记录本故事原卡成功送检时的版本，与整理应用状态独立。"""
    __tablename__ = "memory_consolidation_scans"

    persona_id = Column(Integer, ForeignKey("session_personas.id", ondelete="CASCADE"), primary_key=True)
    memory_id = Column(Integer, ForeignKey("memory_chunks.id", ondelete="CASCADE"), primary_key=True, index=True)
    fingerprint = Column(String(64), nullable=False)
    checked_at = Column(DateTime, default=func.now(), nullable=False)


# ──────────────────────────────────────────────
# 4.6 知识图谱表 (Graph RAG)
# ──────────────────────────────────────────────

class GraphEntity(Base):
    __tablename__ = "graph_entities"

    id         = Column(Integer, primary_key=True, index=True)
    persona_id = Column(
        Integer,
        ForeignKey("session_personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    name        = Column(String(100), nullable=False, index=True)
    aliases     = Column(Text, nullable=True)  # JSON 列表，存储显式的昵称/缩写
    entity_type = Column(String(50), nullable=False)  # 实体类型：如 "person"(人物)、"place"(地点)、"object"(物品)、"event"(事件)、"concept"(概念)
    description = Column(Text, nullable=True)
    # 追加式事实版本；无来源的历史行保留存储，但不参与召回。
    source_start_message_id = Column(Integer, nullable=True)
    source_message_id_bound = Column(Integer, nullable=True)
    evidence_json = Column(Text, nullable=True)
    is_stub = Column(Boolean, nullable=False, default=False, server_default="0")
    created_at  = Column(DateTime, default=func.now())
    __table_args__ = (Index("ix_graph_entities_persona_source", persona_id, source_message_id_bound),)


class GraphRelation(Base):
    __tablename__ = "graph_relations"

    id         = Column(Integer, primary_key=True, index=True)
    persona_id = Column(
        Integer,
        ForeignKey("session_personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    source_id = Column(
        Integer,
        ForeignKey("graph_entities.id", ondelete="CASCADE"),
        nullable=False
    )
    target_id = Column(
        Integer,
        ForeignKey("graph_entities.id", ondelete="CASCADE"),
        nullable=False
    )
    relation_type = Column(String(50), nullable=False)
    description   = Column(Text, nullable=True)
    importance    = Column(Float, default=0.5)
    source_start_message_id = Column(Integer, nullable=True)
    source_message_id_bound = Column(Integer, nullable=True)
    evidence_json = Column(Text, nullable=True)
    created_at    = Column(DateTime, default=func.now())
    __table_args__ = (Index("ix_graph_relations_persona_source", persona_id, source_message_id_bound),)
