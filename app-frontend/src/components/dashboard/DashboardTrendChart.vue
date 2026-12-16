<template>
  <view class="trend-card app-card">
    <view class="card-header">
      <view class="header-titles">
        <text class="section-eyebrow">DAILY RHYTHM</text>
        <text class="section-title">每日消耗画卷</text>
      </view>

      <view class="mode-switch">
        <view
          class="mode-pill"
          :class="{ 'is-active': chartMode === 'tokens' }"
          role="button"
          tabindex="0"
          @tap="chartMode = 'tokens'"
          @keydown.enter.prevent="chartMode = 'tokens'"
          @keydown.space.prevent="chartMode = 'tokens'"
        >
          <text class="mode-pill-text">消耗构成</text>
        </view>
        <view
          class="mode-pill"
          :class="{ 'is-active': chartMode === 'cache_rate' }"
          role="button"
          tabindex="0"
          @tap="chartMode = 'cache_rate'"
          @keydown.enter.prevent="chartMode = 'cache_rate'"
          @keydown.space.prevent="chartMode = 'cache_rate'"
        >
          <text class="mode-pill-text">命中率</text>
        </view>
      </view>
    </view>

    <!-- 选中日详览书签条 -->
    <view v-if="selectedPoint" class="bookmark-bar">
      <view class="bookmark-left">
        <text class="bookmark-date">{{ selectedPoint.date }}</text>
        <text class="bookmark-calls">{{ selectedPoint.calls }} 次调用</text>
      </view>

      <view v-if="chartMode === 'tokens'" class="bookmark-stats">
        <text class="bookmark-main">{{ formatExactTokens(selectedPoint.total_tokens) }} tok</text>
        <text class="bookmark-sub">
          缓存 {{ formatCompactTokens(selectedPoint.cached_tokens) }} · 新增 {{ formatCompactTokens(selectedPoint.uncached_prompt_tokens) }} · 输出 {{ formatCompactTokens(selectedPoint.completion_tokens) }}
        </text>
      </view>

      <view v-else class="bookmark-stats">
        <text class="bookmark-main">命中 {{ formatPercent(selectedPoint.cache_hit_rate, 1) }}</text>
        <text class="bookmark-sub">
          {{ formatCompactTokens(selectedPoint.cached_tokens) }} / {{ formatCompactTokens(selectedPoint.prompt_tokens) }} 输入
        </text>
      </view>
    </view>

    <view v-if="geometry.items.length === 0" class="trend-empty">
      <text class="trend-empty-text">当前区间暂无每日趋势数据</text>
    </view>

    <view v-else class="chart-stage">
      <view class="chart-guide-line is-top"></view>
      <view class="chart-guide-line is-mid"></view>
      <text v-if="chartMode === 'tokens' && geometry.maxTotalTokens > 0" class="guide-cap">
        峰值 {{ formatCompactTokens(geometry.maxTotalTokens) }}
      </text>
      <text v-else-if="chartMode === 'cache_rate'" class="guide-cap">100%</text>

      <scroll-view scroll-x class="bars-scroll" :show-scrollbar="false">
        <view class="bars-track" :class="{ 'is-dense': isDenseSeries }">
          <view
            v-for="(item, index) in geometry.items"
            :key="item.date"
            class="bar-col"
            :class="{
              'is-selected': index === activeIndex,
              'is-empty': !item.hasActivity,
            }"
            role="button"
            :aria-label="`${item.date} 详情`"
            tabindex="0"
            @tap="activeIndex = index"
            @keydown.enter.prevent="activeIndex = index"
            @keydown.space.prevent="activeIndex = index"
          >
            <view class="bar-plot-area">
              <view
                v-if="chartMode === 'tokens' && item.totalHeightPct > 0"
                class="bar-stack"
                :style="{ height: `${item.totalHeightPct}%` }"
              >
                <view
                  v-if="item.completionPct <= 0 && item.uncachedPct <= 0 && item.cachedPct <= 0"
                  class="stack-seg is-uncached"
                  :style="{ height: '100%' }"
                ></view>
                <view
                  v-if="item.completionPct > 0"
                  class="stack-seg is-completion"
                  :style="{ height: `${item.completionPct}%` }"
                ></view>
                <view
                  v-if="item.uncachedPct > 0"
                  class="stack-seg is-uncached"
                  :style="{ height: `${item.uncachedPct}%` }"
                ></view>
                <view
                  v-if="item.cachedPct > 0"
                  class="stack-seg is-cached"
                  :style="{ height: `${item.cachedPct}%` }"
                ></view>
              </view>

              <view
                v-else-if="chartMode === 'cache_rate' && item.rateHeightPct > 0"
                class="bar-rate"
                :style="{ height: `${item.rateHeightPct}%` }"
              ></view>

              <view v-else class="bar-idle-dot"></view>
            </view>

            <text class="bar-axis-label">
              {{ item.showAxisLabel || index === activeIndex ? item.label : "" }}
            </text>
          </view>
        </view>
      </scroll-view>
    </view>

    <view class="chart-legend">
      <template v-if="chartMode === 'tokens'">
        <view class="legend-chip">
          <view class="chip-dot is-cached"></view>
          <text class="chip-text">命中缓存</text>
        </view>
        <view class="legend-chip">
          <view class="chip-dot is-uncached"></view>
          <text class="chip-text">新增输入</text>
        </view>
        <view class="legend-chip">
          <view class="chip-dot is-completion"></view>
          <text class="chip-text">回复输出</text>
        </view>
      </template>
      <template v-else>
        <view class="legend-chip">
          <view class="chip-dot is-cached"></view>
          <text class="chip-text">每日 Prompt Caching 命中率（点击柱条可查看明细）</text>
        </view>
      </template>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { TokenUsageDailyPoint } from "@/types/dashboard";
