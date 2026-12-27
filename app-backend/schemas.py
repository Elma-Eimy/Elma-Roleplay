from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional, Literal
from uuid import UUID

# sqlite3 不能绑定超过有符号 64 位范围的 Python 整数。
SQLITE_INT_MAX = (1 << 63) - 1

class RoleStateUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    expected_revision: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    patch: dict

    @field_validator("patch")
    @classmethod
    def valid_state_patch(cls, value):
        from services.conversation.role_state_schema import validate_patch
        return validate_patch(value, manual=True)


class PortraitSelectionUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    portrait_id: Optional[int] = Field(default=None, gt=0)
    expected_revision: str = Field(min_length=64, max_length=64)


class PortraitNameUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class CharxImportRequest(BaseModel):
    model_config = {"extra": "forbid"}
    operation: Optional[Literal["create_character", "append_assets", "update_character"]] = None
    skip_duplicates: bool = True
    character_id: Optional[int] = Field(default=None, gt=0)
    name: Optional[str] = Field(default=None, min_length=1, max_length=50)
    portrait_indices: list[int] = Field(default_factory=list, max_length=300)
    avatar_index: Optional[int] = Field(default=None, ge=0)
    greeting_index: Optional[int] = Field(default=None, ge=0)
    card_mode: Optional[Literal["keep", "replace", "fill"]] = None
    sync_lorebook: Optional[bool] = None

    @model_validator(mode="after")
    def valid_operation(self):
        updating_card = (
            self.card_mode in ("replace", "fill")
            or self.sync_lorebook is True
            or (self.character_id is not None and self.greeting_index is not None)
        )
        if self.character_id is None:
            if self.operation is not None and self.operation != "create_character":
                raise ValueError("操作类型与目标角色不匹配")
            if self.card_mode in ("keep", "fill") or self.sync_lorebook is False:
                raise ValueError("新建角色不支持增量设定合并选项")
            self.operation = "create_character"
        else:
            expected = "update_character" if updating_card else "append_assets"
            if self.operation is not None and self.operation != expected:
                raise ValueError("操作类型与目标角色不匹配")
            self.operation = expected
            if self.name is not None:
                raise ValueError("追加素材不能修改角色名称")
            if not updating_card and not self.portrait_indices and self.avatar_index is None:
                raise ValueError("请选择立绘或头像")
        return self

    @field_validator("portrait_indices")
    @classmethod
    def valid_portrait_indices(cls, value):
        if any(index < 0 for index in value) or len(set(value)) != len(value):
            raise ValueError("素材索引必须非负且不能重复")
        return value


class CharacterCreate(BaseModel):
    name: str
    avatar_path: str = ""
    description: str = ""
    personality: str = ""
    scenario: str = ""
    first_mes: str = ""
    mes_example: str = ""
    creator_notes: str = ""
    system_prompt_override: str = ""
    post_history_instructions: str = ""
    tags: list[str] = []
    extensions: dict = {}

class SessionCreate(BaseModel):
    character_id: int
    parent_session_id: Optional[int] = None
    title: str = "New Story"
    greeting_index: Optional[int] = None
    start_message_id: Optional[int] = None


class GroupMemberOrigin(BaseModel):
    model_config = {"extra": "forbid"}
    mode: Literal["card", "single_snapshot"]
    # 对外保持 origin.session_id；内部名称表明它始终是单聊来源。
    source_session_id: Optional[int] = Field(None, alias="session_id", gt=0, le=SQLITE_INT_MAX, strict=True)

    @model_validator(mode="after")
    def valid_source(self):
        if self.mode == "card" and self.source_session_id is not None:
            raise ValueError("原卡起步不能指定来源故事")
        if self.mode == "single_snapshot" and self.source_session_id is None:
            raise ValueError("导入快照需要来源单聊 ID")
        return self


class GroupMemberCreate(BaseModel):
    model_config = {"extra": "forbid"}
    character_id: int = Field(gt=0, le=SQLITE_INT_MAX, strict=True)
    origin: GroupMemberOrigin
    greeting_index: Optional[int] = Field(default=None, ge=0, le=SQLITE_INT_MAX, strict=True)
    greeting_content: Optional[str] = Field(default=None, max_length=20000)

    @model_validator(mode="after")
    def greeting_source(self):
        if self.origin.mode != "card" and (self.greeting_index is not None or self.greeting_content is not None):
            raise ValueError("导入人格不能指定开场白")
        return self


