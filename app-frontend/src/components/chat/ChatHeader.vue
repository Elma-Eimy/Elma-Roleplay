<template>
  <view
    class="custom-header"
    :class="{ 'is-android': isAndroid, 'is-faded': isFaded }"
  >
    <view
      class="header-btn left-btn"
      role="button"
      aria-label="返回"
      tabindex="0"
      @tap="emit('back')"
      @keydown.enter.prevent="emit('back')"
      @keydown.space.prevent="emit('back')"
    >
      <image
        class="back-icon"
        src="/static/icons/header_back.svg"
        mode="aspectFit"
      />
    </view>

    <view
      class="header-center"
      role="button"
      aria-label="查看角色状态"
      tabindex="0"
      @tap="emit('open-status')"
      @keydown.enter.prevent="emit('open-status')"
      @keydown.space.prevent="emit('open-status')"
    >
      <view
        v-if="groupAvatars && groupAvatars.length"
        class="header-group-avatars"
      >
        <view
          v-for="(item, idx) in groupAvatars.slice(0, 3)"
          :key="idx"
          class="header-group-avatar-item"
        >
          <AvatarImage
            v-if="item.avatarUrl"
            class="header-group-avatar-img"
            :src="item.avatarUrl"
          />
          <text v-else class="header-group-avatar-initial">{{ item.name.slice(0, 1) }}</text>
        </view>
      </view>
      <AvatarImage
        v-else-if="avatarUrl && avatarUrl !== DEFAULT_AVATAR_URL"
        class="header-avatar"
        :src="avatarUrl"
      />
      <view v-else-if="characterName" class="header-avatar header-initial" aria-hidden="true">
        {{ initial }}
      </view>
      <view class="header-titles">
        <text class="character-name">{{ characterName || "未选角色" }}</text>
        <view class="status-indicator">
          <view class="status-dot"></view>
          <text class="status-text">{{ currentMood || "在线" }}</text>
          <template v-if="typeof affectionScore === 'number'">
            <text class="status-sep">·</text>
            <image
              class="header-heart-icon"
              :class="{ 'is-pulsing': isHeartPulsing }"
              src="/static/icons/meta_heart.svg"
              mode="aspectFit"
            />
            <text class="status-affection">{{ affectionScore }}</text>
          </template>
        </view>
      </view>
    </view>

    <view class="header-right-actions">
      <view
        v-if="showKeepsake"
        class="header-keepsake-pill"
        :class="{ 'is-compact': showPortraitToggle }"
        role="button"
        aria-label="打开回忆册"
        tabindex="0"
        @tap="emit('open-keepsake')"
        @keydown.enter.prevent="emit('open-keepsake')"
        @keydown.space.prevent="emit('open-keepsake')"
      >
        <text class="header-keepsake-mark" aria-hidden="true">❝</text>
        <text class="header-keepsake-text">回忆册</text>
        <text class="header-keepsake-count">{{ keepsakeCount ? String(keepsakeCount).padStart(2, '0') : '＋' }}</text>
      </view>
      <view
        v-if="showPortraitToggle"
        class="header-btn"
        role="button"
        aria-label="查看立绘"
        tabindex="0"
        @tap="emit('toggle-portrait-view')"
        @keydown.enter.prevent="emit('toggle-portrait-view')"
        @keydown.space.prevent="emit('toggle-portrait-view')"
      >
        <image
          class="camera-icon"
          src="/static/icons/char_camera.svg"
          mode="aspectFit"
        />
      </view>
      <view
        class="header-btn right-btn"
        role="button"
        aria-label="打开聊天设置"
        tabindex="0"
        @tap="emit('open-status')"
        @keydown.enter.prevent="emit('open-status')"
        @keydown.space.prevent="emit('open-status')"
      >
        <image
          class="info-icon"
          src="/static/icons/header_info.svg"
          mode="aspectFit"
        />
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { DEFAULT_AVATAR_URL } from "@/api/characters";
import AvatarImage from "@/components/common/AvatarImage.vue";

