import type { TokenUsageDailyPoint, TokenUsageModelBreakdown } from "../types/dashboard";

export interface TaskDisplayMeta {
  label: string;
  shortLabel: string;
  color: string;
  softBg: string;
}

const TASK_META_MAP: Record<string, TaskDisplayMeta> = {
  chat: {
    label: "单聊对话",
    shortLabel: "单聊",
    color: "#4F8E7C",
    softBg: "rgba(79, 142, 124, 0.14)",
  },
  group_chat: {
    label: "群聊演出",
    shortLabel: "群聊",
    color: "#6B96BA",
    softBg: "rgba(107, 150, 186, 0.15)",
  },
  group_director: {
    label: "群聊导演",
    shortLabel: "导演",
    color: "#C49558",
    softBg: "rgba(196, 149, 88, 0.15)",
  },
  memory: {
    label: "记忆与认知",
    shortLabel: "记忆",
    color: "#9C7AA3",
    softBg: "rgba(156, 122, 163, 0.15)",
  },
  compression: {
    label: "滚动压缩",
    shortLabel: "压缩",
    color: "#B97D67",
    softBg: "rgba(185, 125, 103, 0.15)",
  },
  translation: {
    label: "角色卡翻译",
    shortLabel: "翻译",
    color: "#7B9871",
    softBg: "rgba(123, 152, 113, 0.15)",
  },
  tts_preprocess: {
    label: "语音预处理",
    shortLabel: "语音",
    color: "#6A949A",
    softBg: "rgba(106, 148, 154, 0.15)",
  },
  other: {
    label: "其他任务",
    shortLabel: "其他",
    color: "#8A8C88",
    softBg: "rgba(138, 140, 136, 0.15)",
  },
};

export function getTaskMeta(taskType: string): TaskDisplayMeta {
  return TASK_META_MAP[taskType] ?? TASK_META_MAP.other;
}

export function formatCompactTokens(count: number): string {
  const safe = Number.isFinite(count) ? Math.max(0, Math.round(count)) : 0;
  if (safe >= 1_000_000) {
    return `${(safe / 1_000_000).toFixed(safe >= 10_000_000 ? 1 : 2)}M`;
  }
  if (safe >= 10_000) {
    return `${(safe / 1_000).toFixed(safe >= 100_000 ? 0 : 1)}K`;
  }
  return safe.toLocaleString("en-US");
}

export function formatExactTokens(count: number): string {
  const safe = Number.isFinite(count) ? Math.max(0, Math.round(count)) : 0;
  return safe.toLocaleString("en-US");
}

export function formatPercent(rate: number, digits = 1): string {
  const clamped = Number.isFinite(rate) ? Math.min(1, Math.max(0, rate)) : 0;
  return `${(clamped * 100).toFixed(digits)}%`;
}

export function formatLatency(ms: number | null): string {
  if (ms === null || !Number.isFinite(ms) || ms < 0) return "—";
  if (ms >= 1000) {
    return `${(ms / 1000).toFixed(ms >= 10_000 ? 0 : 1)}s`;
  }
  return `${Math.round(ms)}ms`;
}

export function formatDeltaBadge(
  current: number,
  previous: number | null,
  mode: "percent_points" | "ratio",
): { text: string; tone: "up" | "down" | "flat" } | null {
  if (previous === null || !Number.isFinite(previous)) return null;
  if (mode === "percent_points") {
    const diffPts = (current - previous) * 100;
    if (Math.abs(diffPts) < 0.05) {
      return { text: "较上期持平", tone: "flat" };
    }
    const sign = diffPts > 0 ? "+" : "";
    return {
      text: `${sign}${diffPts.toFixed(1)} pt`,
      tone: diffPts > 0 ? "up" : "down",
    };
  }
  if (previous <= 0) {
    if (current <= 0) return { text: "较上期持平", tone: "flat" };
    return { text: "新增周期", tone: "up" };
  }
  const ratio = ((current - previous) / previous) * 100;
  if (Math.abs(ratio) < 0.5) {
    return { text: "较上期持平", tone: "flat" };
  }
  const sign = ratio > 0 ? "+" : "";
  return {
    text: `${sign}${Math.round(ratio)}%`,
    tone: ratio > 0 ? "up" : "down",
  };
}

