<template>
  <view
    v-if="isOpen"
    class="invite-modal-backdrop"
    :class="{ 'is-android': isAndroid }"
    @tap="!saving && close()"
  >
    <view class="invite-modal" role="dialog" aria-label="邀请成员加入群聊" @tap.stop>
      <view class="invite-header">
        <view class="invite-header-copy">
          <text class="invite-title">邀请新成员</text>
          <text class="invite-subtitle">当前在场 {{ activeCount }}/5 人，加入后不影响已发生的开场白与旧轮次</text>
        </view>
        <view class="invite-close-btn" role="button" aria-label="关闭" @tap="!saving && close()">
          <image class="invite-close-icon" src="/static/icons/drawer_close.svg" mode="aspectFit" />
        </view>
      </view>

      <view class="invite-search-wrap">
        <input
          v-model="searchQuery"
          class="invite-search-input"
          type="text"
          confirm-type="search"
          :disabled="saving"
          placeholder="搜索角色名、作者或简介…"
        />
        <view
          v-if="searchQuery"
          class="invite-search-clear"
          role="button"
          aria-label="清空搜索"
          @tap="searchQuery = ''"
        >
          <text>×</text>
        </view>
      </view>

      <scroll-view class="invite-scroll" scroll-y>
        <view class="invite-body">
          <view v-if="loadingChars && !characters.length" class="invite-state-tip">
            <text class="invite-state-text">正在读取角色列表…</text>
          </view>
          <view v-else-if="charsError && !characters.length" class="invite-state-tip">
            <text class="invite-error-text">{{ charsError }}</text>
            <button class="invite-pill-btn" :disabled="saving" @tap="loadCharacters(false)">重新加载</button>
          </view>
          <view v-else-if="!filteredCharacters.length" class="invite-state-tip">
            <text class="invite-state-text">没有匹配的可邀请角色</text>
          </view>
          <template v-else>
            <view
              v-for="char in filteredCharacters"
              :key="char.id"
              class="invite-char-item"
              :class="{
                'is-selected': selectedChar?.id === char.id,
                'is-disabled': !!memberStatus(char.id) || saving,
              }"
              @tap="!memberStatus(char.id) && !saving && selectCharacter(char)"
            >
              <AvatarImage class="invite-char-avatar" :src="getAvatarUrl(char.avatar_path || '', 'sm')" />
              <view class="invite-char-copy">
                <view class="invite-char-head">
                  <text class="invite-char-name">{{ char.name }}</text>
                  <text v-if="char.creator" class="invite-char-creator">· {{ char.creator }}</text>
                </view>
                <text class="invite-char-desc">
                  {{ memberStatus(char.id) || plainCardText(char.description || '') || '从角色卡设定加入' }}
                </text>
              </view>
              <text class="invite-char-mark">{{ selectedChar?.id === char.id ? '✓' : (memberStatus(char.id) ? '—' : '＋') }}</text>
            </view>

            <view v-if="hasMoreChars" class="invite-load-more">
              <button class="invite-pill-btn" :disabled="loadingChars || saving" @tap="loadCharacters(true)">
                {{ loadingChars ? '读取中…' : '加载更多角色' }}
              </button>
            </view>
          </template>

          <view v-if="selectedChar" class="invite-origin-box">
            <text class="invite-origin-label">成员起点</text>
            <picker
              :range="modeLabels"
              :value="mode === 'card' ? 0 : 1"
              :disabled="saving || !supportsSnapshots"
              @change="onModeChange"
            >
              <view class="invite-picker">{{ mode === 'card' ? '从原卡开始' : '导入单聊快照' }}　⌄</view>
            </picker>
            <text v-if="mode === 'card'" class="invite-origin-hint">
              保留原卡设定直接加入当前剧情，不插入额外开场白。
            </text>
            <template v-else>
              <text class="invite-origin-hint">导入所选单聊的当前状态与记忆快照，不影响原单聊。</text>
              <text v-if="loadingSources && !sources.length" class="invite-origin-hint">正在读取来源单聊…</text>
              <picker
                v-if="sources.length"
                :range="sources"
                range-key="title"
                :value="selectedSourceIndex"
                :disabled="saving || loadingSources"
                @change="onSourceChange"
              >
                <view class="invite-picker">{{ selectedSourceTitle }}　⌄</view>
              </picker>
              <text v-else-if="!loadingSources && !sourcesError" class="invite-origin-hint">
                该角色暂无单聊故事，请切换为从原卡开始。
              </text>
              <text v-if="sourcesError" class="invite-error-text">{{ sourcesError }}</text>
              <view v-if="sourcesError || hasMoreSources" class="invite-source-more">
                <button class="invite-pill-btn" :disabled="loadingSources || saving" @tap="loadSources(sources.length > 0)">
                  {{ sourcesError ? '重新读取来源' : '加载更多单聊' }}
                </button>
              </view>
            </template>
          </view>

          <text v-if="errorMessage" class="invite-error-text">{{ errorMessage }}</text>
        </view>
      </scroll-view>

      <view class="invite-footer">
        <button class="invite-btn cancel" :disabled="saving" @tap="close">取消</button>
        <button class="invite-btn confirm" :disabled="!canSubmit" @tap="submit">
          {{ saving ? '正在加入…' : '邀请加入' }}
        </button>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import AvatarImage from "@/components/common/AvatarImage.vue";