import {
  computeDailyBarGeometry,
  formatCompactTokens,
  formatExactTokens,
  formatPercent,
} from "@/utils/dashboardLedger";

const props = defineProps<{
  points: TokenUsageDailyPoint[];
}>();

const chartMode = ref<"tokens" | "cache_rate">("tokens");
const activeIndex = ref(-1);

const geometry = computed(() =>
  computeDailyBarGeometry(props.points, chartMode.value),
);

const isDenseSeries = computed(() => props.points.length > 35);

watch(
  () => props.points,
  () => {
    activeIndex.value = geometry.value.defaultActiveIndex;
  },
  { immediate: true },
);

const selectedPoint = computed(() => {
  if (activeIndex.value < 0 || activeIndex.value >= props.points.length) {
    return null;
  }
  return props.points[activeIndex.value];
});
</script>

<style scoped>
.trend-card {
  padding: 28rpx 28rpx 24rpx;
  display: flex;
  flex-direction: column;
  gap: 20rpx;
  background-color: var(--app-color-surface-soft, rgba(255, 255, 255, 0.84));
  backdrop-filter: blur(18px);
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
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

.mode-switch {
  display: flex;
  align-items: center;
  padding: 5rpx;
  border-radius: var(--app-radius-pill, 999rpx);
  background-color: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.mode-pill {
  padding: 8rpx 20rpx;
  border-radius: var(--app-radius-pill, 999rpx);
  cursor: pointer;
  transition: background-color var(--app-motion-fast, 160ms) ease;
}

.mode-pill.is-active {
  background-color: var(--app-color-surface, #ffffff);
  box-shadow: 0 4rpx 12rpx rgba(45, 72, 62, 0.08);
}

.mode-pill-text {
  font-size: 22rpx;
  font-weight: 600;
  color: var(--app-color-text-secondary, #64716b);
}

.mode-pill.is-active .mode-pill-text {
  color: var(--app-color-primary-strong, #427a6a);
}

.bookmark-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12rpx;
  padding: 16rpx 20rpx;
  border-radius: var(--app-radius-sm, 16rpx);
  background-color: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.bookmark-left {
  display: flex;
  align-items: baseline;
  gap: 12rpx;
}

.bookmark-date {
  font-family: var(--app-font-serif, Georgia, serif);
  font-size: 25rpx;
  font-weight: 700;
  color: var(--app-color-text-primary, #26332e);
  font-variant-numeric: tabular-nums;
}

.bookmark-calls {
  font-size: 21rpx;
  color: var(--app-color-text-muted, #68766f);
}

.bookmark-stats {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2rpx;
}

.bookmark-main {
  font-size: 24rpx;
  font-weight: 700;
  color: var(--app-color-primary-strong, #427a6a);
  font-variant-numeric: tabular-nums;
}

.bookmark-sub {
  font-size: 20rpx;
  color: var(--app-color-text-secondary, #64716b);
  font-variant-numeric: tabular-nums;
}

.chart-stage {
  position: relative;
  padding-top: 26rpx;
}

.chart-guide-line {
  position: absolute;
  left: 0;
  right: 0;
  border-top: 1px dashed var(--app-color-border, rgba(38, 51, 46, 0.08));
  pointer-events: none;
}

.chart-guide-line.is-top {
  top: 26rpx;
}

.chart-guide-line.is-mid {
  top: 130rpx;
}

.guide-cap {
  position: absolute;
  top: 0;
  right: 0;
  font-size: 19rpx;
  color: var(--app-color-text-muted, #68766f);
  font-variant-numeric: tabular-nums;
}

.bars-scroll {
  width: 100%;
  white-space: nowrap;
}

.bars-track {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 8rpx;
  min-width: 100%;
  height: 248rpx;
  padding-top: 10rpx;
  box-sizing: border-box;
}

.bars-track.is-dense {
  display: inline-flex;
  width: max-content;
  justify-content: flex-start;
  gap: 10rpx;
}

.bar-col {
  flex: 1;
  min-width: 18rpx;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  gap: 10rpx;
  cursor: pointer;
}

.bars-track.is-dense .bar-col {
  flex: 0 0 22rpx;
}

.bar-plot-area {
  width: 100%;
  max-width: 28rpx;
  height: 196rpx;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  align-items: center;
  padding: 2rpx;
  border-radius: 10rpx;
  transition: background-color var(--app-motion-fast, 160ms) ease;
}

.bar-col.is-selected .bar-plot-area {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.bar-stack {
  width: 100%;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  border-radius: 8rpx;
  overflow: hidden;
  transition: transform var(--app-motion-fast, 160ms) ease, opacity var(--app-motion-fast, 160ms) ease;
}

.bar-col.is-selected .bar-stack,
.bar-col.is-selected .bar-rate {
  transform: scaleX(1.08);
  box-shadow: 0 6rpx 16rpx rgba(66, 122, 106, 0.22);
}

.stack-seg {
  width: 100%;
}

.stack-seg.is-cached {
  background-color: var(--app-color-primary-strong, #427a6a);
}

.stack-seg.is-uncached {
  background-color: var(--app-color-secondary, #8bb8dc);
}

.stack-seg.is-completion {
  background-color: var(--app-color-warning, #d69c4a);
}

.bar-rate {
  width: 100%;
  border-radius: 8rpx 8rpx 4rpx 4rpx;
  background: linear-gradient(
    180deg,
    var(--app-color-primary, #70ae9b) 0%,
    var(--app-color-primary-strong, #427a6a) 100%
  );
  transition: transform var(--app-motion-fast, 160ms) ease;
}

.bar-idle-dot {
  width: 8rpx;
  height: 6rpx;
  border-radius: 4rpx;
  background-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
}

.bar-axis-label {
  height: 24rpx;
  line-height: 24rpx;
  font-size: 18rpx;
  color: var(--app-color-text-muted, #68766f);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.bar-col.is-selected .bar-axis-label {
  color: var(--app-color-primary-strong, #427a6a);
  font-weight: 700;
}

.chart-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 20rpx;
  padding-top: 6rpx;
}

.legend-chip {
  display: flex;
  align-items: center;
  gap: 8rpx;
}

.chip-dot {
  width: 12rpx;
  height: 12rpx;
  border-radius: 4rpx;
}

.chip-dot.is-cached {
  background-color: var(--app-color-primary-strong, #427a6a);
}

.chip-dot.is-uncached {
  background-color: var(--app-color-secondary, #8bb8dc);
}

.chip-dot.is-completion {
  background-color: var(--app-color-warning, #d69c4a);
}

.chip-text {
  font-size: 20rpx;
  color: var(--app-color-text-muted, #68766f);
}

.trend-empty {
  padding: 56rpx 0;
  text-align: center;
}

.trend-empty-text {
  font-size: 24rpx;
  color: var(--app-color-text-muted, #68766f);
}

@media (max-width: 480px) {
  .bookmark-stats {
    align-items: flex-start;
  }
}
</style>