export function formatShortDateLabel(dateStr: string): string {
  if (!dateStr || dateStr.length < 10) return dateStr;
  return dateStr.slice(5).replace("-", "/");
}

export function formatRelativeTime(isoString: string, nowMs: number = Date.now()): string {
  const parsed = Date.parse(isoString);
  if (!Number.isFinite(parsed)) return "";
  const diffSec = Math.max(0, Math.floor((nowMs - parsed) / 1000));
  if (diffSec < 60) return "刚刚";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin} 分钟前`;
  const diffHour = Math.floor(diffMin / 60);
  if (diffHour < 24) return `${diffHour} 小时前`;
  const diffDay = Math.floor(diffHour / 24);
  if (diffDay < 30) return `${diffDay} 天前`;
  const d = new Date(parsed);
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${mm}/${dd}`;
}

export interface DailyBarGeometryItem {
  date: string;
  label: string;
  showAxisLabel: boolean;
  totalHeightPct: number;
  cachedPct: number;
  uncachedPct: number;
  completionPct: number;
  rateHeightPct: number;
  hasActivity: boolean;
}

export interface DailyBarGeometryResult {
  items: DailyBarGeometryItem[];
  maxTotalTokens: number;
  defaultActiveIndex: number;
}

export function computeDailyBarGeometry(
  points: TokenUsageDailyPoint[],
  mode: "tokens" | "cache_rate",
): DailyBarGeometryResult {
  if (!points.length) {
    return { items: [], maxTotalTokens: 0, defaultActiveIndex: -1 };
  }
  const maxTotalTokens = points.reduce(
    (max, item) => Math.max(max, Math.max(0, item.total_tokens)),
    0,
  );
  const labelStride =
    points.length <= 8 ? 1 : points.length <= 16 ? 3 : points.length <= 35 ? 6 : 12;

  let defaultActiveIndex = points.length - 1;
  for (let i = points.length - 1; i >= 0; i -= 1) {
    if (points[i].calls > 0 || points[i].total_tokens > 0) {
      defaultActiveIndex = i;
      break;
    }
  }

  const items: DailyBarGeometryItem[] = points.map((point, index) => {
    const safeCached = Math.max(0, point.cached_tokens);
    const safeUncached = Math.max(0, point.uncached_prompt_tokens);
    const safeCompletion = Math.max(0, point.completion_tokens);
    const partSum = safeCached + safeUncached + safeCompletion;
    const denominator = maxTotalTokens > 0 ? maxTotalTokens : 1;
    const hasActivity = point.calls > 0 || point.total_tokens > 0;
    const totalHeightPct =
      maxTotalTokens > 0 && point.total_tokens > 0
        ? Math.min(100, (point.total_tokens / denominator) * 100)
        : 0;

    const cachedPct = partSum > 0 ? (safeCached / partSum) * 100 : 0;
    const uncachedPct = partSum > 0 ? (safeUncached / partSum) * 100 : 0;
    const completionPct = partSum > 0 ? Math.max(0, 100 - cachedPct - uncachedPct) : 0;
    const clampedRate = Math.min(1, Math.max(0, point.cache_hit_rate));
    const rateHeightPct = hasActivity ? clampedRate * 100 : 0;

    const isLast = index === points.length - 1;
    const isFirst = index === 0;
    const showAxisLabel =
      labelStride === 1 || isFirst || isLast || (index % labelStride === 0 && points.length - 1 - index >= 3);

    void mode;
    return {
      date: point.date,
      label: formatShortDateLabel(point.date),
      showAxisLabel,
      totalHeightPct: Number(totalHeightPct.toFixed(2)),
      cachedPct: Number(cachedPct.toFixed(2)),
      uncachedPct: Number(uncachedPct.toFixed(2)),
      completionPct: Number(completionPct.toFixed(2)),
      rateHeightPct: Number(rateHeightPct.toFixed(2)),
      hasActivity,
    };
  });

  return {
    items,
    maxTotalTokens,
    defaultActiveIndex,
  };
}

export interface ModelPrice {
  model: string;
  input: number;
  cached: number;
  output: number;
}

