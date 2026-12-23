<template>
  <view
    class="input-area-wrapper"
    :class="{ 'is-android': isAndroid }"
    :style="wrapperStyle"
  >
    <view v-if="$slots && ($slots['toolbar-extra'] || $slots['toolbar-right'])" class="reasoning-toggle-row">
      <view class="composer-toolbar-leading">
        <view
          v-if="showModelSettings"
          class="reasoning-toggle-btn"
          :class="{ 'is-reasoning': useReasoning }"
          role="button"
          :aria-label="`模型与生成设置：${modelSummary}`"
          tabindex="0"
          @tap="emit('open-model-settings')"
          @keydown.enter.prevent="emit('open-model-settings')"
          @keydown.space.prevent="emit('open-model-settings')"
        >
          <image
            class="reasoning-icon"
            :src="
              useReasoning
                ? '/static/icons/chat_sparkle_active.svg'
                : '/static/icons/chat_sparkle.svg'
            "
            mode="aspectFit"
          />
          <text class="reasoning-label">
            {{ modelSummary }}
          </text>
          <text class="reasoning-caret" aria-hidden="true">▾</text>
        </view>
        <slot name="toolbar-extra" />
      </view>
      <view class="composer-toolbar-trailing">
        <slot name="toolbar-right" />
      </view>
    </view>

    <view
      class="input-area"
      :class="{
        'is-focused': isFocused,
        'is-generating': isGenerating,
        'has-inline-model': showModelSettings && !($slots && ($slots['toolbar-extra'] || $slots['toolbar-right'])),
      }"
    >
      <view
        v-if="showModelSettings && !($slots && ($slots['toolbar-extra'] || $slots['toolbar-right']))"
        class="reasoning-toggle-btn reasoning-toggle-btn-inline"
        :class="{ 'is-reasoning': useReasoning }"
        role="button"
        :aria-label="`模型与生成设置：${modelSummary}`"
        tabindex="0"
        @tap="emit('open-model-settings')"
        @keydown.enter.prevent="emit('open-model-settings')"
        @keydown.space.prevent="emit('open-model-settings')"
      >
        <image
          class="reasoning-icon"
          :src="
            useReasoning
              ? '/static/icons/chat_sparkle_active.svg'
              : '/static/icons/chat_sparkle.svg'
          "
          mode="aspectFit"
        />
        <text class="reasoning-caret" aria-hidden="true">▾</text>
      </view>
      <textarea
        class="chat-input"
        :value="modelValue"
        :placeholder="placeholderText"
        :auto-height="true"
        :maxlength="maxlength"
        :disabled="disabled"
        :adjust-position="false"
        :cursor-spacing="0"
        :confirm-hold="true"
        confirm-type="send"
        @input="handleInput"
        @confirm="!disabled && !sendDisabled && !isGenerating && emit('send')"
        @focus="emit('focus-change', true)"
        @blur="emit('focus-change', false)"
        @linechange="emit('line-change')"
      />
      <view
        v-if="isGenerating && canStop"
        class="send-btn is-stop"
        :class="{ 'is-stopping': stopping }"
        role="button"
        aria-label="停止生成"
        :aria-disabled="stopping"
        tabindex="0"
        @tap="!stopping && emit('stop')"
        @keydown.enter.prevent="!stopping && emit('stop')"
        @keydown.space.prevent="!stopping && emit('stop')"
      >
        <view class="stop-square"></view>
      </view>
      <view
        v-else
        class="send-btn"
        :class="{
          'is-active': !disabled && !sendDisabled && !isGenerating && modelValue.trim().length > 0,
          'is-generating': isGenerating,
        }"
        role="button"
        aria-label="发送消息"
        :aria-disabled="disabled || sendDisabled || isGenerating"
        tabindex="0"
        @tap="!disabled && !sendDisabled && !isGenerating && emit('send')"
        @keydown.enter.prevent="!disabled && !sendDisabled && !isGenerating && emit('send')"
        @keydown.space.prevent="!disabled && !sendDisabled && !isGenerating && emit('send')"
      >
        <view v-if="isGenerating" class="send-busy-dots">
          <view class="busy-dot"></view>
          <view class="busy-dot delay-1"></view>
          <view class="busy-dot delay-2"></view>
        </view>
        <image
          v-else
          class="send-icon"
          src="/static/icons/chat_send.svg"
          mode="aspectFit"
        />
      </view>
    </view>

    <view
      class="keyboard-spacer"
      :style="{ height: `${keyboardHeight}px` }"
    ></view>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import type { CSSProperties } from "vue";

