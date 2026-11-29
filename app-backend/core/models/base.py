"""SQLAlchemy ORM 基类与跨领域共享枚举定义。"""

import enum
from sqlalchemy.orm import declarative_base

Base = declarative_base()


# ──────────────────────────────────────────────
# Enum 定义
# ──────────────────────────────────────────────

class MessageRole(str, enum.Enum):
    user      = "user"
    assistant = "assistant"
    system    = "system"


class MemoryType(str, enum.Enum):
    event        = "event"         # 发生了什么事
    emotion      = "emotion"       # 角色的情绪体验
    relationship = "relationship"  # 与用户关系的变化
    fact         = "fact"          # 世界观/客观事实
