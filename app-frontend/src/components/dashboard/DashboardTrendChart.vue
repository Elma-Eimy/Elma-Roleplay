<template>
  <view class="trend app-card">
    <view class="topline">
      <text class="title">每日趋势</text>
      <view class="switch">
        <button v-for="mode in modes" :key="mode.id" :class="{ picked: mode.id === chartMode }"
          :aria-pressed="mode.id === chartMode" @tap="chartMode = mode.id">{{ mode.name }}</button>
      </view>
    </view>

    <view v-if="points.length > pageSize" class="paging">
      <button :disabled="start === 0" aria-label="更早的日期" @tap="move(-1)">‹</button>
      <text>{{ windowPoints[0].date }} — {{ windowPoints[windowPoints.length - 1].date }}</text>
      <button :disabled="end === points.length" aria-label="更近的日期" @tap="move(1)">›</button>
    </view>

    <view v-if="selected" class="day">
      <view class="topline">
        <text>{{ selected.date }} · {{ selected.calls }} 次</text>
        <text class="day-value">{{ dayValue }}</text>
      </view>
      <view class="detail">
        <text><text class="green">●</text> 命中 {{ formatCompactTokens(selected.cached_tokens) }}</text>
        <text><text class="blue">●</text> 未命中 {{ formatCompactTokens(selected.uncached_prompt_tokens) }}</text>
        <text><text class="gold">●</text> 输出 {{ formatCompactTokens(selected.completion_tokens) }}</text>
      </view>
    </view>
    <view v-if="selected" class="plot-wrap">
      <text class="cap">{{ chartMode === "tokens" ? formatCompactTokens(geometry.maxTotalTokens) : "100%" }}</text>
      <view class="plot" :style="{ height: plotHeight + 'px' }">
        <view v-for="(item, i) in geometry.items" :key="item.date" class="column"
          :class="{ focused: active === i }" role="button" :aria-label="item.date + ' 详情'"
          :aria-pressed="active === i" tabindex="0" @tap="active = i"
          @keydown.enter.prevent="active = i" @keydown.space.prevent="active = i">
          <template v-if="chartMode === 'tokens'">
            <view v-if="item.totalHeightPct" class="bar" :style="{ height: item.totalHeightPct + '%' }">
              <view class="out" :style="{ height: item.completionPct + '%' }"></view>
              <view class="miss" :style="{ height: item.uncachedPct + '%' }"></view>
              <view class="hit" :style="{ height: item.cachedPct + '%' }"></view>
            </view>
          </template>
          <view v-else-if="windowPoints[i].prompt_tokens" class="anchor" :style="{ bottom: item.rateHeightPct + '%' }">
            <view v-if="lines[i]" class="segment" :style="lines[i]"></view>
            <view class="node"></view>
          </view>
        </view>
      </view>
      <view class="axis">
        <text v-for="tick in ticks" :key="tick">{{ geometry.items[tick].label }}</text>
      </view>
    </view>
    <text v-else>暂无每日用量</text>
    <view class="foot">
      <text>活跃 {{ summary.active_days }} 天</text>
      <text>平均耗时 {{ formatLatency(summary.avg_latency_ms) }}</text>
      <text v-if="summary.peak_day">峰值 {{ formatShortDateLabel(summary.peak_day.date) }} · {{ formatCompactTokens(summary.peak_day.total_tokens) }}</text>
    </view>
    <text v-if="summary.reasoning_tokens" class="note">本期输出含 {{ formatExactTokens(summary.reasoning_tokens) }} 个推理 Token</text>
  </view>
</template>

