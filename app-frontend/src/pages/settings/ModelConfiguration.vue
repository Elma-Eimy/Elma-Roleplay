<template>
  <view class="model-configuration">
    <text class="configuration-title">模型与思考</text
    ><text class="configuration-intro"
      >设置新故事的默认模型与思考强度，已有故事保持各自的选择。</text
    >
    <GenerationPicker
      :model="settings.default_chat_model"
      :thinking-mode="settings.chat_thinking_mode"
      :effort="settings.reasoning_effort || 'inherit'"
      :catalog="catalog"
      @update:model="emit('change', { default_chat_model: $event })"
      @update:thinkingMode="
        emit('change', { chat_thinking_mode: $event === 'enabled' ? 'enabled' : 'disabled' })
      "
      @update:effort="
        emit('change', {
          reasoning_effort: $event === 'inherit' ? null : $event,
        })
      "
    />
    <view class="configuration-section"
      ><button class="section-toggle" @tap="showProfiles = !showProfiles">
        {{ showProfiles ? "收起" : "管理" }}模型目录 ·
        {{ catalog.length }} 个模型
      </button>
      <view v-if="showProfiles" class="profiles">
        <text class="configuration-intro"
          >添加服务端可调用的模型
          ID，并选择与该服务匹配的适配方式。所有模型沿用当前服务器的聊天连接。</text
        >
        <view v-for="profile in catalog" :key="profile.id" class="profile-row"
          ><text class="profile-id">{{ profile.id }}</text
          ><input
            class="model-input"
            :value="profile.label"
            placeholder="显示名称"
            @input="setProfile(profile.id, { label: readInputText($event) })"
          /><picker
            :range="adapterLabels"
            :value="adapterValues.indexOf(profile.adapter)"
            @change="
              setProfile(profile.id, {
                adapter: adapterValues[Number($event.detail.value)],
              })
            "
            ><view class="adapter-value"
              >{{
                adapterLabels[adapterValues.indexOf(profile.adapter)]
              }}
              ⌄</view
            ></picker
          ><picker
            :range="thinkingLabels"
            :value="thinkingValues.indexOf(settings.model_profiles.find(item => item.id === profile.id)?.thinking ?? null)"
            @change="setProfile(profile.id, { thinking: thinkingValues[Number($event.detail.value)] })"
          ><view class="adapter-value">思考能力：{{ profile.thinking === 'toggle' ? '可开关' : profile.thinking === 'always' ? '始终开启' : '不支持' }} ⌄</view></picker>
          <input class="model-input" :value="profile.efforts.join(', ')"
            placeholder="支持的档位，逗号分隔；留空恢复默认"
            @input="setEfforts(profile.id, readInputText($event))" />
          <button
            v-if="
              settings.model_profiles.some((item) => item.id === profile.id)
            "
            size="mini"
            class="remove-profile"
            @tap="removeProfile(profile.id)"
          >
            移除自定义配置
          </button></view
        >
        <view class="add-profile"
          ><input
            class="model-input"
            v-model="newId"
            placeholder="模型 ID，例如 deepseek-flash"
            :maxlength="200"
          /><button size="mini" @tap="addProfile">添加模型</button
          ><text v-if="profileError" class="profile-error">{{
            profileError
          }}</text></view
        >
      </view>
    </view>
    <view class="configuration-section"
      ><button class="section-toggle" @tap="showAuxiliary = !showAuxiliary">
        {{ showAuxiliary ? "收起" : "展开" }}辅助任务模型</button
      ><view v-if="showAuxiliary" class="auxiliary-settings"
        ><text class="configuration-intro"
          >角色卡翻译、记忆与认知、语音文本整理使用独立设置，不随聊天中的模型切换。</text
        >
        <text class="configuration-intro">角色卡中文阅读模型</text>
        <GenerationPicker
          model-label="角色卡中文阅读模型"
          :model="settings.translation_model"
          :thinking-mode="settings.translation_thinking_mode"
          :effort="settings.translation_reasoning_effort || 'inherit'"
          :catalog="catalog"
          @update:model="emit('change', { translation_model: $event })"
          @update:thinkingMode="emit('change', { translation_thinking_mode: $event === 'enabled' ? 'enabled' : 'disabled' })"
          @update:effort="emit('change', { translation_reasoning_effort: $event === 'inherit' ? null : $event })"
        />
        <text class="configuration-intro">译文独立保存，不改变聊天设定。</text>
        <view class="auxiliary-divider"></view>
        <GenerationPicker
          model-label="记忆与认知模型"
          :model="settings.memory_model"
          :thinking-mode="settings.memory_thinking_mode"
          :effort="settings.memory_reasoning_effort || 'inherit'"
          :catalog="catalog"
          @update:model="emit('change', { memory_model: $event })"
          @update:thinkingMode="
            emit('change', {
              memory_thinking_mode:
                $event === 'enabled' ? 'enabled' : 'disabled',
            })
          "
          @update:effort="emit('change', { memory_reasoning_effort: $event === 'inherit' ? null : $event })"
        />
        <view class="auxiliary-divider"></view
        ><GenerationPicker
          model-label="语音文本整理模型"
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
        <view class="auxiliary-divider"></view>
        <text class="configuration-intro">群聊导演调度模型（只负责选人发言与判断结束）</text>
        <picker
          :range="directorModelLabels"
          :value="directorModelIndex"
          @change="selectDirectorModel"
        >
          <view class="adapter-value">
            导演模型：{{ directorModelLabels[directorModelIndex] }} ⌄
          </view>
        </picker>
        <picker
          v-if="directorThinkingOptions.length > 1"
          :range="directorThinkingOptions.map(item => item.label)"
          :value="directorThinkingIndex"
          @change="selectDirectorThinking"
        >
          <view class="adapter-value">
            导演思考：{{ directorThinkingOptions[directorThinkingIndex]?.label }} ⌄
          </view>
        </picker>
        <text v-else class="configuration-intro">
          {{ directorCapability?.thinking === 'always' ? '所选导演模型始终开启思考。' : '所选导演模型不支持思考。' }}
        </text>
        <picker
          v-if="showDirectorEffortPicker"
          :range="directorEffortOptions.map(item => item.label)"
          :value="directorEffortIndex"
          @change="selectDirectorEffort"
        >
          <view class="adapter-value">
            思考强度：{{ directorEffortOptions[directorEffortIndex]?.label }} ⌄
          </view>
        </picker>
        <text class="configuration-intro">关闭思考或使用轻量模型，可显著缩短群聊每轮等待时间。</text> </view
    ></view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import type { AppSettings } from "@/api/settings";
