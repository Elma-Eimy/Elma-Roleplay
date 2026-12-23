<template>
  <view
    class="tabbar-container"
    :class="[`app-theme-${chatSettingsStore.readingPrefs?.colorTheme || 'system'}`, { 'is-android': isAndroid }]"
  >
    <view class="tabbar-panel">
      <!-- 标签页：故事列表 -->
      <view
        class="tab-item"
        :class="{ 'is-active': activeTab === 'index' }"
        role="button"
        aria-label="故事"
        :aria-current="activeTab === 'index' ? 'page' : undefined"
        tabindex="0"
        @tap="switchTab('/pages/index/index')"
        @keydown.enter.prevent="switchTab('/pages/index/index')"
        @keydown.space.prevent="switchTab('/pages/index/index')"
      >
        <view class="tab-pill">
          <image
            class="tab-icon"
            :src="activeTab === 'index' ? '/static/icons/tab_session_active.svg' : '/static/icons/tab_session.svg'"
            mode="aspectFit"
          />
          <text class="tab-label">故事</text>
        </view>
      </view>

      <!-- 标签页：角色列表 -->
      <view
        class="tab-item"
        :class="{ 'is-active': activeTab === 'character' }"
        role="button"
        aria-label="角色"
        :aria-current="activeTab === 'character' ? 'page' : undefined"
        tabindex="0"
        @tap="switchTab('/pages/character/index')"
        @keydown.enter.prevent="switchTab('/pages/character/index')"
        @keydown.space.prevent="switchTab('/pages/character/index')"
      >
        <view class="tab-pill">
          <image
            class="tab-icon"
            :src="activeTab === 'character' ? '/static/icons/tab_character_active.svg' : '/static/icons/tab_character.svg'"
            mode="aspectFit"
          />
          <text class="tab-label">角色</text>
        </view>
      </view>

      <!-- 标签页：总览 -->
      <view
        class="tab-item"
        :class="{ 'is-active': activeTab === 'dashboard' }"
        role="button"
        aria-label="总览"
        :aria-current="activeTab === 'dashboard' ? 'page' : undefined"
        tabindex="0"
        @tap="switchTab('/pages/dashboard/index')"
        @keydown.enter.prevent="switchTab('/pages/dashboard/index')"
        @keydown.space.prevent="switchTab('/pages/dashboard/index')"
      >
        <view class="tab-pill">
          <image
            class="tab-icon"
            :src="activeTab === 'dashboard' ? '/static/icons/tab_dashboard_active.svg' : '/static/icons/tab_dashboard.svg'"
            mode="aspectFit"
          />
          <text class="tab-label">总览</text>
        </view>
      </view>

      <!-- 标签页：设置 -->
      <view
        class="tab-item"
        :class="{ 'is-active': activeTab === 'settings' }"
        role="button"
        aria-label="设置"
        :aria-current="activeTab === 'settings' ? 'page' : undefined"
        tabindex="0"
        @tap="switchTab('/pages/settings/index')"
        @keydown.enter.prevent="switchTab('/pages/settings/index')"
        @keydown.space.prevent="switchTab('/pages/settings/index')"
      >
        <view class="tab-pill">
          <image
            class="tab-icon"
            :src="activeTab === 'settings' ? '/static/icons/tab_settings_active.svg' : '/static/icons/tab_settings.svg'"
            mode="aspectFit"
          />
          <text class="tab-label">设置</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { useChatSettingsStore } from "@/store/chatSettingsStore";

const props = defineProps<{
  activeTab: "index" | "character" | "dashboard" | "settings";
}>();

const chatSettingsStore = useChatSettingsStore();

let isAndroid = false;
// #ifdef APP-PLUS
try {
  isAndroid = uni.getSystemInfoSync().platform === "android";
} catch {
  isAndroid = false;
}
// #endif

