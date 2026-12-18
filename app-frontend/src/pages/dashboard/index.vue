<template>
  <view
    class="page-container app-motion-enter"
    :class="`app-theme-${chatSettingsStore.readingPrefs.colorTheme || 'system'}`"
  >
    <AppSoftGlow />

    <AppPageHeader
      title="总览"
      :subtitle="isMockMode ? '离线演示账本' : ''"
      compact
    >
      <template #action>
        <view
          class="refresh-btn app-icon-button"
          :class="{ 'is-spinning': isLoading }"
          role="button"
          aria-label="刷新账本"
          tabindex="0"
          @tap="refreshLedger"
          @keydown.enter.prevent="refreshLedger"
          @keydown.space.prevent="refreshLedger"
        >
          <image
            class="refresh-icon"
            src="/static/icons/drawer_sync.svg"
            mode="aspectFit"
          />
        </view>
      </template>
    </AppPageHeader>

    <scroll-view scroll-y class="dashboard-scroll">
      <view class="dashboard-content">
        <!-- 顶部时间窗口与交叉筛选栏 -->
        <view class="control-strip">
          <view class="range-pills">
            <view
              v-for="option in RANGE_OPTIONS"
              :key="option.value"
              class="range-pill"
              :class="{ 'is-active': selectedDays === option.value }"
              role="button"
              :aria-pressed="selectedDays === option.value"
              tabindex="0"
              @tap="selectDays(option.value)"
              @keydown.enter.prevent="selectDays(option.value)"
              @keydown.space.prevent="selectDays(option.value)"
            >
              <text class="range-pill-text">{{ option.label }}</text>
            </view>
          </view>

          <view v-if="selectedTask || selectedModel" class="active-filters">
            <view
              v-if="selectedTask"
              class="filter-chip"
              role="button"
              aria-label="清除任务筛选"
              tabindex="0"
              @tap="selectedTask = null; loadDashboard()"
              @keydown.enter.prevent="selectedTask = null; loadDashboard()"
              @keydown.space.prevent="selectedTask = null; loadDashboard()"
            >
              <text class="filter-chip-text">任务：{{ getTaskMeta(selectedTask).label }} ×</text>
            </view>

            <view
              v-if="selectedModel"
              class="filter-chip"
              role="button"
              aria-label="清除模型筛选"
              tabindex="0"
              @tap="selectedModel = null; loadDashboard()"
              @keydown.enter.prevent="selectedModel = null; loadDashboard()"
              @keydown.space.prevent="selectedModel = null; loadDashboard()"
            >
              <text class="filter-chip-text">模型：{{ selectedModel }} ×</text>
            </view>
          </view>
        </view>

        <!-- 首次加载骨架屏 -->
        <view v-if="isLoading && !dashboard" class="skeleton-stack">
          <view class="skeleton-hero"></view>
          <view class="skeleton-pulse-grid">
            <view v-for="idx in 4" :key="idx" class="skeleton-pulse"></view>
          </view>
          <view class="skeleton-chart"></view>
        </view>

        <!-- 无缓存数据时的错误态 -->
        <view v-else-if="errorMessage && !dashboard" class="state-wrap">
          <AppStatusState
            kind="error"
            title="账本暂时未能读取"
            :description="errorMessage"
            action-label="重新加载"
            @action="refreshLedger"
          />
        </view>

        <!-- 空账本欢迎态（仅无筛选条件且 0 记录时展示） -->
        <view
          v-else-if="dashboard && dashboard.summary.total_calls === 0 && !selectedTask && !selectedModel"
          class="state-wrap"
        >
          <AppEmptyState
            :title="selectedDays === 0 ? '故事账本尚未落笔' : `近 ${selectedDays} 天暂无记录`"
            :description="
              selectedDays === 0
                ? '系统已开启全链路用量采集。从下一次单聊、群聊或记忆整理开始，每次 Prompt 消耗与缓存命中都会自动记入这里。'
                : '当前时间窗口内没有模型调用记录，你可以切换查看全部历史或回到会话开启新故事。'
            "
          >
            <template #actions>
              <AppPrimaryButton
                :label="selectedDays === 0 ? '回到会话' : '查看全部历史'"
                block
                @tap="selectedDays === 0 ? goToSessions() : selectDays(0)"
              />
            </template>
          </AppEmptyState>
        </view>

        <!-- 主画廊内容 -->
        <template v-else-if="dashboard">
          <view v-if="errorMessage" class="inline-error-bar">
            <text class="inline-error-text">{{ errorMessage }}</text>
            <text class="inline-error-retry" @tap="refreshLedger">重试</text>
          </view>

          <view class="ledger app-card">
            <view class="cover">
              <image class="landscape" src="/static/dashboard-night.svg" mode="scaleToFill" aria-hidden="true" />
              <view class="cover-body">
                <view class="cover-head">
                  <text class="cover-title">本期用量</text>
                  <text class="period">{{ periodLabel }}</text>
                </view>
                <view class="amount-row">
                  <text class="amount">{{ dashboard.summary.reported_calls ? formatCompactTokens(dashboard.summary.total_tokens) : "—" }}</text>
                  <text class="unit">Tokens</text>
                </view>
                <view class="comparison">
                  <text v-if="dashboard.summary.total_tokens >= 10000">共 {{ formatExactTokens(dashboard.summary.total_tokens) }}</text>
                  <text v-if="tokenDelta">{{ tokenDelta }}</text>
                  <text v-if="!dashboard.summary.reported_calls">暂无上报用量</text>
                </view>
                <view class="cache-head">
                  <text>输入缓存命中率</text>
                  <text v-if="cacheDelta" class="change">{{ cacheDelta }}</text>
                  <text class="rate">{{ dashboard.summary.prompt_tokens ? formatPercent(dashboard.summary.cache_hit_rate) : "—" }}</text>
                </view>
                <view class="meter">
                  <view class="meter-fill" :style="{ width: dashboard.summary.cache_hit_rate * 100 + '%' }"></view>
                </view>
                <view class="legend">
                  <text>命中 {{ formatCompactTokens(dashboard.summary.cached_tokens) }}</text>
                  <text>未命中 {{ formatCompactTokens(dashboard.summary.uncached_prompt_tokens) }}</text>
                  <text>输出 {{ formatCompactTokens(dashboard.summary.completion_tokens) }}</text>
                </view>
              </view>
            </view>
            <view class="stats">
              <view class="stat">
                <text>{{ partial ? "部分估算" : "预计费用" }}</text>
                <text class="figure">{{ formatYuan(quote.cost) }}</text>
              </view>
              <view class="stat">
                <text>缓存{{ (quote.saved ?? 0) < 0 ? "额外费用" : "节省" }}</text>
                <text class="figure accent">{{ formatYuan(quote.saved === null ? null : Math.abs(quote.saved)) }}</text>
              </view>
              <view class="stat">
                <text>调用次数</text>
                <text class="figure">{{ formatExactTokens(dashboard.summary.total_calls) }}</text>
              </view>
            </view>
            <view class="settings-line">
              <text class="coverage">{{ costNote }}</text>
              <button v-if="dashboard.by_model.length" class="price-link" :disabled="isLoading" @tap="editing = !editing">{{ editing ? "收起" : "设置单价" }} ›</button>
            </view>
          </view>
          <DashboardPricing v-if="editing" :models="modelNames" :prices="prices" :storage-key="priceKey"
            @save="savePrices" @close="editing = false" />

          <DashboardTrendChart :points="dashboard.daily_trend" :summary="dashboard.summary" />

          <!-- 4. 按任务与模型用量画廊 -->
          <view class="breakdown-grid">
            <DashboardBreakdownCard
              title="功能用量"
              empty-text="当前范围暂无任务分类记录"
              :items="taskRows"
              :selected-key="selectedTask"
              @toggle="toggleTaskFilter"
            />

            <DashboardBreakdownCard
              title="模型用量"
              empty-text="当前范围暂无模型统计记录"
              :items="modelRows"
              :selected-key="selectedModel"
              @toggle="toggleModelFilter"
            />
          </view>

          <!-- 5. 近期调用流水 -->
          <DashboardRecentCalls :calls="dashboard.recent_calls" />
        </template>
      </view>
    </scroll-view>

    <TabBar activeTab="dashboard" />
  </view>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { useChatSettingsStore } from "@/store/chatSettingsStore";
