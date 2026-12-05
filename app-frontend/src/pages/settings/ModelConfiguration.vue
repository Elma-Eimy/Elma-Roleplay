<template>
  <view class="panel-stack">
    <!-- 1. 叙事主引擎铭牌卡 (Hero Engine Stage) -->
    <view class="hero-engine-card">
      <view class="hero-glow" aria-hidden="true"></view>

      <view class="hero-top-row">
        <view class="hero-eyebrow-wrap">
          <text class="hero-eyebrow atelier-mono">DEFAULT ENGINE</text>
          <view v-if="isDefaultModelDirty" class="hero-dirty-dot"></view>
        </view>
        <text class="hero-adapter-badge atelier-mono">{{ adapterBadgeText }}</text>
      </view>

      <picker
        :range="chatModelOptions.map((item) => item.label)"
        :value="chatModelIndex"
        :disabled="!chatModelOptions.length"
        @change="selectDefaultChatModel"
      >
        <view class="hero-model-trigger" role="button" aria-label="切换默认对话模型" tabindex="0">
          <view class="hero-model-copy">
            <text class="hero-model-name atelier-serif">{{ activeModelTitle }}</text>
            <text class="hero-model-id atelier-mono">{{ settings.default_chat_model || "未指定模型 ID" }}</text>
          </view>
          <view class="hero-switch-pill">
            <text class="hero-switch-text">切换 ⌄</text>
          </view>
        </view>
      </picker>

      <!-- 可视化思考深度光栅档位条 -->
      <view class="hero-thinking-section">
        <view class="hero-thinking-header">
          <text class="hero-thinking-label">思考深度</text>
          <text class="hero-thinking-state atelier-mono">{{ thinkingStateCaption }}</text>
        </view>

        <view v-if="thinkingOptions.length > 1" class="thinking-rail">
          <view
            v-for="option in thinkingOptions"
            :key="option.value"
            class="thinking-slot"
            :class="{
              'is-active': activeThinkingValue === option.value,
              'is-off': option.isOff,
            }"
            role="button"
            :aria-pressed="activeThinkingValue === option.value"
            tabindex="0"
            @tap="selectThinkingLevel(option.value)"
            @keydown.enter.prevent="selectThinkingLevel(option.value)"
            @keydown.space.prevent="selectThinkingLevel(option.value)"
          >
            <view class="thinking-slot-bar"></view>
            <text class="thinking-slot-label">{{ option.label }}</text>
          </view>
        </view>
        <view v-else class="hero-thinking-fixed">
          <text class="hero-thinking-fixed-text">
            {{ activeCapability?.thinking === "always" ? "该模型推理时始终开启思考" : "当前所选模型不支持思考" }}
          </text>
        </view>
      </view>

      <text class="hero-footnote">新故事默认启用此引擎 · 已有故事在各自聊天页独立保存</text>
    </view>

    <!-- 2. 后台职能编排：2×2 精致职能矩阵 -->
    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">后台职能编排</text>
          <view v-if="isAuxiliaryDirty" class="dirty-dot"></view>
        </view>
        <text
          v-if="activeAuxRole"
          class="section-text-btn"
          role="button"
          tabindex="0"
          @tap="activeAuxRole = null"
          @keydown.enter.prevent="activeAuxRole = null"
          @keydown.space.prevent="activeAuxRole = null"
        >
          收起编辑
        </text>
        <text v-else class="section-hint-text">点选任一职能调节</text>
      </view>

      <view class="aux-matrix">
        <view
          v-for="tile in auxTiles"
          :key="tile.key"
          class="aux-tile"
          :class="{ 'is-active': activeAuxRole === tile.key }"
          role="button"
          :aria-label="tile.title"
          :aria-expanded="activeAuxRole === tile.key"
          tabindex="0"
          @tap="toggleAuxRole(tile.key)"
          @keydown.enter.prevent="toggleAuxRole(tile.key)"
          @keydown.space.prevent="toggleAuxRole(tile.key)"
        >
          <view class="aux-tile-top">
            <view class="aux-tile-title-row">
              <text class="aux-tile-title">{{ tile.shortTitle }}</text>
              <view v-if="tile.dirty" class="dirty-dot"></view>
            </view>
            <view class="aux-tile-state" :class="{ 'is-on': tile.thinkingOn }">
              <view class="aux-state-dot"></view>
              <text class="aux-state-text">{{ tile.stateBadge }}</text>
            </view>
          </view>
          <text class="aux-tile-model">{{ tile.modelDisplay }}</text>
        </view>
      </view>

      <!-- 单选展开的专属职能编辑卡 -->
      <view v-if="activeAuxRole" class="panel-card aux-editor-card">
        <view v-if="activeAuxRole === 'translation'" class="panel-card-body">
          <view class="aux-editor-head">
            <text class="aux-editor-title">角色卡中文阅读模型</text>
            <text class="panel-card-desc">译文独立保存，不改变原卡与聊天设定</text>
          </view>
          <GenerationPicker
            model-label="模型"
            :model="settings.translation_model"
            :thinking-mode="settings.translation_thinking_mode"
            :effort="settings.translation_reasoning_effort || 'inherit'"
            :catalog="catalog"
            @update:model="emit('change', { translation_model: $event })"
            @update:thinkingMode="emit('change', { translation_thinking_mode: $event === 'enabled' ? 'enabled' : 'disabled' })"
            @update:effort="emit('change', { translation_reasoning_effort: $event === 'inherit' ? null : $event })"
          />
        </view>

        <view v-else-if="activeAuxRole === 'memory'" class="panel-card-body">
          <view class="aux-editor-head">
            <text class="aux-editor-title">记忆与认知模型</text>
            <text class="panel-card-desc">负责后台提纯长期记忆、角色认知与对话总结</text>
          </view>
          <GenerationPicker
            model-label="模型"
            :model="settings.memory_model"
            :thinking-mode="settings.memory_thinking_mode"
            :effort="settings.memory_reasoning_effort || 'inherit'"
            :catalog="catalog"
            @update:model="emit('change', { memory_model: $event })"
            @update:thinkingMode="
              emit('change', {
                memory_thinking_mode: $event === 'enabled' ? 'enabled' : 'disabled',
              })
            "
            @update:effort="emit('change', { memory_reasoning_effort: $event === 'inherit' ? null : $event })"
          />
        </view>

        <view v-else-if="activeAuxRole === 'tts'" class="panel-card-body">
          <view class="aux-editor-head">
            <text class="aux-editor-title">语音文本整理模型</text>
            <text class="panel-card-desc">朗读前提取台词并过滤非口语动作描写</text>
          </view>
          <GenerationPicker
            model-label="模型"
            :model="settings.tts_preprocess_model"
            :thinking-mode="settings.tts_thinking_mode"
            :effort="settings.tts_reasoning_effort || 'inherit'"
            :catalog="catalog"
            @update:model="emit('change', { tts_preprocess_model: $event })"
            @update:thinkingMode="
              emit('change', {
                tts_thinking_mode: $event === 'enabled' ? 'enabled' : 'disabled',
              })
            "
            @update:effort="emit('change', { tts_reasoning_effort: $event === 'inherit' ? null : $event })"
          />
        </view>

        <view v-else-if="activeAuxRole === 'director'" class="panel-card-body">
          <view class="aux-editor-head">
            <text class="aux-editor-title">群聊导演调度模型</text>
            <text class="panel-card-desc">选人发言与判断轮次结束，关闭思考可显著提速</text>
          </view>

          <view class="field-block">
            <text class="field-label">导演模型</text>
            <picker
              :range="directorModelLabels"
              :value="directorModelIndex"
              @change="selectDirectorModel"
            >
              <view class="panel-select-value">
                <text class="select-text">{{ directorModelLabels[directorModelIndex] }}</text>
                <text class="panel-select-arrow">⌄</text>
              </view>
            </picker>
          </view>

          <view class="field-block">
            <text class="field-label">思考策略</text>
            <picker
              v-if="directorThinkingOptions.length > 1"
              :range="directorThinkingOptions.map(item => item.label)"
              :value="directorThinkingIndex"
              @change="selectDirectorThinking"
            >
              <view class="panel-select-value">
                <text class="select-text">{{ directorThinkingOptions[directorThinkingIndex]?.label }}</text>
                <text class="panel-select-arrow">⌄</text>
              </view>
            </picker>
            <text v-else class="card-footnote">
              {{ directorCapability?.thinking === "always" ? "所选导演模型始终开启思考。" : "所选导演模型不支持思考。" }}
            </text>
          </view>

          <view v-if="showDirectorEffortPicker" class="field-block">
            <text class="field-label">思考强度</text>
            <picker
              :range="directorEffortOptions.map(item => item.label)"
              :value="directorEffortIndex"
              @change="selectDirectorEffort"
            >
              <view class="panel-select-value">
                <text class="select-text">{{ directorEffortOptions[directorEffortIndex]?.label }}</text>
                <text class="panel-select-arrow">⌄</text>
              </view>
            </picker>
          </view>
        </view>
      </view>
    </view>

    <!-- 3. 模型名录：可视化徽章流 + 展开编辑 -->
    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">模型名录 · {{ catalog.length }}</text>
          <view v-if="hasAnyDirty(['model_profiles'])" class="dirty-dot"></view>
        </view>
        <text
          class="section-text-btn"
          role="button"
          :aria-expanded="showProfiles"
          tabindex="0"
          @tap="showProfiles = !showProfiles"
          @keydown.enter.prevent="showProfiles = !showProfiles"
          @keydown.space.prevent="showProfiles = !showProfiles"
        >
          {{ showProfiles ? "收起" : "管理目录" }}
        </text>
      </view>

      <view class="panel-card">
        <view
          class="roster-summary"
          role="button"
          aria-label="模型名录"
          :aria-expanded="showProfiles"
          tabindex="0"
          @tap="showProfiles = !showProfiles"
          @keydown.enter.prevent="showProfiles = !showProfiles"
          @keydown.space.prevent="showProfiles = !showProfiles"
        >
          <view class="roster-chips">
            <view
              v-for="item in catalog"
              :key="item.id"
              class="roster-chip"
              :class="{ 'is-default': item.id === settings.default_chat_model }"
            >
              <text class="roster-chip-name">{{ item.label }}</text>
              <text class="roster-chip-tag atelier-mono">{{ adapterShortLabel(item.adapter) }}</text>
            </view>
            <text v-if="!catalog.length" class="panel-card-desc">暂无可用模型，点击展开添加自定义模型 ID</text>
          </view>
          <image
            class="panel-chevron"
            :class="{ 'is-open': showProfiles }"
            src="/static/icons/settings_chevron.svg"
            mode="aspectFit"
          />
        </view>

        <view v-if="showProfiles" class="profiles-list">
          <view v-for="profile in catalog" :key="profile.id" class="profile-item">
            <view class="profile-head">
              <text class="profile-id atelier-mono">{{ profile.id }}</text>
              <text
                v-if="settings.model_profiles.some((item) => item.id === profile.id)"
                class="remove-link"
                role="button"
                aria-label="移除自定义配置"
                tabindex="0"
                @tap="removeProfile(profile.id)"
                @keydown.enter.prevent="removeProfile(profile.id)"
                @keydown.space.prevent="removeProfile(profile.id)"
              >
                移除自定义
              </text>
            </view>

            <view class="field-block">
              <text class="field-label">显示名称</text>
              <input
                class="panel-input"
                :value="profile.label"
                placeholder="输入界面展示名称"
                @input="setProfile(profile.id, { label: readInputText($event) })"
              />
            </view>

            <view class="profile-two-col">
              <view class="field-block">
                <text class="field-label">接口适配方式</text>
                <picker
                  :range="adapterLabels"
                  :value="Math.max(0, adapterValues.indexOf(profile.adapter))"
                  @change="
                    setProfile(profile.id, {
                      adapter: adapterValues[Number($event.detail.value)],
                    })
                  "
                >
                  <view class="panel-select-value">
                    <text class="select-text">{{ adapterShortLabel(profile.adapter) }}</text>
                    <text class="panel-select-arrow">⌄</text>
                  </view>
                </picker>
              </view>

              <view class="field-block">
                <text class="field-label">思考能力</text>
                <picker
                  :range="thinkingLabels"
                  :value="Math.max(0, thinkingValues.indexOf(settings.model_profiles.find(item => item.id === profile.id)?.thinking ?? null))"
                  @change="setProfile(profile.id, { thinking: thinkingValues[Number($event.detail.value)] })"
                >
                  <view class="panel-select-value">
                    <text class="select-text">{{ thinkingStatusText(profile.thinking) }}</text>
                    <text class="panel-select-arrow">⌄</text>
                  </view>
                </picker>
              </view>
            </view>

            <view class="field-block">
              <text class="field-label">思考强度档位</text>
              <input
                class="panel-input"
                :value="profile.efforts.join(', ')"
                placeholder="例如：low, medium, high；留空恢复默认"
                @input="setEfforts(profile.id, readInputText($event))"
              />
            </view>
          </view>

          <view class="profile-item add-profile-item">
            <text class="field-label">添加自定义模型</text>
            <view class="add-profile-row">
              <input
                class="panel-input add-profile-input"
                v-model="newId"
                placeholder="模型 ID，例如 deepseek-flash"
                :maxlength="200"
                confirm-type="done"
                @confirm="addProfile"
              />
              <view
                class="add-profile-btn"
                role="button"
                aria-label="添加模型"
                tabindex="0"
                @tap="addProfile"
                @keydown.enter.prevent="addProfile"
                @keydown.space.prevent="addProfile"
              >
                添加
              </view>
            </view>
            <text v-if="profileError" class="profile-error">{{ profileError }}</text>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import type { AppSettings } from "@/api/settings";