import { getAvatarUrl, getCharacters } from "@/api/characters";
import { USE_MOCK } from "@/api/config";
import { getSessions } from "@/api/sessions";
import type { AddGroupMemberParams, GroupCharacterOption, GroupSessionMember } from "@/types/groupSessions";
import type { SessionSummary } from "@/types/sessions";
import { plainCardText } from "@/utils/characterCard";

const props = withDefaults(defineProps<{
  isOpen: boolean;
  members: GroupSessionMember[];
  activeCount: number;
  saving?: boolean;
  isAndroid?: boolean;
  errorMessage?: string;
}>(), {
  saving: false,
  isAndroid: false,
  errorMessage: "",
});

const emit = defineEmits<{
  (e: "close"): void;
  (e: "confirm", params: AddGroupMemberParams): void;
}>();

const supportsSnapshots = !USE_MOCK;
const modeLabels = supportsSnapshots ? ["从原卡开始", "导入单聊快照"] : ["从原卡开始"];

const searchQuery = ref("");
const characters = ref<GroupCharacterOption[]>([]);
const charOffset = ref(0);
const hasMoreChars = ref(false);
const loadingChars = ref(false);
const charsError = ref("");

const selectedChar = ref<GroupCharacterOption | null>(null);
const mode = ref<"card" | "single_snapshot">("card");
const sources = ref<SessionSummary[]>([]);
const sourceSessionId = ref<number | null>(null);
const sourceOffset = ref(0);
const hasMoreSources = ref(false);
const loadingSources = ref(false);
const sourcesError = ref("");

let charVersion = 0;
let sourceVersion = 0;

const resetState = () => {
  searchQuery.value = "";
  characters.value = [];
  charOffset.value = 0;
  hasMoreChars.value = false;
  loadingChars.value = false;
  charsError.value = "";
  selectedChar.value = null;
  mode.value = "card";
  sources.value = [];
  sourceSessionId.value = null;
  sourceOffset.value = 0;
  hasMoreSources.value = false;
  loadingSources.value = false;
  sourcesError.value = "";
  charVersion++;
  sourceVersion++;
};

watch(() => props.isOpen, (open) => {
  if (open) {
    resetState();
    void loadCharacters(false);
  } else {
    charVersion++;
    sourceVersion++;
    loadingChars.value = false;
    loadingSources.value = false;
  }
});

const memberStatus = (characterId: number): string => {
  const existing = props.members.find(member => member.character.id === characterId);
  if (!existing) return "";
  return existing.left_at ? "已退场 · 请在抽屉恢复归队" : "已在当前群聊中";
};

const filteredCharacters = computed(() => {
  const keyword = searchQuery.value.trim().toLowerCase();
  if (!keyword) return characters.value;
  return characters.value.filter((char) => {
    const haystack = [char.name || "", char.creator || "", plainCardText(char.description || "")].join(" ").toLowerCase();
    return haystack.includes(keyword);
  });
});

async function loadCharacters(more = false) {
  if (loadingChars.value || (more && !hasMoreChars.value)) return;
  const token = ++charVersion;
  loadingChars.value = true;
  charsError.value = "";
  try {
    const offset = more ? charOffset.value : 0;
    const page = await getCharacters(30, offset);
    if (token !== charVersion || !props.isOpen) return;
    const next = more ? [...characters.value, ...page.characters] : page.characters;
    characters.value = next.filter((item, idx) => next.findIndex(row => row.id === item.id) === idx);
    charOffset.value = offset + page.characters.length;
    hasMoreChars.value = page.characters.length === 30;
  } catch (cause) {
    if (token === charVersion && props.isOpen) {
      charsError.value = cause instanceof Error ? cause.message : String(cause);
    }
  } finally {
    if (token === charVersion) loadingChars.value = false;
  }
}