const props = withDefaults(defineProps<{
  modelValue: string;
  useReasoning: boolean;
  modelSummary: string;
  isFocused: boolean;
  isAndroid: boolean;
  keyboardHeight: number;
  wrapperStyle: CSSProperties;
  isGenerating?: boolean;
  canStop?: boolean;
  stopping?: boolean;
  disabled?: boolean;
  sendDisabled?: boolean;
  maxlength?: number;
  showModelSettings?: boolean;
  characterName?: string;
  placeholder?: string;
}>(), {
  isGenerating: false,
  canStop: false,
  stopping: false,
  disabled: false,
  sendDisabled: false,
  maxlength: -1,
  showModelSettings: true,
  characterName: "",
  placeholder: "",
});

const placeholderText = computed(() => {
  if (!props.isGenerating) return props.placeholder?.trim() || "写下接下来的故事…";
  const name = props.characterName?.trim();
  return name && name !== "Unknown" ? `${name} 正在回应…` : "正在回应…";
});

const emit = defineEmits<{
  (event: "update:modelValue", value: string): void;
  (event: "open-model-settings"): void;
  (event: "focus-change", focused: boolean): void;
  (event: "line-change"): void;
  (event: "send"): void;
  (event: "stop"): void;
}>();

const handleInput = (event: Event) => {
  const inputEvent = event as unknown as { detail: { value: string } };
  emit("update:modelValue", inputEvent.detail.value);
};
</script>

