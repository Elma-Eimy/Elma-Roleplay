<template>
  <view class="thought-container" :class="{ 'is-expanded': isThoughtExpanded, 'is-thinking': isThinking }">
    <view class="thought-header" @tap.stop="isThoughtExpanded = !isThoughtExpanded">
      <view class="thought-header-left">
        <view class="brain-spark" :class="{ 'is-thinking': isThinking }"></view>
        <text class="thought-title">{{ thoughtTitle }}</text>
      </view>
      <view class="thought-arrow" :class="{ 'is-up': isThoughtExpanded }">▾</view>
    </view>
    <text v-if="!isThoughtExpanded && isThinking && thoughtPreview" class="thought-preview">{{ thoughtPreview }}</text>
    <view v-if="isThoughtExpanded" class="thought-body">
      <rich-text class="thought-markdown-content" :nodes="renderedThought" />
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from "vue";
import { formatThoughtTitle, lastNonEmptyLine } from "@/utils/chatDisplay";

const props = defineProps<{
  thought: string;
  renderedThought: string;
  isStreaming: boolean;
  hasReply: boolean;
}>();

// 思考区默认折叠，仅显示计时与最后一行预览；时长只对本次实时生成的消息可知。
const isThoughtExpanded = ref(false);
const isThinking = computed(() => props.isStreaming && !props.hasReply);
const thoughtStartedAt = ref<number | null>(null);
const thoughtEndedAt = ref<number | null>(null);
const thoughtNow = ref(Date.now());
let thoughtTicker: ReturnType<typeof setInterval> | null = null;

const stopThoughtTicker = () => {
  if (thoughtTicker === null) return;
  clearInterval(thoughtTicker);
  thoughtTicker = null;
};

watch(
  [() => props.thought, () => props.hasReply, () => props.isStreaming],
  ([thought, hasReply, isStreaming]) => {
    if (isStreaming && thought && thoughtStartedAt.value === null) {
      thoughtStartedAt.value = Date.now();
    }
    if (thoughtStartedAt.value !== null && thoughtEndedAt.value === null && (hasReply || !isStreaming)) {
      thoughtEndedAt.value = Date.now();
    }
    if (isThinking.value && thoughtStartedAt.value !== null) {
      thoughtNow.value = Date.now();
      if (thoughtTicker === null) {
        thoughtTicker = setInterval(() => { thoughtNow.value = Date.now(); }, 1000);
      }
    } else {
      stopThoughtTicker();
    }
  },
  { immediate: true }
);

const thoughtTitle = computed(() => {
  const startedAt = thoughtStartedAt.value;
  const elapsedMs = startedAt === null
    ? null
    : (thoughtEndedAt.value ?? thoughtNow.value) - startedAt;
  return formatThoughtTitle({ isThinking: isThinking.value, elapsedMs });
});

const thoughtPreview = computed(() =>
  lastNonEmptyLine(props.thought).replace(/^[#>*\-\s]+/, "")
);

onUnmounted(() => {
  stopThoughtTicker();
});
</script>

<style scoped>
@import "./chatMessage.css";

/* ===== 推理思考容器 ===== */
.thought-container {
  background-color: var(--app-color-thought-bg, rgba(247, 249, 247, 0.72));
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  border-left: 4rpx solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  border-radius: 16rpx;
  margin-bottom: 20rpx;
  overflow: hidden;
  transition: all 0.2s linear;
}

.thought-container.is-expanded {
  background-color: var(--app-color-thought-expanded-bg, rgba(238, 246, 241, 0.82));
  border-left-color: var(--app-color-primary, #70ae9b);
}

.thought-container.is-thinking {
  border-left-color: var(--app-color-primary, #70ae9b);
  animation: thought-border-glow 2.2s ease-in-out infinite;
}

@keyframes thought-border-glow {
  0%, 100% {
    border-left-color: rgba(112, 174, 155, 0.45);
    box-shadow: inset 3rpx 0 0 rgba(112, 174, 155, 0.08);
  }
  50% {
    border-left-color: var(--app-color-primary, #70ae9b);
    box-shadow: inset 4rpx 0 12rpx rgba(112, 174, 155, 0.16);
  }
}

.thought-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16rpx 20rpx;
  cursor: pointer;
}

.thought-header-left {
  display: flex;
  align-items: center;
  gap: 12rpx;
}

.brain-spark {
  width: 10rpx;
  height: 10rpx;
  background-color: var(--app-color-text-muted, #a4aea9);
  border-radius: 50%;
}

.is-expanded .brain-spark,
.brain-spark.is-thinking {
  background-color: var(--app-color-primary, #70ae9b);
}

.brain-spark.is-thinking {
  animation: thought-pulse 1.2s ease-in-out infinite;
}

@keyframes thought-pulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 1; }
}

.thought-preview {
  display: block;
  padding: 0 20rpx 14rpx 42rpx;
  overflow: hidden;
  color: var(--app-color-text-muted, #89958f);
  font-size: 22rpx;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thought-title {
  font-size: 22rpx;
  color: var(--app-color-text-secondary, #7c8983);
  font-weight: 500;
}

.is-expanded .thought-title {
  color: var(--app-color-primary-strong, #4f8e7c);
  font-weight: 600;
}

.thought-arrow {
  font-size: 22rpx;
  color: var(--app-color-text-secondary, #7c8983);
  transition: transform 0.25s ease;
}

.thought-arrow.is-up {
  transform: rotate(180deg);
  color: var(--app-color-primary-strong, #4f8e7c);
}

.thought-body {
  padding: 0 20rpx 20rpx 20rpx;
  border-top: 1px solid rgba(0, 0, 0, 0.02);
}

.thought-markdown-content {
  font-size: 24rpx;
  line-height: 1.5;
  color: var(--app-color-text-secondary, #7c8983);
}

.thought-markdown-content :deep(.md-p) {
  margin: 6rpx 0;
  line-height: 1.5;
}

.thought-markdown-content :deep(.md-strong) {
  font-weight: 600;
  color: var(--app-color-text-primary, #26332e);
}

.thought-markdown-content :deep(.md-em) {
  font-style: italic;
}

@media (prefers-reduced-motion: reduce) {
  .thought-container.is-thinking,
  .brain-spark.is-thinking {
    animation: none !important;
  }

  .thought-arrow {
    transition: none;
  }
}
</style>
