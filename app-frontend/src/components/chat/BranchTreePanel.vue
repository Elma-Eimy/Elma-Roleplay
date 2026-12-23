<template>
  <view
    v-if="isOpen"
    class="tree-overlay-backdrop"
    :class="{ 'is-android': isAndroid }"
    @tap="close"
  >
    <view class="tree-overlay-panel" role="dialog" aria-label="故事分支" @tap.stop>
      <view class="sheet-grabber-row" aria-hidden="true">
        <view class="sheet-grabber"></view>
      </view>
      <view class="sheet-header">
        <view class="header-copy">
          <text class="sheet-title">故事分支</text>
          <text class="sheet-subtitle">
            共 {{ sessions.length }} 条分支 · 长按节点可重命名或删除
          </text>
        </view>
        <view class="close-btn" role="button" aria-label="关闭" @tap="close">
          <image class="close-icon" src="/static/icons/drawer_close.svg" mode="aspectFit" />
        </view>
      </view>

      <scroll-view scroll-y class="tree-scroll-area">
        <view class="tree-padding">
          <AppStatusState
            v-if="isLoading"
            kind="loading"
            title="正在整理故事线"
            description="正在还原这段故事的分支关系。"
            compact
          />
          <BranchTreeView
            v-else
            :sessions="sessions"
            :current-session-id="currentSessionId"
            @tap-node="tapNode"
            @longpress-node="longpressNode"
            @branch-node="branchNode"
          />
        </view>
      </scroll-view>
    </view>
  </view>
</template>

<script setup lang="ts">
import BranchTreeView from "./BranchTreeView.vue";
import AppStatusState from "@/components/common/AppStatusState.vue";
import type { BranchTreeSession } from "@/types/chat";

defineProps<{
  isOpen: boolean;
  isLoading: boolean;
  sessions: BranchTreeSession[];
  currentSessionId?: number | null;
}>();

const emit = defineEmits<{
  (e: "close"): void;
  (e: "tap-node", session: BranchTreeSession): void;
  (e: "longpress-node", session: BranchTreeSession): void;
  (e: "branch-node", session: BranchTreeSession): void;
}>();

let isAndroid = false;
// #ifdef APP-PLUS
try {
  isAndroid = uni.getSystemInfoSync().platform === "android";
} catch {
  isAndroid = false;
}
// #endif

const close = () => {
  emit("close");
};

const tapNode = (session: BranchTreeSession) => {
  emit("tap-node", session);
};

const longpressNode = (session: BranchTreeSession) => {
  emit("longpress-node", session);
};

const branchNode = (session: BranchTreeSession) => {
  emit("branch-node", session);
};
</script>

<style scoped>
.tree-overlay-backdrop {
  position: fixed;
  inset: 0;
  width: 100vw;
  height: 100vh;
  background-color: var(--app-color-mask, rgba(25, 37, 32, 0.42));
  backdrop-filter: blur(10px);
  z-index: 120;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  align-items: center;
  animation: fadeIn 0.2s ease;
}

.tree-overlay-backdrop.is-android {
  backdrop-filter: none;
  background-color: rgba(15, 23, 20, 0.56);
}

@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

.tree-overlay-panel {
  width: 100%;
  max-width: 820rpx;
  height: 86vh;
  height: 86dvh;
  background-color: var(--app-color-background, #f7f9f7);
  color: var(--app-color-text-primary, #26332e);
  border-radius: 36rpx 36rpx 0 0;
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  box-shadow: var(--app-shadow-raised, 0 -16rpx 56rpx rgba(18, 30, 25, 0.18));
  display: flex;
  flex-direction: column;
  overflow: hidden;
  animation: sheetSlideUp 0.28s cubic-bezier(0.16, 1, 0.3, 1);
}

@keyframes sheetSlideUp {
  from { transform: translateY(100%); }
  to { transform: translateY(0); }
}

.sheet-grabber-row {
  display: flex;
  justify-content: center;
  padding: 14rpx 0 6rpx;
  background-color: var(--app-color-surface, #ffffff);
  flex-shrink: 0;
}

.sheet-grabber {
  width: 72rpx;
  height: 8rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.16));
}

.sheet-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20rpx;
  padding: 14rpx 32rpx 22rpx;
  background-color: var(--app-color-surface, #ffffff);
  border-bottom: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  flex-shrink: 0;
}

.header-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6rpx;
}

.sheet-title {
  font-size: 32rpx;
  font-weight: 700;
  color: var(--app-color-text-primary, #26332e);
}

.sheet-subtitle {
  font-size: 22rpx;
  line-height: 1.4;
  color: var(--app-color-text-secondary, #64716b);
}

.close-btn {
  width: 56rpx;
  height: 56rpx;
  flex-shrink: 0;
  border-radius: 50%;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  display: flex;
  align-items: center;
  justify-content: center;
}

.close-btn:active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.close-icon {
  width: 24rpx;
  height: 24rpx;
  opacity: 0.72;
  filter: var(--app-icon-filter, none);
}

.tree-scroll-area {
  flex: 1;
  width: 100%;
  height: 0;
  min-height: 0;
  background-color: var(--app-color-background, #f7f9f7);
}

.tree-padding {
  box-sizing: border-box;
  padding: 28rpx 30rpx calc(36rpx + env(safe-area-inset-bottom, 24rpx));
}

@media (prefers-reduced-motion: reduce) {
  .tree-overlay-backdrop,
  .tree-overlay-panel {
    animation: none;
  }
}
</style>