<style scoped>
.input-area-wrapper {
  position: relative;
  z-index: 10;
  padding:
    10rpx
    28rpx
    calc(env(safe-area-inset-bottom, 16rpx) + 18rpx);
  background: linear-gradient(
    180deg,
    transparent 0%,
    var(--app-color-background, #f8faf7) 100%
  );
}

.input-area-wrapper.is-android {
  background: linear-gradient(
    180deg,
    transparent 0%,
    var(--app-color-background, #f8faf7) 24%
  );
}

.reasoning-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
  margin-bottom: 10rpx;
  padding: 0 6rpx;
}

.composer-toolbar-leading {
  display: flex;
  align-items: center;
  gap: 10rpx;
  min-width: 0;
  flex: 1;
}

.composer-toolbar-trailing {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10rpx;
  flex-shrink: 0;
}

.reasoning-toggle-btn {
  display: inline-flex;
  align-items: center;
  min-width: 0;
  max-width: 100%;
  min-height: 46rpx;
  gap: 7rpx;
  padding: 0 16rpx;
  border-radius: var(--app-radius-pill, 999rpx);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background-color: var(--app-color-surface-soft, rgba(255, 255, 255, 0.56));
  transition:
    transform var(--app-motion-normal, 0.25s) cubic-bezier(0.16, 1, 0.3, 1),
    background-color var(--app-motion-normal, 0.25s),
    border-color var(--app-motion-normal, 0.25s);
}

.reasoning-toggle-btn:active {
  transform: scale(0.95);
}

.reasoning-toggle-btn.is-reasoning {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  border-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
}

.reasoning-icon {
  filter: var(--app-icon-filter, none);
  width: 24rpx;
  height: 24rpx;
  flex-shrink: 0;
}

.reasoning-label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 21rpx;
  font-weight: 600;
  color: var(--app-color-text-secondary, #7c8983);
  line-height: 1.3;
}

.reasoning-caret {
  flex-shrink: 0;
  font-size: 18rpx;
  line-height: 1;
  color: var(--app-color-text-muted, #7c8983);
  margin-left: -2rpx;
}

.reasoning-toggle-btn.is-reasoning .reasoning-label {
  color: var(--app-color-primary-strong, #4f8e7c);
}

.reasoning-toggle-btn-inline {
  position: relative;
  flex: 0 0 68rpx;
  width: 68rpx;
  height: 68rpx;
  min-height: 68rpx;
  justify-content: center;
  align-self: flex-end;
  gap: 3rpx;
  margin-right: 14rpx;
  padding: 0;
  border-color: transparent;
  background-color: transparent;
}

.reasoning-toggle-btn-inline::after {
  content: "";
  position: absolute;
  inset: -10rpx;
}

.reasoning-toggle-btn-inline .reasoning-icon {
  width: 28rpx;
  height: 28rpx;
}

.reasoning-toggle-btn-inline .reasoning-caret {
  font-size: 16rpx;
}

.input-area.has-inline-model {
  padding-left: 7rpx;
}

.input-area {
  display: flex;
  align-items: flex-end;
  padding: 7rpx 7rpx 7rpx 26rpx;
  border: 1px solid var(--app-color-border, rgba(255, 255, 255, 0.78));
  border-radius: 42rpx;
  background-color: var(--app-color-surface-translucent, rgba(255, 255, 255, 0.92));
  box-shadow: var(--app-shadow-soft, 0 12rpx 36rpx rgba(45, 72, 62, .08));
  transition:
    background-color var(--app-motion-normal, 0.25s),
    border-color var(--app-motion-normal, 0.25s),
    box-shadow var(--app-motion-normal, 0.25s);
}

.input-area.is-focused {
  background-color: var(--app-color-surface, #ffffff);
  border-color: var(--app-color-primary, #70ae9b);
  box-shadow:
    var(--app-shadow-raised, 0 18rpx 46rpx rgba(45, 72, 62, 0.15)),
    0 0 0 4rpx var(--app-color-primary-soft, rgba(112, 174, 155, 0.1));
}

.chat-input {
  flex: 1;
  min-width: 0;
  min-height: 48rpx;
  max-height: 200rpx;
  padding: 14rpx 0;
  font-size: 28rpx;
  color: var(--app-color-text-primary, #26332e);
  line-height: 1.5;
  height: auto;
  overflow-y: auto !important;
}

.send-btn {
  position: relative;
  width: 68rpx;
  height: 68rpx;
  border-radius: 50%;
  background-color: rgba(124, 137, 131, 0.1);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-left: 16rpx;
  transition:
    transform var(--app-motion-normal, 0.25s) cubic-bezier(0.16, 1, 0.3, 1),
    background-color var(--app-motion-normal, 0.25s);
}

.send-btn::after {
  content: "";
  position: absolute;
  inset: -10rpx;
}

.send-btn:focus-visible,
.reasoning-toggle-btn:focus-visible {
  outline: 3rpx solid var(--app-focus-ring, rgba(66, 122, 106, 0.3));
  outline-offset: 3rpx;
}

.send-btn.is-active {
  background-color: var(--app-color-primary-strong, #427a6a);
  box-shadow: var(--app-shadow-soft, 0 8rpx 20rpx rgba(45, 72, 62, 0.18));
}

.send-btn.is-active:active {
  transform: scale(0.92);
  background-color: var(--app-color-primary-strong, #4f8e7c);
}

.send-btn.is-active .send-icon {
  filter: brightness(0) invert(1);
}

.send-btn.is-generating {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.send-btn.is-stop {
  background-color: rgba(217, 101, 93, 0.14);
  border: 1px solid rgba(217, 101, 93, 0.28);
}

.send-btn.is-stop:active {
  transform: scale(0.92);
  background-color: rgba(217, 101, 93, 0.24);
}

.send-btn.is-stopping {
  opacity: 0.5;
}

.stop-square {
  width: 22rpx;
  height: 22rpx;
  border-radius: 6rpx;
  background-color: var(--app-color-danger, #d9655d);
}

.send-busy-dots {
  display: flex;
  align-items: center;
  gap: 5rpx;
}

.busy-dot {
  width: 7rpx;
  height: 7rpx;
  border-radius: 50%;
  background-color: var(--app-color-primary-strong, #4f8e7c);
  animation: busy-pulse 1.1s ease-in-out infinite;
}

.busy-dot.delay-1 {
  animation-delay: 0.18s;
}

.busy-dot.delay-2 {
  animation-delay: 0.36s;
}

@keyframes busy-pulse {
  0%, 100% { opacity: 0.35; transform: scale(0.85); }
  50% { opacity: 1; transform: scale(1.1); }
}

.send-icon {
  width: 36rpx;
  height: 36rpx;
}

.keyboard-spacer {
  transition: height 0.1s ease-out;
}

@media (orientation: landscape) and (max-height: 500px) {
  .input-area-wrapper { padding: 4px 16px calc(env(safe-area-inset-bottom, 0px) + 6px); }
  .input-area { padding: 4px 4px 4px 16px; border-radius: 24px; }
  .input-area.has-inline-model { padding-left: 4px; }
  .reasoning-toggle-btn-inline, .send-btn { width: 38px; height: 38px; min-height: 38px; flex-basis: 38px; }
  .chat-input { font-size: 16px; padding: 7px 0; min-height: 24px; max-height: 82px; }
}
</style>