import type { ModelProfile, ModelAdapter } from "@/types/generation";
import { configuredCatalog, effortLabel, modelOptionLabel } from "@/utils/generation";
import GenerationPicker from "@/components/chat/GenerationPicker.vue";
const props = defineProps<{ settings: AppSettings }>();
const emit = defineEmits<{
  (event: "change", value: Partial<AppSettings>): void;
}>();
const catalog = computed(() => configuredCatalog(props.settings));
const showProfiles = ref(false);
const showAuxiliary = ref(false);
const newId = ref("");
const profileError = ref("");
const adapterValues: ModelAdapter[] = ["compatible", "deepseek", "reasoning"];
const adapterLabels = ["通用兼容参数", "DeepSeek thinking 参数", "reasoning_effort 参数"];
const thinkingValues: (ModelProfile["thinking"] | null)[] = [null, "unsupported", "toggle", "always"];
const thinkingLabels = ["按适配方式默认", "不支持思考", "可开关思考", "始终开启思考"];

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
    model_profiles: props.settings.model_profiles.filter(
      (item) => item.id !== id,
    ),
  });
}
function addProfile() {
  const id = newId.value.trim();
  if (!id) {
    profileError.value = "先填写模型 ID。";
    return;
  }
  if (catalog.value.some((item) => item.id === id)) {
    profileError.value =
      "此模型已在目录中，可以直接修改它的显示名称和适配方式。";
    return;
  }
  setProfile(id, {
    label: id,
    adapter: id.toLowerCase().startsWith("deepseek-")
      ? "deepseek"
      : "compatible",
  });
  newId.value = "";
  profileError.value = "";
}
</script>

<style scoped>
.translation-model { padding: 20rpx; border-radius: 16rpx; font-size: 26rpx; background: var(--app-color-primary-soft, #e4f1eb); color: var(--app-color-text-primary, #26332e); }
.model-configuration {
  padding: 28rpx;
  display: flex;
  flex-direction: column;
  gap: 26rpx;
  border-bottom: 1px solid #e2e9e3;
}
.configuration-title {
  font-size: 31rpx;
  font-weight: 700;
  color: #26332e;
}
.configuration-intro {
  display: block;
  font-size: 23rpx;
  line-height: 1.8;
  color: #7c8983;
}
.configuration-section {
  padding-top: 8rpx;
}
.section-toggle {
  margin: 0;
  background: #eef4ef;
  color: #4f7860;
  border-radius: 16rpx;
  font-size: 25rpx;
  text-align: left;
  padding: 0 22rpx;
  line-height: 76rpx;
}
.profiles,
.auxiliary-settings {
  display: flex;
  flex-direction: column;
  gap: 24rpx;
  padding-top: 24rpx;
}
.profile-row {
  padding: 22rpx;
  border: 1px solid #e0e8e1;
  border-radius: 18rpx;
  display: flex;
  flex-direction: column;
  gap: 14rpx;
}
.profile-id {
  font-size: 23rpx;
  color: #557763;
  overflow-wrap: anywhere;
}
.model-input {
  height: 84rpx;
  box-sizing: border-box;
  padding: 0 22rpx;
  border: 1px solid #e0e8e1;
  border-radius: 14rpx;
  background: #fff;
  font-size: 25rpx;
}
.adapter-value {
  padding: 18rpx 22rpx;
  border-radius: 14rpx;
  font-size: 24rpx;
  color: #4f7560;
  background: #f2f6f2;
}
.remove-profile {
  margin: 0;
  color: #7c8983;
  background: #f6f7f4;
  font-size: 22rpx;
}
.add-profile {
  display: flex;
  flex-direction: column;
  gap: 18rpx;
}
.add-profile button {
  margin: 0;
  color: #4f8e7c;
  font-size: 25rpx;
}
.profile-error {
  color: #9b6c4c;
  font-size: 23rpx;
}
.auxiliary-divider {
  height: 1px;
  background: #e2e9e3;
  margin: 12rpx 0;
}
</style>