import type { ModelProfile, ModelAdapter } from "@/types/generation";
import { configuredCatalog, effortLabel, modelOptionLabel } from "@/utils/generation";
import { buildThinkingLevelOptions, resolveActiveThinkingLevel } from "@/utils/settingsDraft";
import GenerationPicker from "@/components/chat/GenerationPicker.vue";

const props = defineProps<{
  settings: AppSettings;
  dirtyKeys?: ReadonlySet<string>;
}>();

const emit = defineEmits<{
  (event: "change", value: Partial<AppSettings>): void;
}>();

const catalog = computed(() => configuredCatalog(props.settings));
const showProfiles = ref(false);
type AuxRoleKey = "translation" | "memory" | "tts" | "director";
const activeAuxRole = ref<AuxRoleKey | null>(null);
const newId = ref("");
const profileError = ref("");

const adapterValues: ModelAdapter[] = ["compatible", "deepseek", "reasoning"];
const adapterLabels = ["通用兼容参数", "DeepSeek thinking 参数", "reasoning_effort 参数"];
const thinkingValues: (ModelProfile["thinking"] | null)[] = [null, "unsupported", "toggle", "always"];
const thinkingLabels = ["按适配方式默认", "不支持思考", "可开关思考", "始终开启思考"];

function adapterShortLabel(adapter: ModelAdapter): string {
  if (adapter === "deepseek") return "DeepSeek";
  if (adapter === "reasoning") return "Reasoning";
  return "通用兼容";
}