import { USE_MOCK, getBaseUrl } from "@/api/config";
import { getTokenUsageDashboard } from "@/api/dashboard";
import type {
  TokenUsageDashboardResponse,
  TokenUsageDaysOption,
  TokenUsageTaskType,
} from "@/types/dashboard";
import {
  formatCompactTokens,
  formatDeltaBadge,
  formatExactTokens,
  estimateUsage,
  formatYuan,
  formatPercent,
  validPrice,
  type ModelPrice,
  getTaskMeta,
} from "@/utils/dashboardLedger";
import { onServerChange } from "@/utils/connectionEvents";
import AppSoftGlow from "@/components/common/AppSoftGlow.vue";
import AppPageHeader from "@/components/common/AppPageHeader.vue";
import AppStatusState from "@/components/common/AppStatusState.vue";
import AppEmptyState from "@/components/common/AppEmptyState.vue";
import AppPrimaryButton from "@/components/common/AppPrimaryButton.vue";
import TabBar from "@/components/common/TabBar.vue";
import DashboardPricing from "@/components/dashboard/DashboardPricing.vue";
import DashboardTrendChart from "@/components/dashboard/DashboardTrendChart.vue";
import DashboardBreakdownCard, {
  type BreakdownCardRow,
} from "@/components/dashboard/DashboardBreakdownCard.vue";
import DashboardRecentCalls from "@/components/dashboard/DashboardRecentCalls.vue";