class GroupSessionCreate(BaseModel):
    model_config = {"extra": "forbid"}
    title: str = Field(default="新的群聊", min_length=1, max_length=50)
    user_nickname: str = Field(default="用户", min_length=1, max_length=50)
    shared_setting: Optional[str] = Field(default=None, max_length=20000)
    pacing: Literal["concise", "balanced", "lively"] = "balanced"
    members: list[GroupMemberCreate] = Field(min_length=2, max_length=5)

    @field_validator("title", "user_nickname", mode="before")
    @classmethod
    def nonblank_text(cls, value):
        if not isinstance(value, str):
            return value
        if not value.strip():
            raise ValueError("标题和昵称不能为空白")
        return value.strip()

    @field_validator("shared_setting")
    @classmethod
    def normalize_setting(cls, value):
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def unique_members(self):
        if len({member.character_id for member in self.members}) != len(self.members):
            raise ValueError("同一角色卡不能重复加入群聊")
        return self


class GroupCommandBase(BaseModel):
    model_config = {"extra": "forbid"}
    client_request_id: UUID
    expected_group_revision: int = Field(ge=0, le=SQLITE_INT_MAX, strict=True)
    observed_round_id: Optional[int] = Field(None, gt=0, le=SQLITE_INT_MAX, strict=True)
    observed_candidate_id: Optional[int] = Field(None, gt=0, le=SQLITE_INT_MAX, strict=True)
    observed_candidate_revision: Optional[int] = Field(None, ge=0, le=SQLITE_INT_MAX, strict=True)

    @model_validator(mode="after")
    def complete_observation(self):
        values = (self.observed_round_id, self.observed_candidate_id, self.observed_candidate_revision)
        if any(value is None for value in values) and any(value is not None for value in values):
            raise ValueError("所见轮次、候选及版本需要同时提供或同时为空")
        return self


class GroupPortraitChange(BaseModel):
    model_config = {"extra": "forbid"}
    portrait_id: Optional[int] = Field(..., gt=0, le=SQLITE_INT_MAX, strict=True)
    expected_group_revision: int = Field(ge=0, le=SQLITE_INT_MAX, strict=True)
    observed_round_id: Optional[int] = Field(None, gt=0, le=SQLITE_INT_MAX, strict=True)
    observed_candidate_id: Optional[int] = Field(None, gt=0, le=SQLITE_INT_MAX, strict=True)
    observed_candidate_revision: Optional[int] = Field(None, ge=0, le=SQLITE_INT_MAX, strict=True)

    @model_validator(mode="after")
    def complete_observation(self):
        values = (self.observed_round_id, self.observed_candidate_id, self.observed_candidate_revision)
        if any(value is None for value in values) and any(value is not None for value in values):
            raise ValueError("所见轮次、候选及版本需要同时提供或同时为空")
        return self


class GroupRoleStateUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    patch: dict
    expected_group_revision: int = Field(ge=0, le=SQLITE_INT_MAX, strict=True)
    observed_round_id: Optional[int] = Field(None, gt=0, le=SQLITE_INT_MAX, strict=True)
    observed_candidate_id: Optional[int] = Field(None, gt=0, le=SQLITE_INT_MAX, strict=True)
    observed_candidate_revision: Optional[int] = Field(None, ge=0, le=SQLITE_INT_MAX, strict=True)

    @field_validator("patch")
    @classmethod
    def valid_state_patch(cls, value):
        from services.conversation.role_state_schema import validate_patch
        return validate_patch(value, manual=True)

    @model_validator(mode="after")
    def complete_observation(self):
        values = (self.observed_round_id, self.observed_candidate_id, self.observed_candidate_revision)
        if any(value is None for value in values) and any(value is not None for value in values):
            raise ValueError("所见轮次、候选及版本需要同时提供或同时为空")
        return self


class GroupRequestResolution(BaseModel):
    model_config = {"extra": "forbid"}
    expected_group_revision: int = Field(ge=0, le=SQLITE_INT_MAX, strict=True)


class GroupGenerationOptions(BaseModel):
    model_config = {"extra": "forbid"}
    model: Optional[str] = Field(None, min_length=1, max_length=200)
    thinking_mode: Optional[Literal["inherit", "enabled", "disabled"]] = None
    reasoning_effort: Optional[str] = Field(None, min_length=1, max_length=30)
    max_steps: int = Field(4, ge=1, le=6, strict=True)

    @field_validator("model")
    @classmethod
    def nonblank_model(cls, value):
        if value is not None and not value.strip():
            raise ValueError("模型 ID 不能为空白")
        return value.strip() if value is not None else None


class GroupRoundSend(GroupCommandBase, GroupGenerationOptions):
    mode: Literal["message", "observe"] = "message"
    user_content: str = Field(default="", max_length=20000)

    @model_validator(mode="after")
    def validate_mode_and_content(self):
        if self.mode == "observe":
            if self.user_content.strip():
                raise ValueError("旁观继续聊不能携带用户输入正文")
            self.user_content = ""
        elif not self.user_content or not self.user_content.strip():
            raise ValueError("用户输入不能为空白")
        return self