function hasAnyDirty(keys: string[]): boolean {
  if (!props.dirtyKeys) return false;
  return keys.some((key) => props.dirtyKeys!.has(key));
}

const isDefaultModelDirty = computed(() =>
  hasAnyDirty(["default_chat_model", "chat_thinking_mode", "reasoning_effort"]),
);

const isAuxiliaryDirty = computed(() =>
  hasAnyDirty([
    "translation_model",
    "translation_thinking_mode",
    "translation_reasoning_effort",
    "memory_model",
    "memory_thinking_mode",
    "memory_reasoning_effort",
    "tts_preprocess_model",
    "tts_thinking_mode",
    "tts_reasoning_effort",
    "group_director_model",
    "group_director_thinking_mode",
    "group_director_reasoning_effort",
  ]),
);

// 主引擎铭牌计算属性
const chatModelOptions = computed(() => {
  const options = catalog.value.map((item) => ({
    id: item.id,
    label: modelOptionLabel(item, catalog.value),
  }));
  const currentId = props.settings.default_chat_model;
  if (currentId && !options.some((item) => item.id === currentId)) {
    options.unshift({ id: currentId, label: currentId });
  }
  return options;
});

const chatModelIndex = computed(() => {
  const idx = chatModelOptions.value.findIndex(
    (item) => item.id === props.settings.default_chat_model,
  );
  return Math.max(0, idx);
});