async function loadSources(more = false) {
  if (!selectedChar.value || !supportsSnapshots || loadingSources.value || (more && !hasMoreSources.value)) return;
  const token = ++sourceVersion;
  const charId = selectedChar.value.id;
  loadingSources.value = true;
  sourcesError.value = "";
  try {
    const offset = more ? sourceOffset.value : 0;
    const page = await getSessions(charId, 20, offset, false);
    if (token !== sourceVersion || !props.isOpen || selectedChar.value?.id !== charId) return;
    sources.value = more ? [...sources.value, ...page.sessions] : page.sessions;
    sourceOffset.value = offset + page.sessions.length;
    hasMoreSources.value = page.has_more;
    if (!more && sources.value.length && sourceSessionId.value === null) {
      sourceSessionId.value = sources.value[0].id;
    }
  } catch (cause) {
    if (token === sourceVersion && props.isOpen) {
      sourcesError.value = cause instanceof Error ? cause.message : String(cause);
    }
  } finally {
    if (token === sourceVersion) loadingSources.value = false;
  }
}

const selectCharacter = (char: GroupCharacterOption) => {
  selectedChar.value = char;
  mode.value = "card";
  sources.value = [];
  sourceSessionId.value = null;
  sourceOffset.value = 0;
  hasMoreSources.value = false;
  loadingSources.value = false;
  sourcesError.value = "";
  sourceVersion++;
};

const onModeChange = (event: { detail: { value: string | number } }) => {
  if (props.saving || !supportsSnapshots) return;
  const nextMode = Number(event.detail.value) === 0 ? "card" : "single_snapshot";
  if (mode.value === nextMode) return;
  mode.value = nextMode;
  sources.value = [];
  sourceSessionId.value = null;
  sourceOffset.value = 0;
  hasMoreSources.value = false;
  loadingSources.value = false;
  sourcesError.value = "";
  sourceVersion++;
  if (nextMode === "single_snapshot") {
    void loadSources(false);
  }
};

const onSourceChange = (event: { detail: { value: string | number } }) => {
  const row = sources.value[Number(event.detail.value)];
  if (row) sourceSessionId.value = row.id;
};

const selectedSourceIndex = computed(() =>
  Math.max(0, sources.value.findIndex(row => row.id === sourceSessionId.value))
);
const selectedSourceTitle = computed(() =>
  sources.value.find(row => row.id === sourceSessionId.value)?.title || "请选择来源单聊"
);

const canSubmit = computed(() => {
  if (props.saving || props.activeCount >= 5 || !selectedChar.value || !!memberStatus(selectedChar.value.id)) {
    return false;
  }
  if (mode.value === "single_snapshot" && !sourceSessionId.value) return false;
  return true;
});

const close = () => {
  if (props.saving) return;
  emit("close");
};

const submit = () => {
  if (!canSubmit.value || !selectedChar.value) return;
  emit("confirm", {
    character_id: selectedChar.value.id,
    origin: mode.value === "card"
      ? { mode: "card" }
      : { mode: "single_snapshot", session_id: sourceSessionId.value! },
  });
};
</script>

<style scoped>
.invite-modal-backdrop {
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  height: 100dvh;
  background-color: var(--app-color-mask, rgba(25, 37, 32, 0.42));
  backdrop-filter: blur(10px);
  z-index: 365;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 28rpx;
  box-sizing: border-box;
}

.invite-modal-backdrop.is-android {
  padding-top: calc(28rpx + var(--status-bar-height, 0px));
}

