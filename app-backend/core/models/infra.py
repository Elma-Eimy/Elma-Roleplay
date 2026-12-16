"""事务型发件箱任务状态与任务表模型。"""

from datetime import datetime
import enum
from sqlalchemy import Boolean, Column, Integer, String, Text, DateTime, Enum as SAEnum, Index
from sqlalchemy.sql import func

from core.models.base import Base


# ──────────────────────────────────────────────
# 7. 事务型发件箱任务表 (OutboxJobs)
#    用于确保 SQLite 事务提交与异构存储（ChromaDB/文件系统）变更的最终一致性
# ──────────────────────────────────────────────

class OutboxJobStatus(str, enum.Enum):
    pending    = "pending"
    processing = "processing"
    completed  = "completed"
    failed     = "failed"


class OutboxJob(Base):
    __tablename__ = "outbox_jobs"

    id           = Column(Integer, primary_key=True, index=True)
    task_type    = Column(String(50), nullable=False) # e.g., "upsert_vector", "delete_vector", "delete_audio"
    payload      = Column(Text, nullable=False)       # JSON 序列化的数据负载
    status       = Column(SAEnum(OutboxJobStatus), default=OutboxJobStatus.pending, index=True, nullable=False)
    attempts     = Column(Integer, default=0, nullable=False)
    max_attempts = Column(Integer, default=5, nullable=False)
    last_error   = Column(Text, nullable=True)
    created_at   = Column(DateTime, default=func.now())
    run_after    = Column(DateTime, default=func.now(), index=True, nullable=False) # 用于指数退避调度


# ──────────────────────────────────────────────
# 8. 大模型 Token 与缓存消耗流水表 (LlmUsageLogs)
#    记录每次模型调用的提示词、缓存命中与生成开销；删除故事时不级联清理
# ──────────────────────────────────────────────

class LlmUsageLog(Base):
    __tablename__ = "llm_usage_logs"
    __table_args__ = (
        Index("ix_llm_usage_logs_created_at", "created_at"),
        Index("ix_llm_usage_logs_task_type_created_at", "task_type", "created_at"),
        Index("ix_llm_usage_logs_model_created_at", "model", "created_at"),
        {"sqlite_autoincrement": True},
    )

    id                = Column(Integer, primary_key=True, index=True)
    created_at        = Column(DateTime, nullable=False, default=datetime.utcnow, server_default=func.now())
    task_type         = Column(String(40), nullable=False)
    model             = Column(String(200), nullable=False)
    session_id        = Column(Integer, nullable=True)
    prompt_tokens     = Column(Integer, nullable=False, default=0, server_default="0")
    cached_tokens     = Column(Integer, nullable=False, default=0, server_default="0")
    completion_tokens = Column(Integer, nullable=False, default=0, server_default="0")
    reasoning_tokens  = Column(Integer, nullable=False, default=0, server_default="0")
    total_tokens      = Column(Integer, nullable=False, default=0, server_default="0")
    latency_ms        = Column(Integer, nullable=True)
    is_stream         = Column(Boolean, nullable=False, default=False, server_default="0")
    usage_source      = Column(String(20), nullable=False, default="reported", server_default="reported")
