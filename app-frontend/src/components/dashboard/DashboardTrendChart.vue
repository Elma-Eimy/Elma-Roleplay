<template>
  <view class="trend app-card">
    <view class="topline header-row">
      <view class="heading">
        <text class="title">每日趋势</text>
        <text class="subtitle">{{
          chartMode === "tokens" ? "按日统计 Token 构成" : "缓存命中占总输入的比例"
        }}</text>
      </view>
      <view class="switch">
        <button
          v-for="mode in modes"
          :key="mode.id"
          :class="{ picked: mode.id === chartMode }"
          :aria-pressed="mode.id === chartMode"
          @tap="chartMode = mode.id"
        >
          {{ mode.name }}
        </button>
      </view>
    </view>

    <view v-if="allowPaging && points.length > pageSize" class="paging">
      <button :disabled="start === 0" aria-label="更早的日期" @tap="move(-1)">‹</button>
      <text class="paging-range">{{ windowPoints[0].date }} — {{ windowPoints[windowPoints.length - 1].date }}</text>
      <button :disabled="end === points.length" aria-label="更近的日期" @tap="move(1)">›</button>
    </view>

    <view v-if="selected" class="day">
      <view class="topline day-head">
        <view class="day-title">
          <text class="day-date">{{ selected.date }}</text>
          <text class="day-calls">{{ selected.calls }} 次</text>
        </view>
        <text class="day-value" :class="{ 'is-rate': chartMode === 'cache_rate' && selected.prompt_tokens > 0 }">
          {{ dayValue }}
        </text>
      </view>

      <view v-if="chartMode === 'tokens'" class="detail">
        <text class="detail-item"><text class="dot dot-hit">●</text> 命中 {{ formatCompactTokens(selected.cached_tokens) }}</text>
        <text class="detail-item"><text class="dot dot-miss">●</text> 未命中 {{ formatCompactTokens(selected.uncached_prompt_tokens) }}</text>
        <text class="detail-item"><text class="dot dot-out">●</text> 输出 {{ formatCompactTokens(selected.completion_tokens) }}</text>
      </view>

      <template v-else-if="selected.prompt_tokens > 0">
        <view class="day-rate-track">
          <view
            class="day-rate-fill"
            :style="{ width: Math.min(100, Math.max(0, selected.cache_hit_rate * 100)) + '%' }"
          ></view>
        </view>
        <view class="detail detail-rate">
          <text class="detail-item">
            <text class="dot dot-hit">●</text> 缓存命中 {{ formatCompactTokens(selected.cached_tokens) }} / 总输入 {{ formatCompactTokens(selected.prompt_tokens) }}
          </text>
          <text class="detail-item detail-muted">
            未命中 {{ formatCompactTokens(selected.uncached_prompt_tokens) }}
          </text>
        </view>
      </template>

      <text v-else class="detail-empty">当日无输入 Token 记录</text>
    </view>

    <view v-if="selected" class="plot-wrap">
      <view class="plot-stage" :style="{ height: plotHeight + 'px' }">
        <view class="plot-guides" aria-hidden="true">
          <view class="guide guide-top">
            <text class="guide-label">{{ topGuideLabel }}</text>
            <view class="guide-line is-dashed"></view>
          </view>
          <view class="guide guide-mid">
            <text class="guide-label">{{ midGuideLabel }}</text>
            <view class="guide-line is-dashed"></view>
          </view>
          <view class="guide guide-bottom">
            <text class="guide-label">{{ bottomGuideLabel }}</text>
            <view class="guide-line is-solid"></view>
          </view>
        </view>

        <view class="plot" :class="{ 'is-sparse': windowPoints.length <= 3 }">
          <view
            v-for="(item, i) in geometry.items"
            :key="item.date"
            class="column"
            :class="{ focused: active === i }"
            role="button"
            :aria-label="item.date + ' 详情'"
            :aria-pressed="active === i"
            tabindex="0"
            @tap="active = i"
            @keydown.enter.prevent="active = i"
            @keydown.space.prevent="active = i"
          >
            <template v-if="chartMode === 'tokens'">
              <view
                v-if="item.totalHeightPct"
                class="bar"
                :style="{ height: item.totalHeightPct + '%' }"
              >
                <view class="out" :style="{ height: item.completionPct + '%' }"></view>
                <view class="miss" :style="{ height: item.uncachedPct + '%' }"></view>
                <view class="hit" :style="{ height: item.cachedPct + '%' }"></view>
              </view>
            </template>

            <template v-else-if="windowPoints[i].prompt_tokens > 0">
              <view
                class="rate-bar"
                :class="{ 'is-zero': item.rateHeightPct === 0 }"
                :style="{ height: item.rateHeightPct + '%' }"
              ></view>
              <view class="anchor" :style="{ bottom: item.rateHeightPct + '%' }">
                <view v-if="lines[i]" class="segment" :style="lines[i]"></view>
                <view class="node"></view>
              </view>
            </template>
          </view>
        </view>
      </view>

      <view class="axis">
        <text v-for="tick in ticks" :key="tick">{{ geometry.items[tick].label }}</text>
      </view>
    </view>
    <text v-else class="empty-trend">暂无每日用量</text>

    <view class="foot">
      <view class="foot-item">
        <text class="foot-label">活跃</text>
        <text class="foot-val">{{ summary.active_days }} 天</text>
      </view>
      <view class="foot-item">
        <text class="foot-label">平均耗时</text>
        <text class="foot-val">{{ formatLatency(summary.avg_latency_ms) }}</text>
      </view>
      <view v-if="summary.peak_day" class="foot-item">
        <text class="foot-label">峰值</text>
        <text class="foot-val">{{ formatShortDateLabel(summary.peak_day.date) }} · {{ formatCompactTokens(summary.peak_day.total_tokens) }}</text>
      </view>
    </view>
    <text v-if="summary.reasoning_tokens" class="note">
      本期输出含 {{ formatExactTokens(summary.reasoning_tokens) }} 个推理 Token
    </text>
  </view>
