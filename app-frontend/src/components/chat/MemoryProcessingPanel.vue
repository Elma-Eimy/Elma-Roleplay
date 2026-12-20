<template>
  <view class="memory-processing" :class="{ 'is-expanded': isExpanded, 'is-alert': isAlertState }">
    <view class="compact-bar" @tap="expanded = !expanded">
      <view class="status-leading">
        <view class="status-dot" :class="statusDotClass"></view>
        <text class="status-title">{{ compactTitle }}</text>
        <text class="expand-chevron" :class="{ 'is-open': isExpanded }">▾</text>
      </view>
      <view class="status-actions" @tap.stop>
        <view
          class="extract-pill"
          :class="{ 'is-disabled': busy || USE_MOCK }"
          role="button"
          :aria-disabled="busy || USE_MOCK"
          @tap="!(busy || USE_MOCK) && extract()"
        >
          <text class="extract-pill-text">{{ submitting ? "提交中…" : "提取" }}</text>
        </view>
      </view>
    </view>

    <view v-if="isExpanded" class="expanded-body">
      <text v-if="state && state.pending_count > 0" class="status-detail">
        还有 {{ state.pending_count }} 项任务排队中，完成后会自动更新。
      </text>
      <text v-if="reason" class="status-detail">{{ reason }}</text>
      <text v-if="state?.status === 'completed' && state.last_completed_at && !error" class="status-detail">
        任务完成不一定新增记忆，重复内容会自动合并。
      </text>
      <text v-if="completedTime" class="status-detail">最近完成：{{ completedTime }}</text>
      <text v-if="error" class="status-error">{{ error }}</text>
      <text v-if="USE_MOCK" class="status-detail">离线模式不执行记忆提取</text>
      <view class="expanded-footer">
        <view
          class="refresh-pill"
          :class="{ 'is-disabled': loading || submitting }"
          role="button"
          @tap="!(loading || submitting) && refresh()"
        >
          <text class="refresh-pill-text">{{ loading ? "刷新中…" : "刷新状态" }}</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { USE_MOCK } from "@/api/config";
import { useMemoryProcessing } from "@/composables/useMemoryProcessing";

const props = defineProps<{ sessionId: number | null }>();
const emit = defineEmits<{ (e: "completed"): void }>();
const { state, loading, submitting, error, busy, refresh, extract } = useMemoryProcessing(
  () => props.sessionId,
  () => emit("completed")
);

const expanded = ref(false);
const isAlertState = computed(() =>
  !!error.value || state.value?.status === "failed" || state.value?.status === "retrying"
);
const isExpanded = computed(() => expanded.value || isAlertState.value);

const statusDotClass = computed(() => {
  if (error.value || state.value?.status === "failed") return "is-danger";
  if (state.value?.status === "retrying") return "is-warning";
  if ((state.value?.processing_count ?? 0) > 0 || (state.value?.pending_count ?? 0) > 0 || state.value?.status === "pending") {
    return "is-busy";
  }
  return "is-ok";
});

const compactTitle = computed(() => {
  if (error.value) return "记忆进度暂不可用";
  if (!state.value) return "正在同步记忆状态…";
  if (state.value.status === "retrying") return "部分记忆等待重试";
  if (state.value.processing_count > 0) return "正在提纯记忆…";
  if (state.value.pending_count > 0 || state.value.status === "pending") {
    return `记忆已排队 · ${state.value.pending_count || 1} 项`;
  }
  if (state.value.status === "failed") return "部分记忆未能处理";
  return state.value.last_completed_at ? "记忆已同步" : "记忆自动监听中";
});