const activeCapability = computed(
  () => catalog.value.find((item) => item.id === props.settings.default_chat_model) ?? null,
);

const activeModelTitle = computed(
  () => activeCapability.value?.label || props.settings.default_chat_model || "选择默认对话模型",
);

const adapterBadgeText = computed(() => {
  const adapter = activeCapability.value?.adapter;
  if (adapter === "deepseek") return "DEEPSEEK";
  if (adapter === "reasoning") return "REASONING";
  if (adapter === "compatible") return "COMPATIBLE";
  return "MODEL";
});

const thinkingOptions = computed(() => buildThinkingLevelOptions(activeCapability.value));
const activeThinkingValue = computed(() =>
  resolveActiveThinkingLevel(props.settings, activeCapability.value),
);
const thinkingStateCaption = computed(() => {
  const found = thinkingOptions.value.find((item) => item.value === activeThinkingValue.value);
  if (!found || found.isOff) return "OFF";
  return found.value === "enabled" ? "ON" : found.value.toUpperCase();
});

function selectDefaultChatModel(event: { detail: { value: string | number } }) {
  const picked = chatModelOptions.value[Number(event.detail.value)];
  if (!picked) return;
  const cap = catalog.value.find((item) => item.id === picked.id) ?? null;
  const patch: Partial<AppSettings> = { default_chat_model: picked.id };
  if (cap?.thinking === "always") {
    patch.chat_thinking_mode = "enabled";
  } else if (cap?.thinking === "unsupported") {
    patch.chat_thinking_mode = "disabled";
  }
  if (cap) {
    if (!cap.efforts.length) {
      patch.reasoning_effort = null;
    } else {
      const nextEffort = resolveActiveThinkingLevel(
        {
          chat_thinking_mode: patch.chat_thinking_mode ?? props.settings.chat_thinking_mode,
          reasoning_effort: props.settings.reasoning_effort,
        },
        cap,
      );
      if (nextEffort !== "disabled" && nextEffort !== "enabled") {
        patch.reasoning_effort = nextEffort;
      }
    }
  }
  emit("change", patch);
}