const RANGE_OPTIONS: Array<{ label: string; value: TokenUsageDaysOption }> = [
  { label: "7 天", value: 7 },
  { label: "30 天", value: 30 },
  { label: "90 天", value: 90 },
  { label: "全部", value: 0 },
];

const MODEL_COLORS = [
  "#4F8E7C",
  "#6B96BA",
  "#C49558",
  "#9C7AA3",
  "#B97D67",
];

const chatSettingsStore = useChatSettingsStore();
const isMockMode = USE_MOCK;

const selectedDays = ref<TokenUsageDaysOption>(30);
const selectedTask = ref<TokenUsageTaskType | null>(null);
const selectedModel = ref<string | null>(null);
const dashboard = ref<TokenUsageDashboardResponse | null>(null);
const isLoading = ref(false);
const errorMessage = ref("");

const editing = ref(false);
const prices = ref<ModelPrice[]>([]);
const priceKey = ref("");
function readPrices() {
  priceKey.value = "ledger-rates-v1:" + (isMockMode ? "demo" : getBaseUrl().replace(/\/+$/, ""));
  try {
    const saved = uni.getStorageSync(priceKey.value);
    prices.value = Array.isArray(saved) ? saved.filter(validPrice) : [];
  } catch {
    prices.value = [];
  }
}
function savePrices(value: ModelPrice[]) {
  prices.value = value;
  editing.value = false;
}
const modelNames = computed(() => dashboard.value?.by_model.map((row) => row.model) ?? []);
const quote = computed(() => estimateUsage(dashboard.value?.by_model ?? [], prices.value));
const partial = computed(() => quote.value.cost !== null && (
  quote.value.missing > 0 || quote.value.incomplete ||
  dashboard.value?.summary.reported_calls !== dashboard.value?.summary.total_calls
));
const costNote = computed(() => {
  const summary = dashboard.value?.summary;
  if (!summary?.total_calls) return "当前筛选暂无调用";
  const notes: string[] = [];
  if (summary.reported_calls < summary.total_calls) notes.push(summary.reported_calls + "/" + summary.total_calls + " 次上报用量");
  if (quote.value.missing) notes.push(quote.value.missing + " 个模型未设单价");
  if (quote.value.incomplete) notes.push("用量明细不完整");
  return notes.join(" · ") || "按本机单价估算，节省额以未命中价为基准";
});

let activeRequestSeq = 0;
let stopServerListener: (() => void) | null = null;