const switchTab = (url: string) => {
  const targetTab = url.includes("/character/")
    ? "character"
    : url.includes("/dashboard/")
      ? "dashboard"
      : url.includes("/settings/")
        ? "settings"
        : "index";

  if (targetTab === props.activeTab) return;

  const readErrMsg = (err: unknown) =>
    err && typeof err === "object" && "errMsg" in err && typeof (err as { errMsg?: unknown }).errMsg === "string"
      ? (err as { errMsg: string }).errMsg
      : "";

  uni.switchTab({
    url,
    fail: (err) => {
      if (/locked/i.test(readErrMsg(err))) return;
      uni.reLaunch({
        url,
        fail: (relaunchErr) => {
          const detail = readErrMsg(relaunchErr) || readErrMsg(err);
          uni.showToast({
            title: detail ? `页面切换失败：${detail}` : "页面切换失败，请重试",
            icon: "none",
          });
        },
      });
    },
  });
};
</script>

<style scoped>
.tabbar-container {
  background-color: transparent;
  position: fixed;
  bottom: calc(env(safe-area-inset-bottom, 24rpx) + 16rpx);
  left: 0;
  width: 100vw;
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 99;
  pointer-events: none;
}

.tabbar-panel {
  pointer-events: auto;
  display: flex;
  justify-content: space-around;
  align-items: center;
  width: 92vw;
  max-width: 680rpx;
  height: 108rpx;
  background-color: var(--app-color-surface-elevated, rgba(255, 255, 255, 0.92));
  backdrop-filter: blur(24px);
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  border-radius: 38rpx;
  box-shadow: var(--app-shadow-raised, 0 20rpx 52rpx rgba(45, 72, 62, 0.12));
  padding: 0 16rpx;
}

.tabbar-container.is-android .tabbar-panel {
  backdrop-filter: none;
  background-color: var(--app-color-surface, #ffffff);
}

.tab-item {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 1;
  height: 100%;
  padding: 10rpx 4rpx;
  transition:
    transform var(--app-motion-normal, 0.25s) cubic-bezier(0.16, 1, 0.3, 1),
    color var(--app-motion-normal, 0.25s);
  color: var(--app-color-text-secondary, #7c8983);
}

.tab-pill {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  gap: 2rpx;
  border-radius: 30rpx;
  border: 1px solid transparent;
  transition:
    background-color var(--app-motion-normal, 0.25s) ease,
    border-color var(--app-motion-normal, 0.25s) ease;
}

.tab-item.is-active .tab-pill {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.tab-item:active {
  transform: scale(0.92);
}

.tab-item.is-active {
  color: var(--app-color-primary-strong, #427a6a);
}

.tab-item:focus-visible {
  outline: 3rpx solid var(--app-focus-ring, rgba(66, 122, 106, 0.3));
  outline-offset: -6rpx;
  border-radius: 40rpx;
}

.tab-icon {
  width: 42rpx;
  height: 42rpx;
  transition: transform var(--app-motion-normal, 0.25s) cubic-bezier(0.16, 1, 0.3, 1);
}

.tab-item.is-active .tab-icon {
  filter: var(--app-tab-active-icon-filter, none);
  transform: scale(1.06) translateY(-1rpx);
}

.tab-item:not(.is-active) .tab-icon {
  filter: var(--app-icon-filter, none);
}

.tab-label {
  font-size: 20rpx;
  font-weight: 600;
  letter-spacing: 0.5px;
}

/* 横屏和高缩放窗口使用单行导航，保留每项的点击区域。 */
@media (orientation: landscape) and (max-height: 500px) {
  .tabbar-container { bottom: calc(env(safe-area-inset-bottom, 0px) + 6px); }
  .tabbar-panel { height: 48px; max-width: 480px; border-radius: 22px; padding: 0 5px; }
  .tab-item { padding: 4px 2px; }
  .tab-pill { flex-direction: row; gap: 5px; border-radius: 18px; }
  .tab-icon { width: 21px; height: 21px; }
  .tab-label { font-size: 13px; }
}
</style>