.invite-modal {
  width: 100%;
  max-width: 680rpx;
  max-height: 84vh;
  background-color: var(--app-color-surface, #ffffff);
  border-radius: var(--app-radius-lg, 28rpx);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  box-shadow: var(--app-shadow-float, 0 24rpx 60rpx rgba(22, 34, 29, 0.22));
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.invite-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16rpx;
  padding: 28rpx 28rpx 16rpx;
  border-bottom: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.invite-header-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6rpx;
}

.invite-title {
  font-size: 30rpx;
  font-weight: 700;
  color: var(--app-color-text-primary, #24312b);
}

.invite-subtitle {
  font-size: 22rpx;
  line-height: 1.45;
  color: var(--app-color-text-muted, #76847d);
}

.invite-close-btn {
  width: 56rpx;
  height: 56rpx;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--app-color-surface-muted, rgba(0, 0, 0, 0.04));
  flex-shrink: 0;
}

.invite-close-icon {
  width: 28rpx;
  height: 28rpx;
}

.invite-search-wrap {
  position: relative;
  padding: 16rpx 28rpx 8rpx;
}

.invite-search-input {
  width: 100%;
  height: 70rpx;
  padding: 0 60rpx 0 22rpx;
  border-radius: var(--app-radius-sm, 14rpx);
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  background: var(--app-color-background, #f6f8f7);
  color: var(--app-color-text-primary, #24312b);
  font-size: 25rpx;
  box-sizing: border-box;
}

.invite-search-clear {
  position: absolute;
  right: 42rpx;
  top: 30rpx;
  width: 40rpx;
  height: 40rpx;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--app-color-surface-muted, rgba(0, 0, 0, 0.06));
  color: var(--app-color-text-secondary, #46544e);
  font-size: 24rpx;
}

.invite-scroll {
  flex: 1;
  min-height: 240rpx;
  max-height: 52vh;
}

.invite-body {
  padding: 12rpx 28rpx 20rpx;
  display: flex;
  flex-direction: column;
  gap: 14rpx;
}

.invite-state-tip {
  padding: 24rpx 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12rpx;
}

.invite-state-text {
  font-size: 24rpx;
  color: var(--app-color-text-muted, #76847d);
}

.invite-error-text {
  font-size: 23rpx;
  line-height: 1.5;
  color: var(--app-color-danger, #d9655d);
}

.invite-char-item {
  display: flex;
  align-items: center;
  gap: 16rpx;
  padding: 16rpx 18rpx;
  border-radius: var(--app-radius-sm, 16rpx);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background: var(--app-color-background, #f7f9f8);
}

.invite-char-item.is-selected {
  background: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  border-color: var(--app-color-primary, rgba(79, 142, 124, 0.55));
}

.invite-char-item.is-disabled {
  opacity: 0.55;
}

.invite-char-avatar {
  width: 68rpx;
  height: 68rpx;
  border-radius: 50%;
  flex-shrink: 0;
}

.invite-char-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4rpx;
}

.invite-char-head {
  display: flex;
  align-items: baseline;
  gap: 8rpx;
  min-width: 0;
}

.invite-char-name {
  font-size: 26rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #24312b);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.invite-char-creator {
  font-size: 21rpx;
  color: var(--app-color-text-muted, #76847d);
  flex-shrink: 0;
}

.invite-char-desc {
  font-size: 22rpx;
  color: var(--app-color-text-secondary, #54635c);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.invite-char-mark {
  font-size: 30rpx;
  font-weight: 600;
  color: var(--app-color-primary-strong, #2f6355);
  padding: 0 6rpx;
  flex-shrink: 0;
}

.invite-load-more,
.invite-source-more {
  display: flex;
  justify-content: center;
}

.invite-pill-btn {
  margin: 0;
  padding: 10rpx 26rpx;
  border-radius: 999rpx;
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  background: var(--app-color-surface-muted, rgba(0, 0, 0, 0.03));
  color: var(--app-color-text-secondary, #46544e);
  font-size: 23rpx;
  line-height: 1.4;
}

.invite-pill-btn::after {
  border: 0;
}

.invite-origin-box {
  margin-top: 8rpx;
  padding: 18rpx;
  border-radius: var(--app-radius-sm, 16rpx);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.1));
  background: var(--app-color-surface-muted, rgba(0, 0, 0, 0.02));
  display: flex;
  flex-direction: column;
  gap: 10rpx;
}

.invite-origin-label {
  font-size: 24rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #24312b);
}

.invite-origin-hint {
  font-size: 22rpx;
  line-height: 1.45;
  color: var(--app-color-text-muted, #76847d);
}

.invite-picker {
  padding: 14rpx 18rpx;
  border-radius: var(--app-radius-sm, 12rpx);
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  background: var(--app-color-surface, #ffffff);
  color: var(--app-color-text-primary, #24312b);
  font-size: 24rpx;
}

.invite-footer {
  display: flex;
  gap: 16rpx;
  padding: 18rpx 28rpx calc(20rpx + env(safe-area-inset-bottom));
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.invite-btn {
  flex: 1;
  height: 76rpx;
  line-height: 76rpx;
  border-radius: 999rpx;
  font-size: 26rpx;
  font-weight: 650;
  margin: 0;
}

.invite-btn::after {
  border: 0;
}

.invite-btn.cancel {
  background: var(--app-color-surface-muted, rgba(0, 0, 0, 0.05));
  color: var(--app-color-text-secondary, #46544e);
}

.invite-btn.confirm {
  background: var(--app-color-primary, #5d9b89);
  color: #ffffff;
}

.invite-btn[disabled] {
  opacity: 0.45;
}
</style>
