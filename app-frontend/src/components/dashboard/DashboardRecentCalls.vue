<template>
  <view class="recent-card app-card">
    <view class="card-header">
      <view class="header-titles">
        <text class="section-eyebrow">RECENT LEDGER</text>
        <text class="section-title">近期调用流水</text>
      </view>
      <text class="header-count">最新 {{ calls.length }} 笔</text>
    </view>

    <view v-if="calls.length === 0" class="empty-block">
      <text class="empty-text">暂无符合条件的调用流水</text>
    </view>

    <view v-else class="calls-list">
      <view v-for="call in calls" :key="call.id" class="call-row">
        <view class="call-main">
          <view class="call-left">
            <view
              class="call-task-badge"
              :style="{ backgroundColor: getTaskMeta(call.task_type).softBg }"
            >
              <view
                class="call-dot"
                :style="{ backgroundColor: getTaskMeta(call.task_type).color }"
              ></view>
              <text
                class="call-task-name"
                :style="{ color: getTaskMeta(call.task_type).color }"
              >
                {{ getTaskMeta(call.task_type).label }}
              </text>
            </view>

            <text class="call-model">{{ call.model }}</text>
          </view>

          <text class="call-time">{{ formatRelativeTime(call.created_at) }}</text>
        </view>

        <view class="call-meta-row">
          <view class="call-story-wrap">
            <text v-if="call.session_title" class="call-story">
              {{ call.session_kind === "group" ? "群聊 · " : "故事 · " }}{{ call.session_title }}
            </text>
            <text v-else-if="call.session_id" class="call-story is-muted">
              已归档会话 #{{ call.session_id }}
            </text>
            <text v-else class="call-story is-muted">全局任务</text>

            <text v-if="call.is_stream" class="stream-tag">流式</text>
          </view>

          <view class="call-tokens-wrap">
            <template v-if="call.usage_source === 'reported'">
              <text class="token-chip">
                入 {{ formatCompactTokens(call.prompt_tokens) }}
                <text v-if="call.cached_tokens > 0" class="cache-inline">
                  （含缓存 {{ formatPercent(call.cache_hit_rate, 0) }}）
                </text>
              </text>
              <text class="token-chip">出 {{ formatCompactTokens(call.completion_tokens) }}</text>
            </template>
            <text v-else class="token-chip is-unavailable">服务端未上报用量</text>

            <text v-if="call.latency_ms !== null" class="latency-text">
              {{ formatLatency(call.latency_ms) }}
            </text>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import type { TokenUsageRecentCall } from "@/types/dashboard";
import {
  formatCompactTokens,
  formatLatency,
  formatPercent,
  formatRelativeTime,
  getTaskMeta,
} from "@/utils/dashboardLedger";

defineProps<{
  calls: TokenUsageRecentCall[];
}>();
</script>

<style scoped>
.recent-card {
  padding: 28rpx;
  display: flex;
  flex-direction: column;
  gap: 18rpx;
  background-color: var(--app-color-surface-soft, rgba(255, 255, 255, 0.84));
  backdrop-filter: blur(18px);
}

.card-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12rpx;
}

.header-titles {
  display: flex;
  flex-direction: column;
  gap: 2rpx;
}

.section-eyebrow {
  font-size: 18rpx;
  font-weight: 700;
  letter-spacing: 2rpx;
  color: var(--app-color-primary-strong, #427a6a);
}

.section-title {
  font-size: 31rpx;
  font-weight: 700;
  color: var(--app-color-text-primary, #26332e);
}

.header-count {
  font-size: 21rpx;
  color: var(--app-color-text-muted, #68766f);
}

.calls-list {
  display: flex;
  flex-direction: column;
}

.call-row {
  padding: 18rpx 4rpx;
  border-bottom: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  display: flex;
  flex-direction: column;
  gap: 10rpx;
}

.call-row:last-child {
  border-bottom: none;
  padding-bottom: 4rpx;
}

.call-main {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14rpx;
}

.call-left {
  display: flex;
  align-items: center;
  gap: 12rpx;
  min-width: 0;
  flex: 1;
}

.call-task-badge {
  display: inline-flex;
  align-items: center;
  gap: 8rpx;
  padding: 5rpx 14rpx;
  border-radius: 999rpx;
  flex-shrink: 0;
}

.call-dot {
  width: 10rpx;
  height: 10rpx;
  border-radius: 50%;
}

.call-task-name {
  font-size: 21rpx;
  font-weight: 650;
}

.call-model {
  font-size: 24rpx;
  font-weight: 600;
  color: var(--app-color-text-primary, #26332e);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.call-time {
  font-size: 21rpx;
  color: var(--app-color-text-muted, #68766f);
  flex-shrink: 0;
}

.call-meta-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10rpx;
}

.call-story-wrap {
  display: flex;
  align-items: center;
  gap: 10rpx;
  min-width: 0;
}

.call-story {
  font-size: 22rpx;
  color: var(--app-color-text-secondary, #64716b);
}

.call-story.is-muted {
  color: var(--app-color-text-muted, #68766f);
}

.stream-tag {
  padding: 2rpx 10rpx;
  border-radius: 8rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  font-size: 18rpx;
  color: var(--app-color-text-muted, #68766f);
}

.call-tokens-wrap {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10rpx;
}

.token-chip {
  padding: 4rpx 12rpx;
  border-radius: 10rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  font-size: 21rpx;
  color: var(--app-color-text-primary, #26332e);
  font-variant-numeric: tabular-nums;
}

.token-chip.is-unavailable {
  color: var(--app-color-text-muted, #68766f);
}

.cache-inline {
  color: var(--app-color-primary-strong, #427a6a);
  font-weight: 600;
}

.latency-text {
  font-size: 21rpx;
  color: var(--app-color-text-muted, #68766f);
  font-variant-numeric: tabular-nums;
}

.empty-block {
  padding: 36rpx 0;
  text-align: center;
}

.empty-text {
  font-size: 24rpx;
  color: var(--app-color-text-muted, #68766f);
}
</style>