function selectThinkingLevel(value: string) {
  if (value === "disabled") {
    emit("change", { chat_thinking_mode: "disabled" });
    return;
  }
  if (value === "enabled") {
    emit("change", { chat_thinking_mode: "enabled", reasoning_effort: null });
    return;
  }
  emit("change", { chat_thinking_mode: "enabled", reasoning_effort: value });
}

function modelShortLabel(modelId: string): string {
  if (!modelId) return "未设置";
  const matched = catalog.value.find((item) => item.id === modelId);
  return matched ? matched.label : modelId;
}

const auxTiles = computed(() => {
  const dirId = props.settings.group_director_model;
  const dirMode = props.settings.group_director_thinking_mode || "inherit";
  const dirThinkingOn = dirMode === "enabled";
  return [
    {
      key: "translation" as AuxRoleKey,
      shortTitle: "中文阅读",
      title: "角色卡中文阅读模型",
      modelDisplay: modelShortLabel(props.settings.translation_model),
      thinkingOn: props.settings.translation_thinking_mode === "enabled",
      stateBadge: props.settings.translation_thinking_mode === "enabled" ? "思考" : "直出",
      dirty: hasAnyDirty([
        "translation_model",
        "translation_thinking_mode",
        "translation_reasoning_effort",
      ]),
    },
    {
      key: "memory" as AuxRoleKey,
      shortTitle: "记忆提纯",
      title: "记忆与认知模型",
      modelDisplay: modelShortLabel(props.settings.memory_model),
      thinkingOn: props.settings.memory_thinking_mode === "enabled",
      stateBadge: props.settings.memory_thinking_mode === "enabled" ? "思考" : "直出",
      dirty: hasAnyDirty(["memory_model", "memory_thinking_mode", "memory_reasoning_effort"]),
    },
    {
      key: "tts" as AuxRoleKey,
      shortTitle: "语音整理",
      title: "语音文本整理模型",
      modelDisplay: modelShortLabel(props.settings.tts_preprocess_model),
      thinkingOn: props.settings.tts_thinking_mode === "enabled",
      stateBadge: props.settings.tts_thinking_mode === "enabled" ? "思考" : "直出",
      dirty: hasAnyDirty(["tts_preprocess_model", "tts_thinking_mode", "tts_reasoning_effort"]),
    },
    {
      key: "director" as AuxRoleKey,
      shortTitle: "群聊导演",
      title: "群聊导演调度模型",
      modelDisplay: dirId ? modelShortLabel(dirId) : "跟随群聊模型",
      thinkingOn: dirThinkingOn,
      stateBadge: dirMode === "inherit" ? "跟随" : dirThinkingOn ? "思考" : "极速",
      dirty: hasAnyDirty([
        "group_director_model",
        "group_director_thinking_mode",
        "group_director_reasoning_effort",
      ]),
    },
  ];
});

function toggleAuxRole(role: AuxRoleKey) {
  activeAuxRole.value = activeAuxRole.value === role ? null : role;
}

function thinkingStatusText(thinking: ModelProfile["thinking"] | null | undefined): string {
  if (thinking === "toggle") return "可开关思考";
  if (thinking === "always") return "始终开启";
  return "不支持思考";
}