class GroupRoundMutation(GroupCommandBase):
    observed_round_id: int = Field(gt=0, le=SQLITE_INT_MAX, strict=True)
    observed_candidate_id: int = Field(gt=0, le=SQLITE_INT_MAX, strict=True)
    observed_candidate_revision: int = Field(ge=0, le=SQLITE_INT_MAX, strict=True)


class GroupRoundRegenerate(GroupRoundMutation, GroupGenerationOptions):
    pass


class GroupCandidateCommand(GroupRoundMutation):
    target_candidate_id: int = Field(gt=0, le=SQLITE_INT_MAX, strict=True)
    target_candidate_revision: int = Field(ge=0, le=SQLITE_INT_MAX, strict=True)


class CharacterTranslationRequest(BaseModel):
    card: CharacterCreate
    force: bool = False

class GroupSessionTitleUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    title: str = Field(min_length=1, max_length=50)

    @field_validator("title", mode="before")
    @classmethod
    def clean_title(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("群名称不能为空")
        return value


class GroupSessionPacingUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    pacing: Literal["concise", "balanced", "lively"]


class GroupSharedSettingUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    shared_setting: Optional[str] = Field(default=None, max_length=20000)

    @field_validator("shared_setting")
    @classmethod
    def normalize_setting(cls, value):
        return value.strip() or None if value is not None else None


class GroupMemberMuteUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    is_muted: bool = Field(strict=True)


class GroupMemberAdd(BaseModel):
    model_config = {"extra": "forbid"}
    character_id: int = Field(gt=0, le=SQLITE_INT_MAX, strict=True)
    origin: GroupMemberOrigin


class GroupMemoryUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    content: str = Field(min_length=1, max_length=500)

    @field_validator("content", mode="before")
    @classmethod
    def clean_content(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("记忆内容不能为空")
        return value

class SessionTitleUpdate(BaseModel):
    title: str

class ChatRequest(BaseModel):
    session_id: int
    user_message: str
    model: Optional[str] = Field(None, min_length=1, max_length=200)
    thinking_mode: Optional[Literal["inherit", "enabled", "disabled"]] = None
    # 旧客户端仍可用该字段同时选择旧模型槽位与思考模式。
    use_reasoning: Optional[bool] = None
    is_regenerate: bool = False
    user_nickname: Optional[str] = "用户"
    temperature: Optional[float] = None
    top_p: Optional[float] = None
    presence_penalty: Optional[float] = None
    frequency_penalty: Optional[float] = None
    repetition_penalty: Optional[float] = None
    reasoning_effort: Optional[str] = None

    @field_validator("model")
    @classmethod
    def valid_model(cls, value):
        if value is not None and not value.strip():
            raise ValueError("模型 ID 不能为空")
        return value.strip() if value is not None else None


class MessageUpdate(BaseModel):
    content: str


class ModelProfile(BaseModel):
    id: str = Field(min_length=1, max_length=200)
    label: str = Field(default="", max_length=200)
    adapter: Literal["compatible", "deepseek", "reasoning"] = "compatible"
    thinking: Optional[Literal["unsupported", "toggle", "always"]] = None
    efforts: Optional[list[Literal["minimal", "low", "medium", "high", "xhigh", "max"]]] = Field(None, max_length=6)

    @field_validator("id")
    @classmethod
    def nonblank_id(cls, value):
        if not value.strip():
            raise ValueError("模型 ID 不能为空")
        return value.strip()


class SettingsUpdate(BaseModel):
    chat_thinking_mode: Optional[Literal["enabled", "disabled"]] = None
    translation_thinking_mode: Optional[Literal["enabled", "disabled"]] = None
    translation_reasoning_effort: Optional[str] = None
    translation_model: Optional[str] = Field(None, min_length=1, max_length=200)
    default_chat_model: Optional[str] = Field(None, min_length=1, max_length=200)
    model_profiles: Optional[list[ModelProfile]] = Field(None, max_length=100)
    memory_model: Optional[str] = Field(None, min_length=1, max_length=200)
    memory_thinking_mode: Optional[Literal["enabled", "disabled"]] = None
    memory_reasoning_effort: Optional[str] = None
    tts_preprocess_model: Optional[str] = Field(None, min_length=1, max_length=200)
    tts_thinking_mode: Optional[Literal["enabled", "disabled"]] = None
    tts_reasoning_effort: Optional[str] = None
    group_director_model: Optional[str] = Field(None, max_length=200)
    group_director_thinking_mode: Optional[Literal["inherit", "enabled", "disabled"]] = None
    group_director_reasoning_effort: Optional[str] = Field(None, min_length=1, max_length=30)

    @field_validator("group_director_model")
    @classmethod
    def clean_optional_director_model(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("default_chat_model", "memory_model", "tts_preprocess_model", "translation_model")
    @classmethod
    def valid_model_id(cls, value):
        if value is not None and not value.strip():
            raise ValueError("模型 ID 不能为空")
        return value.strip() if value is not None else None

    @field_validator("model_profiles")
    @classmethod
    def unique_profiles(cls, profiles):
        if profiles is not None and len({profile.id for profile in profiles}) != len(profiles):
            raise ValueError("模型 ID 不能重复")
        return profiles

    temperature: Optional[float] = None
    reasoning_mode: Optional[bool] = None
    context_history_limit: Optional[int] = None
    compression_min_batch_messages: Optional[int] = Field(None, ge=4, le=30)
    lorebook_cache_friendly: Optional[bool] = None
    claude_prompt_cache: Optional[bool] = None
    memory_handoff_margin: Optional[int] = None
    retrieval_top_k: Optional[int] = None
    retrieval_context_turns: Optional[int] = None
    retrieval_query_max_chars: Optional[int] = None
    retrieval_min_importance: Optional[float] = None
    retrieval_max_distance: Optional[float] = None
    lorebook_scan_depth: Optional[int] = None
    lorebook_token_budget: Optional[int] = None
    lorebook_max_recursive_passes: Optional[int] = None
    cognition_max_words: Optional[int] = None
    retrieval_half_life_turns: Optional[int] = None
    retrieval_candidate_multiplier: Optional[int] = None
    max_tokens: Optional[int] = None
    top_p: Optional[float] = None
    presence_penalty: Optional[float] = None
    frequency_penalty: Optional[float] = None
    repetition_penalty: Optional[float] = None
    reasoning_effort: Optional[str] = None

class SwitchCandidateRequest(BaseModel):
    message_id: int


class TTSRequest(BaseModel):
    message_id: Optional[int] = None
    text: str
    voice: Optional[str] = None
    speed: Optional[float] = 1.0


# ──────────────────────────────────────────────
# 世界书 (Lorebook) 相关 Schema 定义
# ──────────────────────────────────────────────

class LorebookEntry(BaseModel):
    keys: list[str] = []
    content: str
    enabled: bool = True
    constant: bool = False
    case_sensitive: bool = False
    selective: bool = False
    selective_logic: str = "and_any"
    secondary_keys: list[str] = []
    use_regex: bool = False
    probability: int = 100
    use_probability: bool = True
    position: str = "before_char"
    insertion_order: int = 100
    # SillyTavern 的 @ Depth 条目使用这两个可选元数据；其它位置会忽略它们。
    depth: int = 4
    role: str = "system"
    # Outlet 当前只保真存储，不会自动注入；后续可配合宏系统使用。
    outlet: str = ""

class LorebookCreate(BaseModel):
    name: str
    description: Optional[str] = ""
    scan_depth: Optional[int] = None
    token_budget: Optional[int] = None
    recursive_scanning: Optional[bool] = None
    entries: list[LorebookEntry] = []

class LorebookUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    scan_depth: Optional[int] = None
    token_budget: Optional[int] = None
    recursive_scanning: Optional[bool] = None
    entries: Optional[list[LorebookEntry]] = None


# ──────────────────────────────────────────────
# RAG 记忆相关 Schema 定义
# ──────────────────────────────────────────────

class MemoryCreateRequest(BaseModel):
    content: str
    importance_score: Optional[float] = 0.8
    memory_type: Optional[str] = "fact"

class MemoryUpdateRequest(BaseModel):
    content: str
    importance_score: float


class MemoryConsolidationPreviewRequest(BaseModel):
    after_id: int = Field(0, ge=0)
    mode: Literal["full", "incremental"] = "full"

    @model_validator(mode="after")
    def valid_scan_cursor(self):
        if self.mode == "incremental" and self.after_id != 0:
            raise ValueError("增量扫描不使用 ID 游标，请传入 after_id=0")
        return self


class MemoryConsolidationApplyRequest(BaseModel):
    group_ids: list[int] = Field(min_length=1, max_length=12)
    expected_revision: int = Field(0, ge=0)

    @field_validator("group_ids")
    @classmethod
    def valid_groups(cls, value):
        if any(i < 0 for i in value) or len(set(value)) != len(value):
            raise ValueError("整理分组编号必须非负且不重复")
        return value


class MemoryConsolidationReviewRequest(BaseModel):
    expected_revision: int = Field(ge=0)
    content: str | None = Field(None, min_length=4, max_length=500)
    ignored: bool = False
    ignore_reason: str = Field("", max_length=160)

    @field_validator("content", "ignore_reason", mode="before")
    @classmethod
    def trim_review_text(cls, value):
        return value.strip() if isinstance(value, str) else value


