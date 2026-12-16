<template>
  <view class="breakdown-card app-card">
    <view class="card-header">
      <view class="header-titles">
        <text class="section-eyebrow">{{ eyebrow }}</text>
        <text class="section-title">{{ title }}</text>
      </view>
      <text class="header-hint">点击筛选</text>
    </view>

    <view v-if="items.length === 0" class="empty-block">
      <text class="empty-text">{{ emptyText }}</text>
    </view>

    <view v-else class="list-stack">
      <view
        v-for="item in items"
        :key="item.key"
        class="row-item"
        :class="{ 'is-selected': selectedKey === item.key }"
        role="button"
        :aria-label="`筛选 ${item.label}`"
        tabindex="0"
        @tap="emit('toggle', item.key)"
        @keydown.enter.prevent="emit('toggle', item.key)"
        @keydown.space.prevent="emit('toggle', item.key)"
      >
        <view class="row-top">
          <view class="row-identity">
            <view
              class="row-dot"
              :style="{ backgroundColor: item.accentColor }"
            ></view>
            <text class="row-label">{{ item.label }}</text>
          </view>

          <view class="row-metrics">
            <text class="row-total">{{ formatCompactTokens(item.totalTokens) }}</text>
            <text class="row-share">{{ formatPercent(item.share, 0) }}</text>
          </view>
        </view>

        <view class="bar-track">
          <view
            class="bar-total"
            :style="{
              width: `${Math.max(4, Math.min(100, item.share * 100))}%`,
              backgroundColor: item.softColor,
            }"
          >
            <view
              class="bar-cached"
              :style="{
                width: `${Math.min(100, item.cacheHitRate * 100)}%`,
                backgroundColor: item.accentColor,
              }"
            ></view>
          </view>
        </view>

        <view class="row-sub">
          <text class="sub-text">{{ item.calls }} 次调用</text>
          <view class="sub-right">
            <text v-if="item.latencyMs !== null && item.latencyMs !== undefined" class="sub-text">
              均耗 {{ formatLatency(item.latencyMs) }}
            </text>
            <text class="hit-pill">缓存 {{ formatPercent(item.cacheHitRate, 1) }}</text>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import {
  formatCompactTokens,
  formatLatency,
  formatPercent,
} from "@/utils/dashboardLedger";

export interface BreakdownCardRow {
  key: string;
  label: string;
  calls: number;
  totalTokens: number;
  cacheHitRate: number;
  share: number;
  latencyMs?: number | null;
  accentColor: string;
  softColor: string;
}

defineProps<{
  eyebrow: string;
  title: string;
  emptyText: string;
  items: BreakdownCardRow[];
  selectedKey: string | null;
}>();

const emit = defineEmits<{
  toggle: [key: string];
}>();
</script>

<style scoped>
.breakdown-card {
  padding: 28rpx;
  display: flex;
  flex-direction: column;
  gap: 20rpx;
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

.header-hint {
  font-size: 20rpx;
  color: var(--app-color-text-muted, #68766f);
}

.list-stack {
  display: flex;
  flex-direction: column;
  gap: 14rpx;
}

.row-item {
  padding: 18rpx 20rpx;
  border-radius: var(--app-radius-sm, 16rpx);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background-color: var(--app-color-surface, #ffffff);
  display: flex;
  flex-direction: column;
  gap: 10rpx;
  cursor: pointer;
  transition:
    border-color var(--app-motion-fast, 160ms) ease,
    background-color var(--app-motion-fast, 160ms) ease,
    transform var(--app-motion-fast, 160ms) ease;
}

.row-item:active {
  transform: scale(0.99);
}

.row-item.is-selected {
  border-color: var(--app-color-primary-strong, #427a6a);
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.row-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.row-identity {
  display: flex;
  align-items: center;
  gap: 10rpx;
  min-width: 0;
  flex: 1;
}

.row-dot {
  width: 14rpx;
  height: 14rpx;
  border-radius: 50%;
  flex-shrink: 0;
}

.row-label {
  font-size: 26rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #26332e);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-metrics {
  display: flex;
  align-items: baseline;
  gap: 10rpx;
  flex-shrink: 0;
}

.row-total {
  font-family: var(--app-font-serif, Georgia, serif);
  font-size: 27rpx;
  font-weight: 700;
  color: var(--app-color-text-primary, #26332e);
  font-variant-numeric: tabular-nums;
}

.row-share {
  font-size: 21rpx;
  color: var(--app-color-text-muted, #68766f);
  font-variant-numeric: tabular-nums;
}

.bar-track {
  width: 100%;
  height: 12rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  overflow: hidden;
}

.bar-total {
  height: 100%;
  border-radius: 999rpx;
  overflow: hidden;
}

.bar-cached {
  height: 100%;
  border-radius: 999rpx;
}

.row-sub {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.sub-right {
  display: flex;
  align-items: center;
  gap: 12rpx;
}

.sub-text {
  font-size: 21rpx;
  color: var(--app-color-text-secondary, #64716b);
  font-variant-numeric: tabular-nums;
}

.hit-pill {
  padding: 3rpx 12rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 20rpx;
  font-weight: 600;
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
