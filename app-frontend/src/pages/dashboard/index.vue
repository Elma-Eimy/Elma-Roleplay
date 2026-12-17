<template>
  <view
    class="page-container app-motion-enter"
    :class="`app-theme-${chatSettingsStore.readingPrefs.colorTheme || 'system'}`"
  >
    <AppSoftGlow />

    <AppPageHeader
      title="总览"
      eyebrow="TOKEN & CACHE LEDGER"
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
            eyebrow="EMPTY LEDGER"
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

          <!-- 1. 主视觉 Hero 账本封面卡 -->
          <view class="hero-card app-card">
            <view class="hero-glow-corner" aria-hidden="true"></view>

            <view class="hero-grid">
              <view class="hero-primary">
                <view class="hero-kicker-row">
                  <text class="hero-eyebrow">PERIOD CONSUMPTION</text>
                  <text class="hero-period">{{ periodLabel }}</text>
                </view>

                <view class="hero-number-row">
                  <text class="hero-number">
                    {{ formatCompactTokens(dashboard.summary.total_tokens) }}
                  </text>
                  <text class="hero-unit">tokens</text>
                </view>

                <view class="hero-sub-row">
                  <text class="hero-exact">
                    精确 {{ formatExactTokens(dashboard.summary.total_tokens) }}
                  </text>
                  <view
                    v-if="tokenDelta"
                    class="delta-badge"
                    :class="`is-${tokenDelta.tone}`"
                  >
                    <text class="delta-badge-text">{{ tokenDelta.text }}</text>
                  </view>
                </view>

                <view class="hero-insight-box">
                  <text class="hero-insight-text">{{ heroInsightText }}</text>
                  <view
                    v-if="cacheDelta"
                    class="delta-badge is-compact"
                    :class="`is-${cacheDelta.tone}`"
                  >
                    <text class="delta-badge-text">命中率 {{ cacheDelta.text }}</text>
                  </view>
                </view>
              </view>

              <view class="hero-ring-col">
                <DashboardCacheRing
                  :cache-hit-rate="dashboard.summary.cache_hit_rate"
                  :cached-tokens="dashboard.summary.cached_tokens"
                  :uncached-prompt-tokens="dashboard.summary.uncached_prompt_tokens"
                  :completion-tokens="dashboard.summary.completion_tokens"
                  :reasoning-tokens="dashboard.summary.reasoning_tokens"
                />
              </view>
            </view>
          </view>

          <!-- 2. 四宫格关键脉搏指标 -->
          <view class="pulse-grid">
            <view class="pulse-card app-card">
              <text class="pulse-label">总调用</text>
              <text class="pulse-value">{{ dashboard.summary.total_calls }}</text>
              <text class="pulse-note">{{ callsCoverageNote }}</text>
            </view>

            <view class="pulse-card app-card">
              <text class="pulse-label">平均响应</text>
              <text class="pulse-value">{{ formatLatency(dashboard.summary.avg_latency_ms) }}</text>
              <text class="pulse-note">单次模型往返均值</text>
            </view>

            <view class="pulse-card app-card">
              <text class="pulse-label">活跃天数</text>
              <text class="pulse-value">{{ dashboard.summary.active_days }} 天</text>
              <text class="pulse-note">窗口内有调用记录</text>
            </view>

            <view class="pulse-card app-card">
              <text class="pulse-label">单日峰值</text>
              <text class="pulse-value">
                {{
                  dashboard.summary.peak_day
                    ? formatCompactTokens(dashboard.summary.peak_day.total_tokens)
                    : "—"
                }}
              </text>
              <text class="pulse-note">
                {{
                  dashboard.summary.peak_day
                    ? `${dashboard.summary.peak_day.date} · ${dashboard.summary.peak_day.calls} 次`
                    : "暂无峰值记录"
                }}
              </text>
            </view>
          </view>

          <!-- 3. 每日消耗趋势画卷 -->
          <DashboardTrendChart :points="dashboard.daily_trend" />

          <!-- 4. 按任务与按模型分布画廊 -->
          <view class="breakdown-grid">
            <DashboardBreakdownCard
              eyebrow="BY TASK"
              title="按任务分布"
              empty-text="当前范围暂无任务分类记录"
              :items="taskRows"
              :selected-key="selectedTask"
              @toggle="toggleTaskFilter"
            />

            <DashboardBreakdownCard
              eyebrow="BY MODEL"
              title="按模型分布"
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
import { USE_MOCK } from "@/api/config";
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
  formatLatency,
  getTaskMeta,
} from "@/utils/dashboardLedger";
import { onServerChange } from "@/utils/connectionEvents";
import AppSoftGlow from "@/components/common/AppSoftGlow.vue";
import AppPageHeader from "@/components/common/AppPageHeader.vue";
import AppStatusState from "@/components/common/AppStatusState.vue";
import AppEmptyState from "@/components/common/AppEmptyState.vue";
import AppPrimaryButton from "@/components/common/AppPrimaryButton.vue";
import TabBar from "@/components/common/TabBar.vue";
import DashboardCacheRing from "@/components/dashboard/DashboardCacheRing.vue";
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
  { color: "#4F8E7C", softBg: "rgba(79, 142, 124, 0.14)" },
  { color: "#6B96BA", softBg: "rgba(107, 150, 186, 0.15)" },
  { color: "#C49558", softBg: "rgba(196, 149, 88, 0.15)" },
  { color: "#9C7AA3", softBg: "rgba(156, 122, 163, 0.15)" },
  { color: "#B97D67", softBg: "rgba(185, 125, 103, 0.15)" },
];