<script setup lang="ts">
import { computed, getCurrentInstance, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import type { TokenUsageDailyPoint, TokenUsageSummary } from "@/types/dashboard";
import {
  computeDailyBarGeometry, formatCompactTokens, formatExactTokens,
  formatLatency, formatPercent, formatShortDateLabel,
} from "@/utils/dashboardLedger";

const props = defineProps<{ points: TokenUsageDailyPoint[]; summary: TokenUsageSummary }>();
const modes = [{ id: "tokens", name: "用量" }, { id: "cache_rate", name: "命中率" }] as const;
const chartMode = ref<"tokens" | "cache_rate">("tokens");
const pageSize = 30;
const end = ref(props.points.length);
const start = computed(() => Math.max(0, end.value - pageSize));
const windowPoints = computed(() => props.points.slice(start.value, end.value));
const geometry = computed(() => computeDailyBarGeometry(windowPoints.value, chartMode.value));
const active = ref(geometry.value.defaultActiveIndex);
const selected = computed(() => windowPoints.value[active.value]);
const dayValue = computed(() => {
  const point = selected.value;
  if (!point?.calls) return "无调用";
  if (chartMode.value === "cache_rate") return point.prompt_tokens ? formatPercent(point.cache_hit_rate) : "无输入数据";
  return point.total_tokens ? formatExactTokens(point.total_tokens) + " Tokens" : "无用量明细";
});
function move(direction: number) {
  end.value = Math.max(1, Math.min(props.points.length, end.value + pageSize * direction));
}
watch(() => props.points, (points) => { end.value = points.length; });
watch(windowPoints, () => { active.value = geometry.value.defaultActiveIndex; });
const ticks = computed(() => {
  const count = windowPoints.value.length;
  const size = Math.min(5, count);
  return Array.from({ length: size }, (_, i) => Math.round(i * (count - 1) / Math.max(size - 1, 1)));
});

const plotHeight = 116;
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
  const dx = width.value / items.length;
  return items.map((p, i) => {
    const next = items[i + 1];
    if (!width.value || !p.prompt_tokens || !next?.prompt_tokens) return null;
    const dy = (p.cache_hit_rate - next.cache_hit_rate) * plotHeight;
    return { width: Math.hypot(dx, dy) + "px", transform: "rotate(" + Math.atan2(dy, dx) + "rad)" };
  });
});
</script>

<style scoped>
.trend {
  padding: 18px;
  color: var(--app-color-text-secondary);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  --hit: var(--app-color-primary-strong);
  --miss: #86a9c5;
  --out: #dca656;
}
.topline, .detail, .axis, .paging, .foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px;
}
.title { font: 700 18px var(--app-font-serif, serif); color: var(--app-color-text-primary); }
.switch { display: flex; padding: 3px; border-radius: 20px; background: var(--app-color-surface-muted); }
.trend button {
  padding: 0 13px;
  margin: 0;
  font-size: 13px;
  line-height: 30px;
  background: transparent;
  color: var(--app-color-text-secondary);
  border-radius: 18px;
}
.trend button::after { border: none; }
.trend .picked { color: var(--app-color-primary-strong); background: var(--app-color-surface); box-shadow: 0 1px 5px #12281e17; font-weight: 700; }
.paging { margin-top: 10px; }
.paging button { font-size: 24px; }
.paging button[disabled] { opacity: .35; }
.day { background: var(--app-color-surface-muted); padding: 12px; border-radius: 12px; margin-top: 14px; }
.day-value { font-weight: 700; color: var(--app-color-text-primary); }
.detail, .foot, .note { font-size: 12px; line-height: 1.6; }
.detail { margin-top: 6px; justify-content: flex-start; column-gap: 12px; }
.green { color: var(--hit); }
.blue { color: var(--miss); }
.gold { color: var(--out); }
.plot-wrap { margin: 14px 0; }
.cap, .axis { font-size: 11px; color: var(--app-color-text-muted); }
.plot {
  display: flex;
  margin: 7px 0;
  border-top: 1px dashed var(--app-color-border);
  border-bottom: 1px solid var(--app-color-border);
  background: linear-gradient(var(--app-color-border),var(--app-color-border)) center / 100% 1px no-repeat;
}
.column { flex: 1; position: relative; display: flex; justify-content: center; align-items: flex-end; cursor: pointer; min-width: 0; }
.focused { background-color: var(--app-color-primary-soft); border-radius: 4px; }
.bar { width: 68%; max-width: 36px; border-radius: 4px 4px 0 0; overflow: hidden; background: var(--app-color-border-strong); }
.hit, .node, .segment { background: var(--hit); }
.miss { background: var(--miss); }
.out { background: var(--out); }
.anchor { position: absolute; left: 50%; width: 0; height: 0; pointer-events: none; }
.segment { position: absolute; height: 2px; top: -1px; transform-origin: left center; }
.node { position: absolute; width: 5px; height: 5px; border-radius: 50%; transform: translate(-50%,-50%); }
.focused .node { width: 9px; height: 9px; box-shadow: 0 0 0 2px var(--app-color-surface); z-index: 2; }
.foot { border-top: 1px solid var(--app-color-border); padding-top: 12px; }
.note { display: block; margin-top: 6px; }
</style>
