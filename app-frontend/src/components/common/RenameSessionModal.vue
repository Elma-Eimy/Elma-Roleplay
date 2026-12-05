<template>
  <view v-if="isOpen" class="rename-modal-backdrop" @tap="!saving && close()">
    <view class="rename-modal" role="dialog" :aria-label="heading" @tap.stop>
      <text class="modal-title">{{ heading }}</text>
      <input
        class="rename-input"
        v-model="inputValue"
        :maxlength="maxlength"
        :placeholder="placeholder"
        :disabled="saving"
        :focus="true"
        @confirm="save"
      />
      <view class="modal-actions">
        <button class="modal-btn cancel" :disabled="saving" @tap="close">取消</button>
        <button
          class="modal-btn save"
          :disabled="saving || !inputValue.trim()"
          @tap="save"
        >
          {{ saving ? "保存中…" : "保存" }}
        </button>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref, watch } from "vue";

const props = withDefaults(
  defineProps<{
    isOpen: boolean;
    title: string;
    heading?: string;
    placeholder?: string;
    maxlength?: number;
    saving?: boolean;
  }>(),
  {
    heading: "重命名分支",
    placeholder: "请输入新分支名称...",
    maxlength: 50,
    saving: false,
  }
);

const emit = defineEmits<{
  (e: "close"): void;
  (e: "save", newTitle: string): void;
}>();

const inputValue = ref("");

watch(
  () => props.isOpen,
  (newVal) => {
    if (newVal) {
      inputValue.value = props.title;
    }
  },
  { immediate: true }
);

const close = () => {
  if (props.saving) return;
  emit("close");
};

const save = () => {
  const trimmed = inputValue.value.trim();
  if (props.saving || !trimmed) return;
  emit("save", trimmed);
};
</script>

<style scoped>
.rename-modal-backdrop {
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  height: 100dvh;
  background-color: var(--app-color-mask, rgba(25, 37, 32, 0.42));
  backdrop-filter: blur(10px);
  z-index: 360;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 36rpx;
  box-sizing: border-box;
  animation: fadeIn 0.2s ease;
}

.rename-modal {
  width: 100%;
  max-width: 580rpx;
  background-color: var(--app-color-surface, #ffffff);
  border-radius: var(--app-radius-lg, 32rpx);
  padding: 40rpx 36rpx;
  display: flex;
  flex-direction: column;
  gap: 26rpx;
  box-shadow: var(--app-shadow-raised, 0 20rpx 52rpx rgba(45, 72, 62, 0.16));
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.modal-title {
  font-size: 32rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #26332e);
  text-align: center;
}

.rename-input {
  width: 100%;
  height: 82rpx;
  background-color: var(--app-color-background, #f7f9f7);
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  border-radius: 16rpx;
  padding: 0 22rpx;
  font-size: 28rpx;
  color: var(--app-color-text-primary, #26332e);
  box-sizing: border-box;
}

.rename-input:focus {
  border-color: var(--app-color-primary, #70ae9b);
  background-color: var(--app-color-surface, #ffffff);
}

.modal-actions {
  display: flex;
  justify-content: space-between;
  gap: 18rpx;
}

.modal-btn {
  flex: 1;
  margin: 0;
  height: 80rpx;
  line-height: 80rpx;
  border-radius: 999rpx;
  border: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 26rpx;
  font-weight: 600;
  transition: transform 0.15s ease, opacity 0.15s ease, background-color 0.2s ease;
}

.modal-btn::after {
  border: 0;
}

.modal-btn[disabled] {
  opacity: 0.45;
}

.modal-btn.cancel {
  background-color: var(--app-color-surface-muted, #f1f5f3);
  color: var(--app-color-text-secondary, #64716b);
}

.modal-btn.cancel:active {
  opacity: 0.84;
}

.modal-btn.save {
  background-color: var(--app-color-primary-strong, #427a6a);
  color: #ffffff;
}

.modal-btn.save:active {
  transform: scale(0.97);
}

@keyframes fadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

@media (prefers-reduced-motion: reduce) {
  .rename-modal-backdrop,
  .modal-btn {
    animation: none;
    transition: none;
  }
}
</style>