</template>

<script setup lang="ts">
import { computed, getCurrentInstance, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import type { TokenUsageDailyPoint, TokenUsageSummary } from "@/types/dashboard";
import {
  clampWindowEnd,
  computeDailyBarGeometry,
  formatCompactTokens,
  formatExactTokens,
  formatLatency,
  formatPercent,
  formatShortDateLabel,
} from "@/utils/dashboardLedger";

const props = withDefaults(
  defineProps<{
    points: TokenUsageDailyPoint[];
    summary: TokenUsageSummary;
    windowSize?: number;
    allowPaging?: boolean;
  }>(),
  {
    windowSize: 15,
    allowPaging: true,
  },
);
const modes = [
  { id: "tokens", name: "用量" },
  { id: "cache_rate", name: "命中率" },
] as const;
const chartMode = ref<"tokens" | "cache_rate">("tokens");
const pageSize = computed(() => Math.max(1, props.windowSize));
const end = ref(props.points.length);
const start = computed(() => Math.max(0, end.value - pageSize.value));
const windowPoints = computed(() => props.points.slice(start.value, end.value));
const geometry = computed(() => computeDailyBarGeometry(windowPoints.value, chartMode.value));
const active = ref(geometry.value.defaultActiveIndex);
const selected = computed(() => windowPoints.value[active.value]);
const dayValue = computed(() => {
  const point = selected.value;
  if (!point?.calls) return "无调用";
  if (chartMode.value === "cache_rate") {
    return point.prompt_tokens ? formatPercent(point.cache_hit_rate) : "无输入数据";
  }
  return point.total_tokens ? formatExactTokens(point.total_tokens) + " Tokens" : "无用量明细";
});

const topGuideLabel = computed(() =>
  chartMode.value === "tokens" ? formatCompactTokens(geometry.value.maxTotalTokens) : "100%",
);
const midGuideLabel = computed(() => {
  if (chartMode.value === "cache_rate") return "50%";
  const max = geometry.value.maxTotalTokens;
  return max >= 2 ? formatCompactTokens(Math.round(max / 2)) : "";
});
const bottomGuideLabel = computed(() => (chartMode.value === "cache_rate" ? "0%" : "0"));

function move(direction: number) {
  end.value = clampWindowEnd(
    props.points.length,
    end.value,
    pageSize.value,
    direction < 0 ? -1 : 1,
  );
}
watch(() => props.points, (points) => { end.value = points.length; });
watch(pageSize, () => { end.value = props.points.length; });
watch(windowPoints, () => { active.value = geometry.value.defaultActiveIndex; });

const ticks = computed(() => {
  const count = windowPoints.value.length;
  if (count === 0) return [];
  if (count <= 7) {
    return Array.from({ length: count }, (_, i) => i);
  }
  const size = Math.min(5, count);
  const raw = Array.from({ length: size }, (_, i) =>
    Math.round((i * (count - 1)) / Math.max(size - 1, 1)),
  );
  return Array.from(new Set(raw));
});

const plotHeight = 124;
const width = ref(0);
const instance = getCurrentInstance();
function measure() {
  nextTick(() => {
    if (!instance?.proxy) return;
    uni.createSelectorQuery().in(instance.proxy).select(".plot").boundingClientRect((rect) => {
      if (rect && !Array.isArray(rect)) width.value = rect.width || 0;
    }).exec();
  });
}
onMounted(() => {
  measure();
  uni.onWindowResize?.(measure);
});
onUnmounted(() => uni.offWindowResize?.(measure));
watch([windowPoints, chartMode], measure);

const lines = computed(() => {
  const items = windowPoints.value;
  if (!width.value || !items.length) return items.map(() => null);
  const stepX = width.value / items.length;
  return items.map((p, i) => {
    if (!p.prompt_tokens) return null;
    let nextIdx = -1;
    for (let j = i + 1; j < items.length; j += 1) {
      if (items[j].prompt_tokens > 0) {
        nextIdx = j;
        break;
      }
    }
    if (nextIdx === -1) return null;
    const next = items[nextIdx];
    const dx = (nextIdx - i) * stepX;
    const dy = (p.cache_hit_rate - next.cache_hit_rate) * plotHeight;
    return {
      width: Math.hypot(dx, dy) + "px",
      transform: "rotate(" + Math.atan2(dy, dx) + "rad)",
    };
  });
});
</script>

<style scoped>
.trend {
  padding: 18px;
  color: var(--app-color-text-secondary);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  background-color: var(--app-color-surface, #ffffff);
  --hit: var(--app-color-primary-strong, #427a6a);
  --hit-bar-top: rgba(66, 122, 106, 0.30);
  --hit-bar-bottom: rgba(66, 122, 106, 0.05);
  --hit-bar-top-active: rgba(66, 122, 106, 0.44);
  --hit-bar-bottom-active: rgba(66, 122, 106, 0.10);
  --miss: #86a9c5;
  --out: #dca656;
}
.topline,
.detail,
.axis,
.paging,
.foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}
.header-row {
  align-items: flex-start;
  flex-wrap: nowrap;
}
.heading {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.title {
  font: 700 18px/1.25 var(--app-font-serif, serif);
  color: var(--app-color-text-primary);
}
.subtitle {
  font-size: 12px;
  color: var(--app-color-text-muted);
}
.switch {
  display: flex;
  flex-shrink: 0;
  padding: 3px;
  border-radius: 999rpx;
  background: var(--app-color-surface-muted);
  border: 1px solid var(--app-color-border);
}
.trend button {
  padding: 0 13px;
  margin: 0;
  font-size: 12px;
  font-weight: 600;
  line-height: 28px;
  background: transparent;
  color: var(--app-color-text-secondary);
  border-radius: 999rpx;
}
.trend button::after {
  border: none;
}
.trend .picked {
  color: var(--app-color-primary-strong);
  background: var(--app-color-surface);
  box-shadow: 0 2px 6px rgba(18, 40, 30, 0.08);
  font-weight: 700;
}
.paging {
  margin-top: 12px;
}
.paging-range {
  font-size: 12px;
  color: var(--app-color-text-muted);
}
.paging button {
  font-size: 22px;
  padding: 0 10px;
}
.paging button[disabled] {
  opacity: 0.35;
}
.day {
  background: var(--app-color-surface-muted);
  border: 1px solid var(--app-color-border);
  padding: 12px 14px;
  border-radius: 14px;
  margin-top: 14px;
}
.day-head {
  align-items: center;
}
.day-title {
  display: flex;
  align-items: center;
  gap: 8px;
}
.day-date {
  font-size: 13px;
  font-weight: 600;
  color: var(--app-color-text-primary);
}
.day-calls {
  padding: 2px 8px;
  border-radius: 999rpx;
  background: var(--app-color-surface);
  border: 1px solid var(--app-color-border);
  font-size: 11px;
  color: var(--app-color-text-secondary);
}
.day-value {
  font-size: 14px;
  font-weight: 700;
  color: var(--app-color-text-primary);
}
.day-value.is-rate {
  color: var(--hit);
  font-size: 16px;
}
.day-rate-track {
  width: 100%;
  height: 6px;
  margin-top: 10px;
  border-radius: 999rpx;
  background: var(--app-color-border-strong);
  overflow: hidden;
}
.day-rate-fill {
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--app-color-primary, #70ae9b), var(--hit));
  transition: width 220ms ease;
}
.detail {
  margin-top: 8px;
  justify-content: flex-start;
  column-gap: 14px;
  row-gap: 4px;
  font-size: 12px;
  line-height: 1.5;
}
.detail-rate {
  justify-content: space-between;
}
.detail-item {
  color: var(--app-color-text-secondary);
}
.detail-muted {
  color: var(--app-color-text-muted);
}
.detail-empty {
  display: block;
  margin-top: 6px;
  font-size: 12px;
  color: var(--app-color-text-muted);
}
.dot {
  font-size: 10px;
  margin-right: 2px;
}
.dot-hit {
  color: var(--hit);
}
.dot-miss {
  color: var(--miss);
}
.dot-out {
  color: var(--out);
}
.plot-wrap {
  margin: 18px 0 14px;
}
.plot-stage {
  position: relative;
  display: flex;
  align-items: stretch;
}
.plot-guides {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  pointer-events: none;
}
.guide {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 0;
}
.guide-label {
  width: 34px;
  flex-shrink: 0;
  font-size: 10px;
  line-height: 1;
  color: var(--app-color-text-muted);
  text-align: right;
}
.guide-line {
  flex: 1;
  height: 0;
}
.guide-line.is-dashed {
  border-top: 1px dashed var(--app-color-border-strong);
  opacity: 0.7;
}
.guide-line.is-solid {
  border-top: 1px solid var(--app-color-border-strong);
}
.plot {
  position: relative;
  flex: 1;
  margin-left: 42px;
  display: flex;
  align-items: stretch;
}
.column {
  flex: 1;
  position: relative;
  display: flex;
  justify-content: center;
  align-items: flex-end;
  cursor: pointer;
  min-width: 0;
}
.column.focused::before {
  content: "";
  position: absolute;
  top: 0;
  bottom: 0;
  left: 50%;
  width: 1px;
  margin-left: -0.5px;
  background-color: var(--app-color-primary, #70ae9b);
  opacity: 0.35;
  pointer-events: none;
}
.bar {
  position: relative;
  z-index: 1;
  width: 66%;
  min-width: 5px;
  max-width: 24px;
  border-radius: 4px 4px 2px 2px;
  overflow: hidden;
  background: var(--app-color-border-strong);
  opacity: 0.78;
  transition: opacity 160ms ease, transform 160ms ease;
}
.focused .bar {
  opacity: 1;
  box-shadow: 0 2px 10px rgba(18, 40, 30, 0.14);
}
.hit {
  background: var(--hit);
}
.miss {
  background: var(--miss);
}
.out {
  background: var(--out);
}
.rate-bar {
  position: relative;
  z-index: 1;
  width: 62%;
  min-width: 6px;
  max-width: 22px;
  border-radius: 4px 4px 2px 2px;
  border-top: 2px solid var(--hit);
  background: linear-gradient(180deg, var(--hit-bar-top), var(--hit-bar-bottom));
  box-sizing: border-box;
  transition: background 160ms ease;
}
.rate-bar.is-zero {
  height: 2px !important;
  border-radius: 2px;
  background: var(--hit);
}
.focused .rate-bar {
  background: linear-gradient(180deg, var(--hit-bar-top-active), var(--hit-bar-bottom-active));
}
.anchor {
  position: absolute;
  left: 50%;
  width: 0;
  height: 0;
  z-index: 2;
  pointer-events: none;
}
.segment {
  position: absolute;
  height: 1.5px;
  top: -0.75px;
  transform-origin: left center;
  background: var(--hit);
  opacity: 0.65;
}
.node {
  position: absolute;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--hit);
  border: 1.5px solid var(--app-color-surface, #ffffff);
  box-sizing: border-box;
  transform: translate(-50%, -50%);
}
.focused .node {
  width: 10px;
  height: 10px;
  background: var(--app-color-surface, #ffffff);
  border: 2.5px solid var(--hit);
  box-shadow: 0 0 0 4px var(--app-color-primary-soft, rgba(112, 174, 155, 0.2));
  z-index: 3;
}
.plot.is-sparse .bar,
.plot.is-sparse .rate-bar {
  max-width: 36px;
}
.plot.is-sparse + .axis {
  justify-content: space-around;
}
.axis {
  margin-left: 42px;
  margin-top: 8px;
  font-size: 11px;
  color: var(--app-color-text-muted);
}
.empty-trend {
  display: block;
  padding: 20px 0;
  text-align: center;
  color: var(--app-color-text-muted);
}
.foot {
  border-top: 1px solid var(--app-color-border);
  padding-top: 12px;
  gap: 8px;
}
.foot-item {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border-radius: 999rpx;
  background: var(--app-color-surface-muted);
  font-size: 12px;
}
.foot-label {
  color: var(--app-color-text-muted);
}
.foot-val {
  color: var(--app-color-text-primary);
  font-weight: 600;
}
.note {
  display: block;
  margin-top: 10px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--app-color-text-muted);
}
</style>