const directorModelOptions = computed(() => [
  { id: "", label: "跟随当前群聊对话模型" },
  ...catalog.value.map((item) => ({ id: item.id, label: modelOptionLabel(item, catalog.value) })),
]);
const directorModelLabels = computed(() => directorModelOptions.value.map((item) => item.label));
const directorModelIndex = computed(() => {
  const current = props.settings.group_director_model || "";
  const idx = directorModelOptions.value.findIndex((item) => item.id === current);
  return idx >= 0 ? idx : 0;
});
const directorEffectiveId = computed(
  () => (props.settings.group_director_model || "").trim() || props.settings.default_chat_model,
);
const directorCapability = computed(
  () => catalog.value.find((item) => item.id === directorEffectiveId.value) ?? null,
);
const directorThinkingOptions = computed(() => {
  const thinking = directorCapability.value?.thinking;
  if (thinking === "always") return [{ value: "enabled", label: "始终开启" }];
  if (thinking === "unsupported") {
    return [
      { value: "inherit", label: "跟随当前群聊" },
      { value: "disabled", label: "关闭思考" },
    ];
  }
  return [
    { value: "inherit", label: "跟随当前群聊" },
    { value: "disabled", label: "关闭思考（推荐，更快）" },
    { value: "enabled", label: "开启思考" },
  ];
});
const directorThinkingIndex = computed(() => {
  const current = props.settings.group_director_thinking_mode || "inherit";
  const idx = directorThinkingOptions.value.findIndex((item) => item.value === current);
  return idx >= 0 ? idx : 0;
});
const showDirectorEffortPicker = computed(() => {
  const mode = props.settings.group_director_thinking_mode || "inherit";
  const efforts = directorCapability.value?.efforts || [];
  return efforts.length > 0 && (mode === "enabled" || directorCapability.value?.thinking === "always");
});
const directorEffortOptions = computed(() => [
  { value: null as string | null, label: "跟随默认档位" },
  ...(directorCapability.value?.efforts || []).map((value) => ({ value, label: effortLabel(value) })),
]);
const directorEffortIndex = computed(() => {
  const current = props.settings.group_director_reasoning_effort ?? null;
  const idx = directorEffortOptions.value.findIndex((item) => item.value === current);
  return idx >= 0 ? idx : 0;
});

function selectDirectorModel(event: { detail: { value: string | number } }) {
  const picked = directorModelOptions.value[Number(event.detail.value)];
  if (!picked) return;
  const cap = catalog.value.find((item) => item.id === (picked.id || props.settings.default_chat_model));
  const patch: Partial<AppSettings> = { group_director_model: picked.id };
  if (cap?.thinking === "always") patch.group_director_thinking_mode = "enabled";
  else if (cap?.thinking === "unsupported" && props.settings.group_director_thinking_mode === "enabled") {
    patch.group_director_thinking_mode = "inherit";
  }
  patch.group_director_reasoning_effort = null;
  emit("change", patch);
}

function selectDirectorThinking(event: { detail: { value: string | number } }) {
  const picked = directorThinkingOptions.value[Number(event.detail.value)];
  if (!picked) return;
  const mode = picked.value as AppSettings["group_director_thinking_mode"];
  emit("change", {
    group_director_thinking_mode: mode,
    ...(mode !== "enabled" ? { group_director_reasoning_effort: null } : {}),
  });
}

function selectDirectorEffort(event: { detail: { value: string | number } }) {
  const picked = directorEffortOptions.value[Number(event.detail.value)];
  if (!picked) return;
  emit("change", { group_director_reasoning_effort: picked.value });
}

function readInputText(event: Event): string {
  const detail = (event as Event & { detail?: { value?: string | number } }).detail;
  const target = event.target as { value?: string | number } | null;
  return String(detail?.value ?? target?.value ?? "");
}

function setEfforts(id: string, text: string) {
  const efforts = text.split(/[,，\s]+/).filter(Boolean);
  setProfile(id, { efforts: efforts.length ? efforts : null });
}

function setProfile(id: string, patch: Partial<ModelProfile>) {
  const rows = props.settings.model_profiles.map((item) => ({ ...item }));
  const existing = rows.find((item) => item.id === id);
  if (existing) Object.assign(existing, patch);
  else {
    const original = catalog.value.find((item) => item.id === id);
    rows.push({
      id,
      label: original?.label || id,
      adapter: original?.adapter || "compatible",
      ...patch,
    });
  }
  emit("change", { model_profiles: rows });
}

function removeProfile(id: string) {
  emit("change", {
    model_profiles: props.settings.model_profiles.filter((item) => item.id !== id),
  });
}

function addProfile() {
  const id = newId.value.trim();
  if (!id) {
    profileError.value = "先填写模型 ID。";
    return;
  }
  if (catalog.value.some((item) => item.id === id)) {
    profileError.value = "此模型已在目录中，可以直接修改它的显示名称和适配方式。";
    return;
  }
  setProfile(id, {
    label: id,
    adapter: id.toLowerCase().startsWith("deepseek-") ? "deepseek" : "compatible",
  });
  newId.value = "";
  profileError.value = "";
}
</script>

<style scoped>
@import "./settingsPanels.css";