const reason = computed(() => {
  const codes = state.value?.error_codes || [];
  if (codes.includes("sources_changed")) return "对话来源已变化，旧候选已取消。可重新提取有效对话。";
  if (codes.includes("invalid_extraction_output")) return "模型返回内容未通过校验，系统会自动重试。";
  if (codes.includes("extraction_failed")) return "模型提取暂未成功，系统会自动重试。";
  if (codes.includes("MemoryDecisionDeferred")) return "记忆关系判断暂未完成，系统会自动重试。";
  if (codes.some(code => ["ConnectionError", "TimeoutError", "APITimeoutError", "APIConnectionError"].includes(code))) {
    return "处理所需的服务连接失败或超时，系统会自动重试。";
  }
  if (state.value?.status === "retrying") return "暂未完成处理，系统会自动重试，无需重复提取。";
  if (state.value?.status === "failed") return "任务已取消，请确认当前故事后重新提取。";
  return "";
});

const completedTime = computed(() => {
  const value = state.value?.last_completed_at;
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
});
</script>

<style scoped>
.memory-processing {
  display: flex;
  flex-direction: column;
  padding: 10rpx 18rpx;
  border-radius: 18rpx;
  background-color: var(--app-color-surface-soft, rgba(255, 255, 255, 0.72));
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.memory-processing.is-alert {
  border-color: rgba(217, 101, 93, 0.28);
  background-color: rgba(217, 101, 93, 0.06);
}

.compact-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
  min-height: 44rpx;
}

.status-leading {
  display: flex;
  align-items: center;
  gap: 10rpx;
  min-width: 0;
  flex: 1;
}

.status-dot {
  width: 10rpx;
  height: 10rpx;
  border-radius: 50%;
  flex-shrink: 0;
  background-color: var(--app-color-primary, #70ae9b);
}

.status-dot.is-busy {
  background-color: var(--app-color-primary, #70ae9b);
  animation: statusPulse 1.2s ease-in-out infinite;
}

.status-dot.is-warning {
  background-color: var(--app-color-warning, #d69c4a);
}

.status-dot.is-danger {
  background-color: var(--app-color-danger, #d9655d);
}

@keyframes statusPulse {
  0%, 100% { opacity: 0.4; transform: scale(0.9); }
  50% { opacity: 1; transform: scale(1.1); }
}

.status-title {
  font-size: 22rpx;
  font-weight: 560;
  color: var(--app-color-text-secondary, #64716b);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.expand-chevron {
  font-size: 20rpx;
  color: var(--app-color-text-muted, #68766f);
  transition: transform 0.18s ease;
}

.expand-chevron.is-open {
  transform: rotate(180deg);
}

.status-actions {
  display: flex;
  align-items: center;
  gap: 8rpx;
  flex-shrink: 0;
}

.extract-pill,
.refresh-pill {
  height: 42rpx;
  padding: 0 18rpx;
  border-radius: 999rpx;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.refresh-pill {
  background-color: var(--app-color-surface, #ffffff);
}

.extract-pill.is-disabled,
.refresh-pill.is-disabled {
  opacity: 0.45;
  pointer-events: none;
}

.extract-pill-text {
  font-size: 21rpx;
  font-weight: 600;
  color: var(--app-color-primary-strong, #427a6a);
  white-space: nowrap;
}

.refresh-pill-text {
  font-size: 21rpx;
  font-weight: 560;
  color: var(--app-color-text-secondary, #64716b);
  white-space: nowrap;
}

.expanded-body {
  display: flex;
  flex-direction: column;
  gap: 8rpx;
  padding-top: 10rpx;
  margin-top: 8rpx;
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.status-detail,
.status-error {
  font-size: 21rpx;
  line-height: 1.55;
  color: var(--app-color-text-secondary, #64716b);
  overflow-wrap: anywhere;
}

.status-error {
  color: var(--app-color-danger, #d9655d);
}

.expanded-footer {
  display: flex;
  justify-content: flex-end;
  padding-top: 4rpx;
}

@media (prefers-reduced-motion: reduce) {
  .status-dot.is-busy { animation: none; }
  .expand-chevron { transition: none; }
}
</style>