async function loadDashboard() {
  editing.value = false;
  const seq = ++activeRequestSeq;
  isLoading.value = true;
  errorMessage.value = "";
  try {
    const result = await getTokenUsageDashboard({
      days: selectedDays.value,
      taskType: selectedTask.value,
      model: selectedModel.value,
    });
    if (seq !== activeRequestSeq) return;
    dashboard.value = result;
  } catch (err) {
    if (seq !== activeRequestSeq) return;
    // 刷新失败时保留上次结果，筛选条件同步回到该份数据的范围。
    if (dashboard.value) {
      selectedDays.value = dashboard.value.range.days as TokenUsageDaysOption;
      selectedTask.value = dashboard.value.range.task_type as TokenUsageTaskType | null;
      selectedModel.value = dashboard.value.range.model;
    }
    errorMessage.value =
      err instanceof Error ? err.message : "请检查服务器连接与访问密钥后重试";
  } finally {
    if (seq === activeRequestSeq) {
      isLoading.value = false;
    }
  }
}

function refreshLedger() {
  void loadDashboard();
}

function selectDays(days: TokenUsageDaysOption) {
  if (selectedDays.value === days) return;
  selectedDays.value = days;
  void loadDashboard();
}

function toggleTaskFilter(key: string) {
  const next = selectedTask.value === key ? null : (key as TokenUsageTaskType);
  selectedTask.value = next;
  void loadDashboard();
}

function toggleModelFilter(key: string) {
  selectedModel.value = selectedModel.value === key ? null : key;
  void loadDashboard();
}

function goToSessions() {
  uni.switchTab({
    url: "/pages/index/index",
    fail: () => {},
  });
}

const periodLabel = computed(() => {
  if (!dashboard.value) return "";
  if (dashboard.value.range.days === 0) {
    const { range, daily_trend } = dashboard.value;
    const capped = daily_trend.length > 0 && daily_trend[0].date > range.start_date;
    return `${range.start_date} 起全部${capped ? "（趋势仅近 365 天）" : ""}`;
  }
  return `${dashboard.value.range.start_date} — ${dashboard.value.range.end_date}`;
});

const tokenDelta = computed(() => {
  const data = dashboard.value;
  if (!data?.previous_summary || !data.summary.reported_calls || !data.previous_summary.total_tokens) return "";
  const delta = formatDeltaBadge(data.summary.total_tokens, data.previous_summary.total_tokens, "ratio");
  return delta?.tone === "flat" ? "较上期持平" : "较上期 " + delta?.text;
});

const cacheDelta = computed(() => {
  const data = dashboard.value;
  if (!data?.previous_summary?.total_tokens || !data.summary.prompt_tokens) return "";
  const diff = (data.summary.cache_hit_rate - data.previous_summary.cache_hit_rate) * 100;
  return Math.abs(diff) < 0.05 ? "较上期持平" : (diff > 0 ? "↑ " : "↓ ") + Math.abs(diff).toFixed(1) + " 个百分点";
});

const taskRows = computed<BreakdownCardRow[]>(() => {
  if (!dashboard.value) return [];
  return dashboard.value.by_task.map((item) => {
    const meta = getTaskMeta(item.task_type);
    return {
      key: item.task_type,
      label: meta.label,
      calls: item.calls,
      totalTokens: item.total_tokens,
      cacheHitRate: item.cache_hit_rate,
      share: item.share,
      accentColor: meta.color,
    };
  });
});

const modelRows = computed<BreakdownCardRow[]>(() => {
  if (!dashboard.value) return [];
  return dashboard.value.by_model.map((item, index) => {
    const palette = MODEL_COLORS[index % MODEL_COLORS.length];
    return {
      key: item.model,
      label: item.model,
      calls: item.calls,
      totalTokens: item.total_tokens,
      cacheHitRate: item.cache_hit_rate,
      share: item.share,
      latencyMs: item.avg_latency_ms,
      cost: quote.value.costs.get(item.model),
      accentColor: palette,
    };
  });
});

onMounted(() => {
  stopServerListener = onServerChange(() => {
    readPrices();
    dashboard.value = null;
    selectedTask.value = null;
    selectedModel.value = null;
    void loadDashboard();
  });
});

onUnmounted(() => {
  if (stopServerListener) {
    stopServerListener();
    stopServerListener = null;
  }
});

onShow(() => {
  readPrices();
  void loadDashboard();
});
</script>

<style scoped src="./index.css"></style>