.section-hint-text {
  color: var(--app-color-text-muted, #8a9790);
  font-size: 21rpx;
}

.card-footnote {
  color: var(--app-color-text-muted, #8a9790);
  font-size: 21rpx;
  line-height: 1.45;
}

/* ===== 叙事主引擎深松墨铭牌卡 ===== */
.hero-engine-card {
  position: relative;
  padding: 28rpx 28rpx 24rpx;
  display: flex;
  flex-direction: column;
  gap: 22rpx;
  border-radius: 30rpx;
  border: 1px solid rgba(212, 186, 132, 0.22);
  background: linear-gradient(148deg, #192b24 0%, #233d33 56%, #16241f 100%);
  box-shadow: 0 18rpx 42rpx rgba(20, 36, 30, 0.2);
  overflow: hidden;
}

.hero-glow {
  position: absolute;
  top: -70rpx;
  right: -50rpx;
  width: 240rpx;
  height: 240rpx;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(139, 206, 182, 0.24) 0%, rgba(212, 186, 132, 0.08) 45%, transparent 72%);
  pointer-events: none;
}

.hero-top-row {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.hero-eyebrow-wrap {
  display: flex;
  align-items: center;
  gap: 10rpx;
}

.hero-eyebrow {
  color: #d7be8a;
  font-size: 19rpx;
  font-weight: 700;
  letter-spacing: 2.2rpx;
}

.hero-dirty-dot {
  width: 10rpx;
  height: 10rpx;
  border-radius: 50%;
  background-color: #eab363;
  box-shadow: 0 0 0 4rpx rgba(234, 179, 99, 0.24);
}

.hero-adapter-badge {
  padding: 4rpx 12rpx;
  border-radius: 999rpx;
  background-color: rgba(255, 255, 255, 0.09);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: #cbe0d6;
  font-size: 18rpx;
  font-weight: 600;
  letter-spacing: 1rpx;
}

.hero-model-trigger {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
  cursor: pointer;
}

.hero-model-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6rpx;
}

.hero-model-name {
  color: #f6f8f6;
  font-size: 38rpx;
  font-weight: 700;
  line-height: 1.24;
  overflow-wrap: anywhere;
}

.hero-model-id {
  color: rgba(203, 224, 214, 0.72);
  font-size: 21rpx;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hero-switch-pill {
  height: 54rpx;
  padding: 0 20rpx;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999rpx;
  background-color: rgba(255, 255, 255, 0.12);
  border: 1px solid rgba(255, 255, 255, 0.16);
  flex-shrink: 0;
}

.hero-switch-text {
  color: #eef5f1;
  font-size: 22rpx;
  font-weight: 600;
}

.hero-thinking-section {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  gap: 10rpx;
}

.hero-thinking-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.hero-thinking-label {
  color: rgba(226, 237, 231, 0.78);
  font-size: 21rpx;
  font-weight: 600;
}

.hero-thinking-state {
  color: #9ad1bf;
  font-size: 20rpx;
  font-weight: 700;
  letter-spacing: 0.8rpx;
}

.thinking-rail {
  padding: 6rpx;
  display: flex;
  gap: 6rpx;
  border-radius: 20rpx;
  background-color: rgba(11, 19, 16, 0.34);
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.thinking-slot {
  flex: 1;
  min-width: 0;
  padding: 12rpx 6rpx 10rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8rpx;
  border-radius: 14rpx;
  cursor: pointer;
  transition: background-color var(--app-motion-fast, 160ms) ease;
}

.thinking-slot-bar {
  width: 24rpx;
  height: 5rpx;
  border-radius: 999rpx;
  background-color: rgba(255, 255, 255, 0.22);
}

.thinking-slot-label {
  color: rgba(220, 232, 226, 0.72);
  font-size: 22rpx;
  font-weight: 560;
  white-space: nowrap;
}

.thinking-slot.is-active {
  background-color: rgba(112, 174, 155, 0.26);
}

.thinking-slot.is-active .thinking-slot-bar {
  background-color: #9ad1bf;
  box-shadow: 0 0 8rpx rgba(154, 209, 191, 0.65);
}

.thinking-slot.is-active .thinking-slot-label {
  color: #ffffff;
  font-weight: 700;
}

.thinking-slot.is-active.is-off {
  background-color: rgba(255, 255, 255, 0.14);
}

.thinking-slot.is-active.is-off .thinking-slot-bar {
  background-color: rgba(255, 255, 255, 0.72);
  box-shadow: none;
}

.hero-thinking-fixed {
  padding: 12rpx 18rpx;
  border-radius: 16rpx;
  background-color: rgba(255, 255, 255, 0.07);
}

.hero-thinking-fixed-text {
  color: rgba(220, 232, 226, 0.8);
  font-size: 22rpx;
}

.hero-footnote {
  position: relative;
  z-index: 1;
  color: rgba(203, 224, 214, 0.56);
  font-size: 20rpx;
}

/* ===== 2×2 后台职能矩阵 ===== */
.aux-matrix {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12rpx;
}

.aux-tile {
  padding: 20rpx 22rpx;
  display: flex;
  flex-direction: column;
  gap: 10rpx;
  border-radius: 22rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background-color: var(--app-color-surface-elevated, rgba(252, 253, 251, 0.92));
  box-shadow: var(--app-shadow-soft, 0 6rpx 20rpx rgba(36, 58, 49, 0.04));
  cursor: pointer;
  transition:
    border-color var(--app-motion-fast, 160ms) ease,
    background-color var(--app-motion-fast, 160ms) ease,
    transform var(--app-motion-fast, 160ms) ease;
}

.aux-tile:active {
  transform: scale(0.985);
}

.aux-tile.is-active {
  border-color: var(--app-color-primary, #70ae9b);
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.12));
}

.aux-tile-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8rpx;
}

.aux-tile-title-row {
  display: flex;
  align-items: center;
  gap: 8rpx;
  min-width: 0;
}

.aux-tile-title {
  color: var(--app-color-text-primary, #26332e);
  font-size: 25rpx;
  font-weight: 660;
}

.aux-tile-state {
  display: inline-flex;
  align-items: center;
  gap: 6rpx;
  color: var(--app-color-text-muted, #8a9790);
  font-size: 19rpx;
  font-weight: 600;
  flex-shrink: 0;
}

.aux-state-dot {
  width: 8rpx;
  height: 8rpx;
  border-radius: 50%;
  background-color: var(--app-color-text-muted, #8a9790);
  opacity: 0.45;
}

.aux-tile-state.is-on {
  color: var(--app-color-primary-strong, #427a6a);
}

.aux-tile-state.is-on .aux-state-dot {
  background-color: var(--app-color-primary, #70ae9b);
  opacity: 1;
}

.aux-tile-model {
  color: var(--app-color-text-secondary, #64716b);
  font-size: 22rpx;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.aux-editor-card {
  margin-top: 2rpx;
}

.aux-editor-head {
  display: flex;
  flex-direction: column;
  gap: 4rpx;
}

.aux-editor-title {
  color: var(--app-color-text-primary, #26332e);
  font-size: 27rpx;
  font-weight: 660;
}

/* ===== 模型名录徽章流 ===== */
.roster-summary {
  padding: 22rpx 24rpx;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14rpx;
  cursor: pointer;
}

.roster-chips {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
}

.roster-chip {
  padding: 8rpx 14rpx;
  display: inline-flex;
  align-items: center;
  gap: 8rpx;
  border-radius: 14rpx;
  background-color: var(--app-color-surface-muted, #eff3f0);
}

.roster-chip.is-default {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
}

.roster-chip-name {
  color: var(--app-color-text-primary, #26332e);
  font-size: 22rpx;
  font-weight: 600;
}

.roster-chip.is-default .roster-chip-name {
  color: var(--app-color-primary-strong, #427a6a);
}

.roster-chip-tag {
  color: var(--app-color-text-muted, #75827c);
  font-size: 19rpx;
}

.profiles-list {
  display: flex;
  flex-direction: column;
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.07));
}

.profile-item {
  padding: 24rpx 28rpx;
  display: flex;
  flex-direction: column;
  gap: 16rpx;
  position: relative;
}

.profile-item + .profile-item::before {
  content: "";
  position: absolute;
  top: 0;
  left: 28rpx;
  right: 28rpx;
  height: 1px;
  background-color: var(--app-color-border, rgba(38, 51, 46, 0.07));
}

.select-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.profile-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.profile-id {
  flex: 1;
  min-width: 0;
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 23rpx;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.remove-link {
  color: var(--app-color-danger, #d9655d);
  font-size: 22rpx;
  font-weight: 600;
  flex-shrink: 0;
  cursor: pointer;
}

.profile-two-col {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14rpx;
}

.add-profile-row {
  display: flex;
  align-items: center;
  gap: 12rpx;
}

.add-profile-input {
  flex: 1;
  min-width: 0;
}

.add-profile-btn {
  height: 76rpx;
  padding: 0 28rpx;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 16rpx;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 24rpx;
  font-weight: 650;
  flex-shrink: 0;
  cursor: pointer;
}

.profile-error {
  color: var(--app-color-danger, #d9655d);
  font-size: 22rpx;
}

.aux-tile:focus-visible,
.roster-summary:focus-visible,
.thinking-slot:focus-visible,
.hero-model-trigger:focus-visible {
  outline: 4rpx solid rgba(66, 122, 106, 0.28);
  outline-offset: 2rpx;
}
</style>