export function validPrice(value: unknown): value is ModelPrice {
  if (!value || typeof value !== "object") return false;
  const row = value as ModelPrice;
  return typeof row.model === "string" && !!row.model &&
    [row.input, row.cached, row.output].every((n) => Number.isFinite(n) && n >= 0 && n <= 1e9);
}

export function parsePrice(model: string, fields: string[]): ModelPrice | null {
  if (fields.length !== 3 || fields.some((v) => !/^(?:\d+\.?\d*|\.\d+)$/.test(v.trim()))) return null;
  const [input, cached, output] = fields.map(Number);
  const price = { model, input, cached, output };
  return validPrice(price) ? price : null;
}

export function estimateUsage(rows: TokenUsageModelBreakdown[], prices: ModelPrice[]) {
  const rates = new Map(prices.map((p) => [p.model, p]));
  let cost = 0;
  let saved = 0;
  let missing = 0;
  let incomplete = false;
  const costs = new Map<string, number>();
  for (const row of rows) {
    const rate = rates.get(row.model);
    if (!rate) missing++;
    if (row.total_tokens !== row.prompt_tokens + row.completion_tokens) incomplete = true;
    if (!rate || row.prompt_tokens + row.completion_tokens === 0) continue;
    const hit = Math.min(row.cached_tokens, row.prompt_tokens);
    const amount = ((row.prompt_tokens - hit) * rate.input + hit * rate.cached +
      row.completion_tokens * rate.output) / 1e6;
    cost += amount;
    saved += (rate.input - rate.cached) * hit / 1e6;
    costs.set(row.model, amount);
  }
  return { cost: costs.size ? cost : null, saved: costs.size ? saved : null, costs, missing, incomplete };
}

export function formatYuan(value: number | null): string {
  if (value === null) return "—";
  if (value < 0) return "−" + formatYuan(-value);
  if (value > 0 && value < 0.0001) return "<¥0.0001";
  return "¥" + value.toFixed(value > 0 && value < 1 ? 4 : 2);
}

export function addIsoDays(isoDate: string, deltaDays: number): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  const utcMs = Date.UTC(y, (m || 1) - 1, d || 1) + deltaDays * 86_400_000;
  return new Date(utcMs).toISOString().slice(0, 10);
}

export function trimDailyPointsToExistingSpan(
  points: TokenUsageDailyPoint[],
  earliestDate?: string | null,
): TokenUsageDailyPoint[] {
  if (!earliestDate || !points.length) return points;
  const trimmed = points.filter((point) => point.date >= earliestDate);
  return trimmed.length > 0 ? trimmed : points.slice(-1);
}

export function computePeriodCursorStep(
  range: {
    days: number;
    start_date: string;
    end_date: string;
    earliest_date?: string | null;
    today?: string;
  },
  direction: -1 | 1,
): { canMove: boolean; nextEndDate: string | null } {
  const days = range.days;
  if (!Number.isFinite(days) || days <= 0) {
    return { canMove: false, nextEndDate: null };
  }
  const today = range.today || range.end_date;
  const earliest = range.earliest_date || null;

  if (direction < 0) {
    if (!earliest || range.start_date <= earliest) {
      return { canMove: false, nextEndDate: null };
    }
    const minEnd = addIsoDays(earliest, days - 1);
    const rawPrev = addIsoDays(range.end_date, -days);
    const nextEnd = rawPrev < minEnd ? minEnd : rawPrev;
    if (nextEnd >= range.end_date) {
      return { canMove: false, nextEndDate: null };
    }
    return { canMove: true, nextEndDate: nextEnd };
  }

  if (range.end_date >= today) {
    return { canMove: false, nextEndDate: null };
  }
  const rawNext = addIsoDays(range.end_date, days);
  if (rawNext >= today) {
    return { canMove: true, nextEndDate: null };
  }
  return { canMove: true, nextEndDate: rawNext };
}

export function clampWindowEnd(
  totalCount: number,
  currentEnd: number,
  windowSize: number,
  direction: -1 | 1,
): number {
  const safeTotal = Math.max(0, Math.floor(totalCount));
  const safeWindow = Math.max(1, Math.floor(windowSize));
  if (safeTotal <= safeWindow) return safeTotal;
  if (direction < 0) {
    return Math.max(safeWindow, currentEnd - safeWindow);
  }
  return Math.min(safeTotal, currentEnd + safeWindow);
}
