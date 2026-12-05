"""角色蓝图、立绘资源、包导入回执与阅读翻译缓存模型。"""

from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from core.models.base import Base


class CharacterTranslation(Base):
    """供阅读的内容缓存，与角色设定、会话和 Prompt 完全分离。"""
    __tablename__ = "character_translations"
    source_hash = Column(String(64), primary_key=True)
    source = Column(Text, nullable=False)
    translation = Column(Text, nullable=False)
    model = Column(String(200), nullable=False)
    created_at = Column(DateTime, default=func.now(), nullable=False)


# ──────────────────────────────────────────────
# 1. 角色蓝图表 (Character)
#    对接 SillyTavern 角色卡，纯静态设定，永不修改
# ──────────────────────────────────────────────

class Character(Base):
    __tablename__ = "characters"

    id = Column(Integer, primary_key=True, index=True)

    # SillyTavern 角色卡核心字段
    name                      = Column(String(50), nullable=False, index=True)
    description               = Column(Text,   nullable=False)   # 核心人设与外貌
    personality               = Column(Text,   nullable=True)    # 性格特点
    scenario                  = Column(Text,   nullable=True)    # 初始世界观/场景
    first_mes                 = Column(Text,   nullable=False)   # 默认开场白
    mes_example               = Column(Text,   nullable=True)    # Few-Shot 对话示例

    # 高级/系统设定
    creator_notes             = Column(Text,   nullable=True)    # 作者留言
    system_prompt_override    = Column(Text,   nullable=True)    # 覆盖全局 system prompt
    post_history_instructions = Column(Text,   nullable=True)    # 注入在历史末尾的指令
    tags                      = Column(String(255), nullable=True)    # 逗号分隔标签
    extensions                = Column(Text,   nullable=True)    # JSON，存扩展字段
    avatar_path               = Column(String(255), nullable=True)    # 头像路径

    created_at = Column(DateTime, default=func.now())            # 创作时间

    # 关联
    personas = relationship(
        "SessionPersona",
        back_populates="character",
        cascade="all, delete-orphan"
    )
    lorebooks = relationship(
        "Lorebook",
        secondary="character_lorebooks",
        back_populates="characters"
    )


class CharacterPortrait(Base):
    __tablename__ = "character_portraits"
    __table_args__ = {"sqlite_autoincrement": True}

    id = Column(Integer, primary_key=True, index=True)
    character_id = Column(Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(80), nullable=False)
    image_path = Column(String(255), nullable=False)
    source_type = Column(String(100), nullable=True)
    source_name = Column(Text, nullable=True)
    source_uri = Column(Text, nullable=True)
    content_sha256 = Column(String(64), nullable=True)


class CharacterPackageImport(Base):
    __tablename__ = "character_package_imports"

    token = Column(String(32), primary_key=True)
    request_hash = Column(String(64), nullable=False)
    # 回执独立于角色生命周期，删除后不能将旧导入请求误用于新角色。
    character_id = Column(Integer, ForeignKey("characters.id", ondelete="SET NULL"), nullable=True)
    result_json = Column(Text, nullable=False)
