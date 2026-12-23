import { request } from "./config";
import type { ModelProfile, ModelCapability } from "@/types/generation";

// ===================== 类型定义 =====================

export interface AppSettings {
  chat_thinking_mode: "enabled" | "disabled";
  translation_thinking_mode: "enabled" | "disabled";
  translation_reasoning_effort: string | null;
  translation_model: string;
  default_chat_model: string;
  model_profiles: ModelProfile[];
  model_catalog: ModelCapability[];
  reasoning_effort: string | null;
  memory_model: string;
  memory_thinking_mode: "enabled" | "disabled";
  memory_reasoning_effort: string | null;
  tts_preprocess_model: string;
  tts_thinking_mode: "enabled" | "disabled";
  tts_reasoning_effort: string | null;
  group_director_model: string;
  group_director_thinking_mode: "inherit" | "enabled" | "disabled";
  group_director_reasoning_effort: string | null;
  temperature: number;
  reasoning_mode: boolean;
  context_history_limit: number;
  compression_min_batch_messages: number;
  lorebook_cache_friendly: boolean;
  claude_prompt_cache: boolean;
  retrieval_top_k: number;
  retrieval_min_importance: number;
  retrieval_max_distance: number;
  lorebook_scan_depth: number;
  lorebook_token_budget: number;
  lorebook_max_recursive_passes: number;
  cognition_max_words: number;
  retrieval_half_life_turns: number;
  retrieval_candidate_multiplier: number;
  max_tokens: number;
  top_p: number;
  presence_penalty: number;
  frequency_penalty: number;
  repetition_penalty: number;
}

export type SettingsUpdate = Partial<AppSettings>;

export interface UpdateSettingsResponse {
  message: string;
  updated: SettingsUpdate;
}

// ===================== 默认设定值 =====================

export const DEFAULT_SETTINGS: AppSettings = {
  chat_thinking_mode: "disabled",
  translation_thinking_mode: "disabled",
  translation_reasoning_effort: "high",
  translation_model: "",
  default_chat_model: "",
  model_profiles: [],
  model_catalog: [],
  reasoning_effort: null,
  memory_model: "",
  memory_thinking_mode: "disabled",
  memory_reasoning_effort: "high",
  tts_preprocess_model: "",
  tts_thinking_mode: "disabled",
  tts_reasoning_effort: "high",
  group_director_model: "",
  group_director_thinking_mode: "inherit",
  group_director_reasoning_effort: null,
  temperature: 0.7,
  reasoning_mode: false,
  context_history_limit: 15,
  compression_min_batch_messages: 12,
  lorebook_cache_friendly: true,
  claude_prompt_cache: true,
  retrieval_top_k: 3,
  retrieval_min_importance: 0.3,
  retrieval_max_distance: 1.2,
  lorebook_scan_depth: 5,
  lorebook_token_budget: 3000,
  lorebook_max_recursive_passes: 3,
  cognition_max_words: 200,
  retrieval_half_life_turns: 50,
  retrieval_candidate_multiplier: 3,
  max_tokens: 4096,
  top_p: 1.0,
  presence_penalty: 0.0,
  frequency_penalty: 0.0,
  repetition_penalty: 1.0,
};

// ===================== API 接口函数 =====================

/**
 * 获取当前的自定义对话及检索配置。
 * GET /utils/settings
 */
export async function getSettings(): Promise<AppSettings> {
  const settings = await request<AppSettings>("/utils/settings");
  return { ...DEFAULT_SETTINGS, ...settings,
    chat_thinking_mode: settings.chat_thinking_mode ?? (settings.reasoning_mode ? "enabled" : "disabled") };
}

/**
 * 更新自定义对话及检索配置（即时生效且持久化保存）。
 * PUT /utils/settings
 * 注意：所有字段皆为可选。仅上传的字段会被更新。
 */
export async function updateSettings(
  data: SettingsUpdate
): Promise<UpdateSettingsResponse> {
  const payload = { ...data };
  if (payload.chat_thinking_mode !== undefined) delete payload.reasoning_mode;
  return request<UpdateSettingsResponse>("/utils/settings", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}