const props = defineProps<{
  characterName?: string;
  currentMood?: string;
  affectionScore?: number;
  avatarUrl?: string;
  groupAvatars?: Array<{ name: string; avatarUrl: string }>;
  isAndroid: boolean;
  isFaded?: boolean;
  showPortraitToggle?: boolean;
  showKeepsake?: boolean;
  keepsakeCount?: number;
}>();

const initial = computed(() => Array.from(props.characterName?.trim() || "")[0] || "角");
const isHeartPulsing = ref(false);
let heartPulseTimer: ReturnType<typeof setTimeout> | null = null;

watch(
  [() => props.affectionScore, () => props.characterName],
  ([nextScore, nextName], [prevScore, prevName]) => {
    if (
      typeof nextScore === "number" &&
      typeof prevScore === "number" &&
      nextScore !== prevScore &&
      nextName === prevName
    ) {
      isHeartPulsing.value = false;
      if (heartPulseTimer) clearTimeout(heartPulseTimer);
      isHeartPulsing.value = true;
      heartPulseTimer = setTimeout(() => {
        isHeartPulsing.value = false;
        heartPulseTimer = null;
      }, 650);
    }
  }
);

onBeforeUnmount(() => {
  if (heartPulseTimer) {
    clearTimeout(heartPulseTimer);
    heartPulseTimer = null;
  }
});

const emit = defineEmits<{
  (event: "back"): void;
  (event: "open-status"): void;
  (event: "toggle-portrait-view"): void;
  (event: "open-keepsake"): void;
}>();
</script>

<style scoped>
.custom-header {
  padding-top: env(safe-area-inset-top, 40rpx);
  height: calc(env(safe-area-inset-top, 40rpx) + 108rpx);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-left: var(--app-page-gutter, 36rpx);
  padding-right: var(--app-page-gutter, 36rpx);
  background-color: var(--app-color-surface-soft, rgba(250, 252, 250, 0.78));
  backdrop-filter: blur(24px);
  border-bottom: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  position: relative;
  z-index: 50;
  transition:
    opacity var(--app-motion-normal, 240ms) ease,
    transform var(--app-motion-normal, 240ms) ease;
}

.custom-header.is-faded {
  opacity: 0.18;
  transform: translateY(-8rpx);
}

.custom-header.is-android {
  backdrop-filter: none;
  background-color: var(--app-color-surface-elevated, #f9fbf9);
  border-bottom-color: var(--app-color-border, rgba(38, 51, 46, 0.08));
  box-shadow: 0 4rpx 18rpx rgba(45, 72, 62, 0.035);
}

.header-btn {
  position: relative;
  width: 72rpx;
  height: 72rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background-color: var(--app-color-surface-soft, rgba(255, 255, 255, 0.62));
  transition:
    transform var(--app-motion-fast, 160ms) ease,
    background-color var(--app-motion-fast, 160ms) ease;
}

.header-btn::after {
  content: "";
  position: absolute;
  inset: -8rpx;
}

.header-btn:active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  transform: scale(0.94);
}

.header-btn:focus-visible,
.header-center:focus-visible,
.header-keepsake-pill:focus-visible {
  outline: 3rpx solid rgba(66, 122, 106, 0.3);
  outline-offset: 3rpx;
  border-radius: 24rpx;
}

.left-btn {
  margin-left: -10rpx;
}

.header-right-actions {
  display: flex;
  align-items: center;
  gap: 12rpx;
}

.header-keepsake-pill {
  position: relative;
  min-height: 58rpx;
  padding: 0 18rpx;
  display: inline-flex;
  align-items: center;
  gap: 10rpx;
  border-radius: 999rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background-color: var(--app-color-surface-soft, rgba(255, 255, 255, 0.68));
  transition:
    transform var(--app-motion-fast, 160ms) ease,
    background-color var(--app-motion-fast, 160ms) ease;
}

.header-keepsake-pill:active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  transform: scale(0.95);
}