const chatSettingsStore = useChatSettingsStore();
const isMockMode = USE_MOCK;

const selectedDays = ref<TokenUsageDaysOption>(30);
const selectedTask = ref<TokenUsageTaskType | null>(null);
const selectedModel = ref<string | null>(null);
const dashboard = ref<TokenUsageDashboardResponse | null>(null);
const isLoading = ref(false);
const errorMessage = ref("");

let activeRequestSeq = 0;
let stopServerListener: (() => void) | null = null;

async function loadDashboard() {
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
  if (!dashboard.value || !dashboard.value.previous_summary) return null;
  return formatDeltaBadge(
    dashboard.value.summary.total_tokens,
    dashboard.value.previous_summary.total_tokens,
    "ratio",
  );
});

const cacheDelta = computed(() => {
  if (!dashboard.value || !dashboard.value.previous_summary) return null;
  if (
    dashboard.value.summary.total_calls === 0 &&
    dashboard.value.previous_summary.total_calls === 0
  ) {
    return null;
  }
  return formatDeltaBadge(
    dashboard.value.summary.cache_hit_rate,
    dashboard.value.previous_summary.cache_hit_rate,
    "percent_points",
  );
});

const heroInsightText = computed(() => {
  if (!dashboard.value) return "";
  const { cached_tokens, total_calls, reported_calls } = dashboard.value.summary;
  if (cached_tokens > 0) {
    return `Prompt Caching 已为你省去 ${formatCompactTokens(cached_tokens)} 提示词重复计算`;
  }
  if (total_calls > 0 && reported_calls === 0) {
    return "当前接口未返回 Token 明细，已为你记录每次调用与响应耗时";
  }
  return "完整记录对话、记忆提纯与后台推理的每一笔算力开销";
});

const callsCoverageNote = computed(() => {
  if (!dashboard.value) return "";
  const { total_calls, reported_calls } = dashboard.value.summary;
  if (reported_calls < total_calls) {
    return `其中 ${reported_calls}/${total_calls} 次上报用量`;
  }
  return "含流式与后台任务";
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
      softColor: meta.softBg,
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
      accentColor: palette.color,
      softColor: palette.softBg,
    };
  });
});

onMounted(() => {
  stopServerListener = onServerChange(() => {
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
  void loadDashboard();
});
</script>

<style scoped src="./index.css"></style>
