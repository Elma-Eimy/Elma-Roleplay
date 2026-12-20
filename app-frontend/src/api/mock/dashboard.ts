import type {
  TokenUsageDailyPoint,
  TokenUsageDashboardResponse,
  TokenUsageModelBreakdown,
  TokenUsagePreviousSummary,
  TokenUsageQueryParams,
  TokenUsageRecentCall,
  TokenUsageTaskBreakdown,
} from "../../types/dashboard";

interface MockSeedRow {
  daysAgo: number;
  hourOffset: number;
  task_type: string;
  model: string;
  session_id: number | null;
  session_title: string | null;
  session_kind: "single" | "group" | null;
  prompt_tokens: number;
  cached_tokens: number;
  completion_tokens: number;
  reasoning_tokens: number;
  latency_ms: number | null;
  is_stream: boolean;
  usage_source: "reported" | "unavailable";
}

function buildMockSeeds(): MockSeedRow[] {
  const patterns: Array<Omit<MockSeedRow, "daysAgo" | "hourOffset">> = [
    {
      task_type: "chat",
      model: "gemini-2.5-pro",
      session_id: 1,
      session_title: "雨夜与赛博黑客",
      session_kind: "single",
      prompt_tokens: 18400,
      cached_tokens: 14200,
      completion_tokens: 1120,
      reasoning_tokens: 340,
      latency_ms: 2240,
      is_stream: true,
      usage_source: "reported",
    },
    {
      task_type: "group_chat",
      model: "claude-sonnet-4",
      session_id: 8,
      session_title: "旧书店午后茶会",
      session_kind: "group",
      prompt_tokens: 14600,
      cached_tokens: 10100,
      completion_tokens: 860,
      reasoning_tokens: 0,
      latency_ms: 1960,
      is_stream: true,
      usage_source: "reported",
    },
    {
      task_type: "group_director",
      model: "gemini-2.5-flash",
      session_id: 8,
      session_title: "旧书店午后茶会",
      session_kind: "group",
      prompt_tokens: 4200,
      cached_tokens: 2600,
      completion_tokens: 140,
      reasoning_tokens: 0,
      latency_ms: 680,
      is_stream: false,
      usage_source: "reported",
    },
    {
      task_type: "memory",
      model: "deepseek-chat",
      session_id: 1,
      session_title: "雨夜与赛博黑客",
      session_kind: "single",
      prompt_tokens: 6800,
      cached_tokens: 3200,
      completion_tokens: 580,
      reasoning_tokens: 0,
      latency_ms: 1580,
      is_stream: false,
      usage_source: "reported",
    },
    {
      task_type: "compression",
      model: "deepseek-chat",
      session_id: 1,
      session_title: "雨夜与赛博黑客",
      session_kind: "single",
      prompt_tokens: 9200,
      cached_tokens: 4100,
      completion_tokens: 760,
      reasoning_tokens: 0,
      latency_ms: 2150,
      is_stream: false,
      usage_source: "reported",
    },
    {
      task_type: "translation",
      model: "gemini-2.5-flash",
      session_id: null,
      session_title: null,
      session_kind: null,
      prompt_tokens: 3600,
      cached_tokens: 0,
      completion_tokens: 2950,
      reasoning_tokens: 0,
      latency_ms: 1420,
      is_stream: false,
      usage_source: "reported",
    },
    {
      task_type: "tts_preprocess",
      model: "gemini-2.5-flash",
      session_id: null,
      session_title: null,
      session_kind: null,
      prompt_tokens: 980,
      cached_tokens: 420,
      completion_tokens: 210,
      reasoning_tokens: 0,
      latency_ms: 540,
      is_stream: false,
      usage_source: "reported",
    },
  ];

  const seeds: MockSeedRow[] = [];
  // 构造跨 120 天确定性演示流水，覆盖 7 / 30 / 90 / 全部 与上一周期对比
  for (let day = 0; day < 110; day += 1) {
    if (day % 5 === 3 && day > 6) continue;
    const count = day === 0 ? 4 : day <= 14 ? 3 : 2;
    for (let slot = 0; slot < count; slot += 1) {
      const base = patterns[(day * 3 + slot * 2) % patterns.length];
      const scale = 0.8 + ((day + slot * 3) % 5) * 0.14;
      const prompt = Math.round(base.prompt_tokens * scale);
      const cached = Math.min(
        prompt,
        Math.round(base.cached_tokens * scale * (day < 30 ? 1.08 : 0.86)),
      );
      const completion = Math.round(base.completion_tokens * scale);
      const reasoning = Math.round(base.reasoning_tokens * scale);
      seeds.push({
        ...base,
        daysAgo: day,
        hourOffset: 1 + slot * 3,
        prompt_tokens: prompt,
        cached_tokens: cached,
        completion_tokens: completion,
        reasoning_tokens: reasoning,
      });
    }
  }
  return seeds;
}