.header-keepsake-text {
  color: var(--app-color-primary-strong, #4f8e7c);
  font-size: 22rpx;
  font-weight: 600;
}

.header-keepsake-mark {
  display: none;
  color: var(--app-color-primary-strong, #4f8e7c);
  font-family: Georgia, serif;
  font-size: 24rpx;
  line-height: 1;
}

.header-keepsake-count {
  color: var(--app-color-text-secondary, #64716b);
  font-size: 20rpx;
  font-weight: 650;
}

@media screen and (max-width: 520px) {
  .header-keepsake-pill.is-compact {
    padding: 0 14rpx;
    gap: 6rpx;
  }

  .header-keepsake-pill.is-compact .header-keepsake-text {
    display: none;
  }

  .header-keepsake-pill.is-compact .header-keepsake-mark {
    display: inline;
  }
}

.right-btn {
  margin-right: -10rpx;
}

.camera-icon {
  width: 36rpx;
  height: 36rpx;
  filter: var(--app-icon-filter, none);
}

.header-center {
  display: flex;
  align-items: center;
  gap: 16rpx;
  min-width: 0;
}

.header-avatar {
  width: 56rpx;
  height: 56rpx;
  border-radius: 22rpx;
  border: 1px solid rgba(255, 255, 255, 0.72);
  flex-shrink: 0;
}

.header-group-avatars {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.header-group-avatar-item {
  width: 44rpx;
  height: 44rpx;
  border-radius: 50%;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  border: 2rpx solid var(--app-color-surface, #ffffff);
  box-shadow: 0 4rpx 10rpx rgba(25, 37, 32, 0.12);
}

.header-group-avatar-item + .header-group-avatar-item {
  margin-left: -14rpx;
}

.header-group-avatar-img {
  width: 100%;
  height: 100%;
}

.header-group-avatar-initial {
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 20rpx;
  font-weight: 650;
}

.header-titles {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4rpx;
  min-width: 0;
}

.character-name {
  max-width: 340rpx;
  overflow: hidden;
  color: var(--app-color-text-primary, #26332e);
  font-size: 30rpx;
  font-weight: 680;
  letter-spacing: -0.3rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-indicator {
  display: inline-flex;
  align-items: center;
  gap: 8rpx;
  min-height: 36rpx;
  padding: 0 14rpx;
  border-radius: var(--app-radius-pill, 999rpx);
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.status-dot {
  width: 8rpx;
  height: 8rpx;
  background-color: var(--app-color-primary, #70ae9b);
  border-radius: 50%;
  box-shadow: 0 0 0 5rpx rgba(112, 174, 155, 0.1);
}

.status-text,
.status-affection {
  font-size: var(--app-font-size-caption, 22rpx);
  color: var(--app-color-primary-strong, #4f8e7c);
  font-weight: 600;
}

.status-sep {
  color: var(--app-color-text-muted, #89958f);
  font-size: 20rpx;
}

.header-heart-icon {
  width: 20rpx;
  height: 20rpx;
  flex-shrink: 0;
  transform-origin: center;
}

.header-heart-icon.is-pulsing {
  animation: header-heart-bounce 620ms cubic-bezier(0.22, 1, 0.36, 1);
}

@keyframes header-heart-bounce {
  0% {
    transform: scale(1);
  }
  35% {
    transform: scale(1.38);
  }
  68% {
    transform: scale(0.92);
  }
  100% {
    transform: scale(1);
  }
}

.back-icon {
  width: 44rpx;
  height: 44rpx;
}

.info-icon {
  width: 40rpx;
  height: 40rpx;
}

@media (prefers-reduced-motion: reduce) {
  .header-heart-icon.is-pulsing {
    animation: none !important;
  }
}

.header-initial {
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--app-color-primary-soft);
  color: var(--app-color-primary-strong);
  font-family: var(--app-font-serif, serif);
  font-size: 28rpx;
}

@media (orientation: landscape) and (max-height: 500px) {
  .custom-header { height: calc(env(safe-area-inset-top, 0px) + 54px); padding-inline: 12px; }
  .header-btn { width: 38px; height: 38px; }
  .back-icon, .info-icon, .camera-icon { width: 22px; height: 22px; }
  .header-avatar { width: 34px; height: 34px; font-size: 18px; }
  .character-name { font-size: 15px; }
  .status-indicator { min-height: 18px; }
  .status-text, .status-affection { font-size: 12px; }
}
</style>
