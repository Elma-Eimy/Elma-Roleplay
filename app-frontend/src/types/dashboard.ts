export type TokenUsageTaskType =
  | "chat"
  | "group_chat"
  | "group_director"
  | "memory"
  | "compression"
  | "translation"
  | "tts_preprocess"
  | "other";

export type TokenUsageDaysOption = 7 | 15 | 0;

export interface TokenUsageQueryParams {
  days?: number;
  endDate?: string | null;
  tzOffsetMinutes?: number;
  taskType?: TokenUsageTaskType | null;
  model?: string | null;
}

export interface TokenUsagePeakDay {
  date: string;
  total_tokens: number;
  cached_tokens: number;
  calls: number;
}

export interface TokenUsageRange {
  days: number;
  start_date: string;
  end_date: string;
  earliest_date?: string | null;
  today?: string;
  tz_offset_minutes: number;
  task_type: string | null;
  model: string | null;
}

export interface TokenUsageSummary {
  total_calls: number;
  reported_calls: number;
  prompt_tokens: number;
  cached_tokens: number;
  uncached_prompt_tokens: number;
  completion_tokens: number;
  reasoning_tokens: number;
  total_tokens: number;
  cache_hit_rate: number;
  avg_latency_ms: number | null;
  active_days: number;
  peak_day: TokenUsagePeakDay | null;
}

export interface TokenUsagePreviousSummary {
  total_calls: number;
  total_tokens: number;
  cached_tokens: number;
  cache_hit_rate: number;
}

export interface TokenUsageDailyPoint {
  date: string;
  calls: number;
  prompt_tokens: number;
  cached_tokens: number;
  uncached_prompt_tokens: number;
  completion_tokens: number;
  reasoning_tokens: number;
  total_tokens: number;
  cache_hit_rate: number;
}

export interface TokenUsageTaskBreakdown {
  task_type: string;
  calls: number;
  prompt_tokens: number;
  cached_tokens: number;
  completion_tokens: number;
  reasoning_tokens: number;
  total_tokens: number;
  cache_hit_rate: number;
  share: number;
}

export interface TokenUsageModelBreakdown {
  model: string;
  calls: number;
  prompt_tokens: number;
  cached_tokens: number;
  completion_tokens: number;
  reasoning_tokens: number;
  total_tokens: number;
  cache_hit_rate: number;
  avg_latency_ms: number | null;
  share: number;
}

export interface TokenUsageRecentCall {
  id: number;
  created_at: string;
  task_type: string;
  model: string;
  session_id: number | null;
  session_title: string | null;
  session_kind: "single" | "group" | string | null;
  prompt_tokens: number;
  cached_tokens: number;
  completion_tokens: number;
  reasoning_tokens: number;
  total_tokens: number;
  cache_hit_rate: number;
  latency_ms: number | null;
  is_stream: boolean;
  usage_source: "reported" | "unavailable" | string;
}

export interface TokenUsageDashboardResponse {
  range: TokenUsageRange;
  summary: TokenUsageSummary;
  previous_summary: TokenUsagePreviousSummary | null;
  daily_trend: TokenUsageDailyPoint[];
  by_task: TokenUsageTaskBreakdown[];
  by_model: TokenUsageModelBreakdown[];
  recent_calls: TokenUsageRecentCall[];
}