const MOCK_SEEDS = buildMockSeeds();

function formatLocalDate(baseUtcMs: number, tzOffsetMinutes: number, daysAgo: number): string {
  const localMs = baseUtcMs + tzOffsetMinutes * 60_000 - daysAgo * 86_400_000;
  return new Date(localMs).toISOString().slice(0, 10);
}

function cacheRate(cached: number, prompt: number): number {
  if (prompt <= 0) return 0;
  return Number((Math.min(prompt, Math.max(0, cached)) / prompt).toFixed(4));
}

export function getMockTokenUsageDashboard(
  params: TokenUsageQueryParams = {},
  nowMs: number = Date.now(),
): TokenUsageDashboardResponse {
  const days = params.days ?? 30;
  const tzOffsetMinutes = params.tzOffsetMinutes ?? -new Date(nowMs).getTimezoneOffset();
  const taskFilter = params.taskType || null;
  const modelFilter = params.model || null;

  const filtered = MOCK_SEEDS.filter((row) => {
    if (taskFilter && row.task_type !== taskFilter) return false;
    if (modelFilter && row.model !== modelFilter) return false;
    return true;
  });

  const todayStr = formatLocalDate(nowMs, tzOffsetMinutes, 0);
  const earliestDaysAgo = filtered.reduce<number | null>(
    (max, row) => (max === null || row.daysAgo > max ? row.daysAgo : max),
    null,
  );
  const earliestDate =
    earliestDaysAgo === null
      ? null
      : formatLocalDate(nowMs, tzOffsetMinutes, earliestDaysAgo);

  let endOffsetDays = 0;
  if (days > 0 && params.endDate) {
    const cleanEnd = params.endDate.trim();
    if (/^\d{4}-\d{2}-\d{2}$/.test(cleanEnd) && cleanEnd <= todayStr) {
      const [ty, tm, td] = todayStr.split("-").map(Number);
      const [ey, em, ed] = cleanEnd.split("-").map(Number);
      const diffMs = Date.UTC(ty, tm - 1, td) - Date.UTC(ey, em - 1, ed);
      endOffsetDays = Math.max(0, Math.round(diffMs / 86_400_000));
    }
  }

  const currentRows =
    days > 0
      ? filtered.filter(
          (row) => row.daysAgo >= endOffsetDays && row.daysAgo < endOffsetDays + days,
        )
      : filtered;
  const prevRows =
    days > 0
      ? filtered.filter(
          (row) =>
            row.daysAgo >= endOffsetDays + days &&
            row.daysAgo < endOffsetDays + days * 2,
        )
      : [];

  const endDate = formatLocalDate(nowMs, tzOffsetMinutes, endOffsetDays);
  const startDaysAgo =
    days > 0
      ? endOffsetDays + days - 1
      : currentRows.reduce((max, row) => Math.max(max, row.daysAgo), 0);
  const startDate = formatLocalDate(nowMs, tzOffsetMinutes, startDaysAgo);

  let promptTotal = 0;
  let cachedTotal = 0;
  let completionTotal = 0;
  let reasoningTotal = 0;
  let latencySum = 0;
  let latencyCount = 0;
  let reportedCalls = 0;

  const dayMap = new Map<
    string,
    { calls: number; prompt: number; cached: number; completion: number; reasoning: number }
  >();
  const taskMap = new Map<
    string,
    { calls: number; prompt: number; cached: number; completion: number; reasoning: number }
  >();
  const modelMap = new Map<
    string,
    {
      calls: number;
      prompt: number;
      cached: number;
      completion: number;
      reasoning: number;
      latencySum: number;
      latencyCount: number;
    }
  >();

  for (const row of currentRows) {
    const totalRow = row.prompt_tokens + row.completion_tokens;
    promptTotal += row.prompt_tokens;
    cachedTotal += row.cached_tokens;
    completionTotal += row.completion_tokens;
    reasoningTotal += row.reasoning_tokens;
    if (row.usage_source === "reported") reportedCalls += 1;
    if (row.latency_ms !== null) {
      latencySum += row.latency_ms;
      latencyCount += 1;
    }

    const dayKey = formatLocalDate(nowMs, tzOffsetMinutes, row.daysAgo);
    const dayEntry = dayMap.get(dayKey) ?? {
      calls: 0,
      prompt: 0,
      cached: 0,
      completion: 0,
      reasoning: 0,
    };
    dayEntry.calls += 1;
    dayEntry.prompt += row.prompt_tokens;
    dayEntry.cached += row.cached_tokens;
    dayEntry.completion += row.completion_tokens;
    dayEntry.reasoning += row.reasoning_tokens;
    dayMap.set(dayKey, dayEntry);

    const taskEntry = taskMap.get(row.task_type) ?? {
      calls: 0,
      prompt: 0,
      cached: 0,
      completion: 0,
      reasoning: 0,
    };
    taskEntry.calls += 1;
    taskEntry.prompt += row.prompt_tokens;
    taskEntry.cached += row.cached_tokens;
    taskEntry.completion += row.completion_tokens;
    taskEntry.reasoning += row.reasoning_tokens;
    taskMap.set(row.task_type, taskEntry);

    const modelEntry = modelMap.get(row.model) ?? {
      calls: 0,
      prompt: 0,
      cached: 0,
      completion: 0,
      reasoning: 0,
      latencySum: 0,
      latencyCount: 0,
    };
    modelEntry.calls += 1;
    modelEntry.prompt += row.prompt_tokens;
    modelEntry.cached += row.cached_tokens;
    modelEntry.completion += row.completion_tokens;
    modelEntry.reasoning += row.reasoning_tokens;
    if (row.latency_ms !== null) {
      modelEntry.latencySum += row.latency_ms;
      modelEntry.latencyCount += 1;
    }
    modelMap.set(row.model, modelEntry);
    void totalRow;
  }

  const grandTotal = promptTotal + completionTotal;
  const spanDays = Math.min(365, startDaysAgo - endOffsetDays + 1);
  const dailyTrend: TokenUsageDailyPoint[] = [];
  for (let offset = endOffsetDays + spanDays - 1; offset >= endOffsetDays; offset -= 1) {
    const dateStr = formatLocalDate(nowMs, tzOffsetMinutes, offset);
    const entry = dayMap.get(dateStr);
    const prompt = entry?.prompt ?? 0;
    const cached = entry?.cached ?? 0;
    const completion = entry?.completion ?? 0;
    dailyTrend.push({
      date: dateStr,
      calls: entry?.calls ?? 0,
      prompt_tokens: prompt,
      cached_tokens: cached,
      uncached_prompt_tokens: Math.max(0, prompt - cached),
      completion_tokens: completion,
      reasoning_tokens: entry?.reasoning ?? 0,
      total_tokens: prompt + completion,
      cache_hit_rate: cacheRate(cached, prompt),
    });
  }

  let peakDay: TokenUsageDashboardResponse["summary"]["peak_day"] = null;
  for (const point of dailyTrend) {
    if (
      point.calls > 0 &&
      (!peakDay ||
        point.total_tokens > peakDay.total_tokens ||
        (point.total_tokens === peakDay.total_tokens && point.date > peakDay.date))
    ) {
      peakDay = {
        date: point.date,
        total_tokens: point.total_tokens,
        cached_tokens: point.cached_tokens,
        calls: point.calls,
      };
    }
  }

  let previousSummary: TokenUsagePreviousSummary | null = null;
  if (days > 0) {
    const prevPrompt = prevRows.reduce((sum, item) => sum + item.prompt_tokens, 0);
    const prevCached = prevRows.reduce((sum, item) => sum + item.cached_tokens, 0);
    const prevCompletion = prevRows.reduce((sum, item) => sum + item.completion_tokens, 0);
    previousSummary = {
      total_calls: prevRows.length,
      total_tokens: prevPrompt + prevCompletion,
      cached_tokens: prevCached,
      cache_hit_rate: cacheRate(prevCached, prevPrompt),
    };
  }

  const byTask: TokenUsageTaskBreakdown[] = Array.from(taskMap.entries())
    .map(([taskType, item]) => {
      const total = item.prompt + item.completion;
      return {
        task_type: taskType,
        calls: item.calls,
        prompt_tokens: item.prompt,
        cached_tokens: item.cached,
        completion_tokens: item.completion,
        reasoning_tokens: item.reasoning,
        total_tokens: total,
        cache_hit_rate: cacheRate(item.cached, item.prompt),
        share: grandTotal > 0 ? Number((total / grandTotal).toFixed(4)) : 0,
      };
    })
    .sort((a, b) => b.total_tokens - a.total_tokens || b.calls - a.calls);

  const byModel: TokenUsageModelBreakdown[] = Array.from(modelMap.entries())
    .map(([modelName, item]) => {
      const total = item.prompt + item.completion;
      return {
        model: modelName,
        calls: item.calls,
        prompt_tokens: item.prompt,
        cached_tokens: item.cached,
        completion_tokens: item.completion,
        reasoning_tokens: item.reasoning,
        total_tokens: total,
        cache_hit_rate: cacheRate(item.cached, item.prompt),
        avg_latency_ms:
          item.latencyCount > 0 ? Math.round(item.latencySum / item.latencyCount) : null,
        share: grandTotal > 0 ? Number((total / grandTotal).toFixed(4)) : 0,
      };
    })
    .sort((a, b) => b.total_tokens - a.total_tokens || b.calls - a.calls);

  const recentCalls: TokenUsageRecentCall[] = currentRows.slice(0, 15).map((row, index) => ({
    id: 9000 - index,
    created_at: new Date(
      nowMs - row.daysAgo * 86_400_000 - row.hourOffset * 3_600_000,
    ).toISOString(),
    task_type: row.task_type,
    model: row.model,
    session_id: row.session_id,
    session_title: row.session_title,
    session_kind: row.session_kind,
    prompt_tokens: row.prompt_tokens,
    cached_tokens: row.cached_tokens,
    completion_tokens: row.completion_tokens,
    reasoning_tokens: row.reasoning_tokens,
    total_tokens: row.prompt_tokens + row.completion_tokens,
    cache_hit_rate: cacheRate(row.cached_tokens, row.prompt_tokens),
    latency_ms: row.latency_ms,
    is_stream: row.is_stream,
    usage_source: row.usage_source,
  }));

  return {
    range: {
      days,
      start_date: startDate,
      end_date: endDate,
      earliest_date: earliestDate,
      today: todayStr,
      tz_offset_minutes: tzOffsetMinutes,
      task_type: taskFilter,
      model: modelFilter,
    },
    summary: {
      total_calls: currentRows.length,
      reported_calls: reportedCalls,
      prompt_tokens: promptTotal,
      cached_tokens: cachedTotal,
      uncached_prompt_tokens: Math.max(0, promptTotal - cachedTotal),
      completion_tokens: completionTotal,
      reasoning_tokens: reasoningTotal,
      total_tokens: grandTotal,
      cache_hit_rate: cacheRate(cachedTotal, promptTotal),
      avg_latency_ms: latencyCount > 0 ? Math.round(latencySum / latencyCount) : null,
      active_days: Array.from(dayMap.values()).filter((item) => item.calls > 0).length,
      peak_day: peakDay,
    },
    previous_summary: previousSummary,
    daily_trend: dailyTrend,
    by_task: byTask,
    by_model: byModel,
    recent_calls: recentCalls,
  };
}
