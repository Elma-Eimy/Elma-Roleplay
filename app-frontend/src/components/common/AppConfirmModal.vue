<template>
  <view
    v-if="isOpen"
    class="confirm-modal-backdrop"
    :class="{ 'is-android': isAndroid }"
    @tap="handleBackdropTap"
  >
    <view
      class="confirm-modal-card"
      :class="`tone-${tone}`"
      role="dialog"
      aria-modal="true"
      :aria-label="title"
      @tap.stop
    >
      <view class="confirm-modal-accent"></view>
      <view class="confirm-modal-body">
        <text class="confirm-modal-title">{{ title }}</text>
        <text v-if="content" class="confirm-modal-content">{{ content }}</text>
      </view>
      <view class="confirm-modal-actions" :class="{ 'is-single': !showCancel }">
        <view
          v-if="showCancel"
          class="confirm-modal-btn is-cancel"
          role="button"
          :aria-label="cancelText"
          tabindex="0"
          @tap="emit('cancel')"
          @keydown.enter.prevent="emit('cancel')"
          @keydown.space.prevent="emit('cancel')"
        >
          <text class="confirm-modal-btn-text">{{ cancelText }}</text>
        </view>
        <view
          class="confirm-modal-btn is-confirm"
          :class="`tone-${tone}`"
          role="button"
          :aria-label="confirmText"
          tabindex="0"
          @tap="emit('confirm')"
          @keydown.enter.prevent="emit('confirm')"
          @keydown.space.prevent="emit('confirm')"
        >
          <text class="confirm-modal-btn-text">{{ confirmText }}</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
const props = withDefaults(
  defineProps<{
    isOpen: boolean;
    title: string;
    content?: string;
    confirmText?: string;
    cancelText?: string;
    showCancel?: boolean;
    tone?: "primary" | "danger";
    isAndroid?: boolean;
  }>(),
  {
    content: "",
    confirmText: "确定",
    cancelText: "取消",
    showCancel: true,
    tone: "primary",
    isAndroid: false,
  }
);

const emit = defineEmits<{
  (event: "confirm"): void;
  (event: "cancel"): void;
}>();

const handleBackdropTap = () => {
  if (props.showCancel) {
    emit("cancel");
  }
};
</script>

<style scoped>
.confirm-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 260;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 36rpx;
  background-color: var(--app-color-mask, rgba(25, 37, 32, 0.42));
  backdrop-filter: blur(8px);
  animation: confirm-backdrop-fade var(--app-motion-fast, 160ms) ease both;
}

.confirm-modal-backdrop.is-android {
  backdrop-filter: none;
  background-color: rgba(25, 37, 32, 0.56);
}

.confirm-modal-card {
  width: 100%;
  max-width: 600rpx;
  overflow: hidden;
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  border-radius: var(--app-radius-lg, 36rpx);
  background-color: var(--app-color-surface, #ffffff);
  box-shadow: var(--app-shadow-raised, 0 20rpx 52rpx rgba(45, 72, 62, 0.16));
  animation: confirm-card-pop var(--app-motion-normal, 240ms) cubic-bezier(0.16, 1, 0.3, 1) both;
}

.confirm-modal-accent {
  height: 8rpx;
  background: linear-gradient(
    90deg,
    var(--app-color-primary, #70ae9b) 0%,
    var(--app-color-primary-soft, rgba(112, 174, 155, 0.25)) 100%
  );
}

.confirm-modal-card.tone-danger .confirm-modal-accent {
  background: linear-gradient(
    90deg,
    var(--app-color-danger, #d9655d) 0%,
    rgba(217, 101, 93, 0.22) 100%
  );
}

.confirm-modal-body {
  display: flex;
  flex-direction: column;
  gap: 14rpx;
  padding: 36rpx 36rpx 28rpx;
}

.confirm-modal-title {
  color: var(--app-color-text-primary, #26332e);
  font-family: var(--app-font-serif, Georgia, serif);
  font-size: 34rpx;
  font-weight: 700;
  line-height: 1.35;
}

.confirm-modal-content {
  color: var(--app-color-text-secondary, #64716b);
  font-size: 26rpx;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}

.confirm-modal-actions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14rpx;
  padding: 0 32rpx 32rpx;
}

.confirm-modal-actions.is-single {
  grid-template-columns: minmax(0, 1fr);
}

.confirm-modal-btn {
  display: flex;
  min-height: 80rpx;
  padding: 0 24rpx;
  align-items: center;
  justify-content: center;
  border-radius: var(--app-radius-pill, 999rpx);
  cursor: pointer;
  transition:
    transform var(--app-motion-fast, 160ms) ease,
    background-color var(--app-motion-fast, 160ms) ease,
    opacity var(--app-motion-fast, 160ms) ease;
}

.confirm-modal-btn:active {
  transform: scale(0.97);
}

.confirm-modal-btn:focus-visible {
  outline: 3rpx solid var(--app-focus-ring, rgba(66, 122, 106, 0.3));
  outline-offset: 3rpx;
}

.confirm-modal-btn.is-cancel {
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  background-color: var(--app-color-surface-muted, #f1f5f3);
  color: var(--app-color-text-secondary, #64716b);
}

.confirm-modal-btn.is-confirm.tone-primary {
  background-color: var(--app-color-primary-strong, #427a6a);
  color: #ffffff;
}

.confirm-modal-btn.is-confirm.tone-danger {
  background-color: var(--app-color-danger, #d9655d);
  color: #ffffff;
}

.confirm-modal-btn-text {
  font-size: 26rpx;
  font-weight: 650;
  white-space: nowrap;
}

@keyframes confirm-backdrop-fade {
  from { opacity: 0; }
  to { opacity: 1; }
}

@keyframes confirm-card-pop {
  from {
    opacity: 0;
    transform: translateY(14rpx) scale(0.96);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

@media (prefers-reduced-motion: reduce) {
  .confirm-modal-backdrop,
  .confirm-modal-card,
  .confirm-modal-btn {
    animation: none !important;
    transition: none;
  }
}
</style>
