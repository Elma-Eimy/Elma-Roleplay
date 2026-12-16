import { DEFAULT_SETTINGS, type AppSettings, type SettingsUpdate } from "@/api/settings";
import { EMPTY_GENERATION, type ModelCapability, type ModelProfile } from "@/types/generation";
import { effectiveGeneration, effortLabel } from "@/utils/generation";

export type SettingsSection =
  | "models"
  | "generation"
  | "memory"
  | "appearance"
  | "connection";

export const MODEL_SETTING_KEYS = [
  "default_chat_model",
  "chat_thinking_mode",
  "reasoning_effort",
  "model_profiles",
  "translation_model",
  "translation_thinking_mode",
  "translation_reasoning_effort",
  "memory_model",
  "memory_thinking_mode",
  "memory_reasoning_effort",
  "tts_preprocess_model",
  "tts_thinking_mode",
  "tts_reasoning_effort",
  "group_director_model",
  "group_director_thinking_mode",
  "group_director_reasoning_effort",
] as const satisfies ReadonlyArray<keyof AppSettings>;

export const GENERATION_SETTING_KEYS = [
  "temperature",
  "context_history_limit",
  "max_tokens",
  "top_p",
  "presence_penalty",
  "frequency_penalty",
  "repetition_penalty",
] as const satisfies ReadonlyArray<keyof AppSettings>;

export const MEMORY_SETTING_KEYS = [
  "retrieval_top_k",
  "retrieval_min_importance",
  "retrieval_max_distance",
  "retrieval_half_life_turns",
  "retrieval_candidate_multiplier",
  "cognition_max_words",
  "lorebook_scan_depth",
  "lorebook_token_budget",
  "lorebook_max_recursive_passes",
  "compression_min_batch_messages",
  "lorebook_cache_friendly",
  "claude_prompt_cache",
] as const satisfies ReadonlyArray<keyof AppSettings>;

export const EDITABLE_ENGINE_KEYS = [
  ...MODEL_SETTING_KEYS,
  ...GENERATION_SETTING_KEYS,
  ...MEMORY_SETTING_KEYS,
] as const satisfies ReadonlyArray<keyof AppSettings>;

const NON_EMPTY_MODEL_KEYS = new Set<keyof AppSettings>([
  "default_chat_model",
  "memory_model",
  "tts_preprocess_model",
  "translation_model",
]);

const MODEL_KEY_SET = new Set<keyof AppSettings>(MODEL_SETTING_KEYS);
const GENERATION_KEY_SET = new Set<keyof AppSettings>(GENERATION_SETTING_KEYS);
const MEMORY_KEY_SET = new Set<keyof AppSettings>(MEMORY_SETTING_KEYS);

function cloneProfile(profile: ModelProfile): ModelProfile {
  return {
    ...profile,
    efforts: Array.isArray(profile.efforts) ? [...profile.efforts] : profile.efforts ?? null,
  };
}

function cloneCatalogItem(item: ModelCapability): ModelCapability {
  return {
    ...item,
    efforts: Array.isArray(item.efforts) ? [...item.efforts] : [],
  };
}

/** 深拷贝应用设置草稿，避免 model_profiles 与 model_catalog 共享数组引用。 */
export function cloneAppSettings(settings: AppSettings): AppSettings {
  return {
    ...settings,
    model_profiles: Array.isArray(settings.model_profiles)
      ? settings.model_profiles.map(cloneProfile)
      : [],
    model_catalog: Array.isArray(settings.model_catalog)
      ? settings.model_catalog.map(cloneCatalogItem)
      : [],
  };
}

function normalizeProfileForCompare(profile: ModelProfile) {
  return {
    id: String(profile.id ?? ""),
    label: String(profile.label ?? ""),
    adapter: profile.adapter ?? "compatible",
    thinking: profile.thinking ?? null,
    efforts: Array.isArray(profile.efforts) ? profile.efforts.map((item) => String(item)) : null,
  };
}

function areProfilesEqual(a: ModelProfile[] | undefined, b: ModelProfile[] | undefined): boolean {
  const left = Array.isArray(a) ? a : [];
  const right = Array.isArray(b) ? b : [];
  if (left.length !== right.length) return false;
  for (let index = 0; index < left.length; index += 1) {
    const p1 = normalizeProfileForCompare(left[index]);
    const p2 = normalizeProfileForCompare(right[index]);
    if (
      p1.id !== p2.id ||
      p1.label !== p2.label ||
      p1.adapter !== p2.adapter ||
      p1.thinking !== p2.thinking
    ) {
      return false;
    }
    if ((p1.efforts === null) !== (p2.efforts === null)) return false;
    if (p1.efforts && p2.efforts) {
      if (p1.efforts.length !== p2.efforts.length) return false;
      for (let j = 0; j < p1.efforts.length; j += 1) {
        if (p1.efforts[j] !== p2.efforts[j]) return false;
      }
    }
  }
  return true;
}

function areSettingValuesEqual(key: keyof AppSettings, a: unknown, b: unknown): boolean {
  if (key === "model_profiles") {
    return areProfilesEqual(a as ModelProfile[] | undefined, b as ModelProfile[] | undefined);
  }
  if (typeof a === "number" && typeof b === "number") {
    return Math.abs(a - b) <= 1e-6;
  }
  return (a ?? null) === (b ?? null);
}

/** 对比已保存基线与当前草稿，返回发生变更的可编辑引擎字段名列表。 */
export function diffEngineSettings(
  saved: AppSettings,
  draft: AppSettings,
): (keyof AppSettings)[] {
  const changed: (keyof AppSettings)[] = [];
  for (const key of EDITABLE_ENGINE_KEYS) {
    if (!areSettingValuesEqual(key, saved[key], draft[key])) {
      changed.push(key);
    }
  }
  return changed;
}

/** 生成用于 PUT /utils/settings 的最小差量更新载荷，排除只读目录、遗留别名与空模型 ID。 */
export function buildSettingsPatch(
  saved: AppSettings,
  draft: AppSettings,
): SettingsUpdate {
  const dirtyKeys = diffEngineSettings(saved, draft);
  const patch: Record<string, unknown> = {};
  for (const key of dirtyKeys) {
    const value = draft[key];
    if (NON_EMPTY_MODEL_KEYS.has(key)) {
      if (typeof value !== "string" || !value.trim()) continue;
      patch[key] = value.trim();
      continue;
    }
    if (key === "model_profiles") {
      patch[key] = Array.isArray(value) ? (value as ModelProfile[]).map(cloneProfile) : [];
      continue;
    }
    patch[key] = value;
  }
  return patch as SettingsUpdate;
}

/** 统计各后端配置分区的未保存字段数量。 */
export function countDirtyBySection(
  dirtyKeys: ReadonlyArray<keyof AppSettings>,
): Record<"models" | "generation" | "memory", number> {
  const counts = { models: 0, generation: 0, memory: 0 };
  for (const key of dirtyKeys) {
    if (MODEL_KEY_SET.has(key)) counts.models += 1;
    else if (GENERATION_KEY_SET.has(key)) counts.generation += 1;
    else if (MEMORY_KEY_SET.has(key)) counts.memory += 1;
  }
  return counts;
}

/** 仅将生成与采样或记忆与世界分组恢复为默认参数，不影响其他分组。 */
export function resetSectionDefaults(
  draft: AppSettings,
  section: "generation" | "memory",
): AppSettings {
  const next = cloneAppSettings(draft);
  const keys = section === "generation" ? GENERATION_SETTING_KEYS : MEMORY_SETTING_KEYS;
  const target = next as unknown as Record<string, unknown>;
  const source = DEFAULT_SETTINGS as unknown as Record<string, unknown>;
  for (const key of keys) {
    target[key] = source[key];
  }
  return next;
}

/** 将数值设置裁剪到合法区间并按指定小数位舍入。 */
export function clampNumericSetting(
  value: number,
  min: number,
  max: number,
  decimals = 0,
): number {
  const safeValue = Number.isFinite(value) ? value : min;
  const clamped = Math.min(max, Math.max(min, safeValue));
  const factor = 10 ** Math.max(0, decimals);
  return Math.round(clamped * factor) / factor;
}

export interface SamplingConstraint {
  disabled: boolean;
  reason: string;
}

export interface SamplingConstraints {
  modelLabel: string;
  adapter: string;
  thinking: boolean;
  temperature: SamplingConstraint;
  top_p: SamplingConstraint;
  presence_penalty: SamplingConstraint;
  frequency_penalty: SamplingConstraint;
  repetition_penalty: SamplingConstraint;
  hasAnyConstraint: boolean;
  summaryHint: string;
}

/** 根据当前默认模型与思考模式计算各采样参数是否受限及说明原因。 */
export function getSamplingConstraints(settings: AppSettings): SamplingConstraints {
  const effective = effectiveGeneration(settings, EMPTY_GENERATION);
  const adapter = effective.capability?.adapter || "";
  const thinking = effective.thinking;

  const thinkingLock: SamplingConstraint = thinking
    ? { disabled: true, reason: "思考开启时由模型托管" }
    : { disabled: false, reason: "" };

  let topP: SamplingConstraint = { disabled: false, reason: "" };
  if (adapter === "reasoning") {
    topP = { disabled: true, reason: "推理适配器由模型托管" };
  } else if (
    adapter === "deepseek" &&
    (/flash/i.test(effective.id) ? !thinking : thinking)
  ) {
    topP = { disabled: true, reason: "当前模型思考状态下不适用" };
  }

  const repetitionPenalty: SamplingConstraint =
    adapter !== "compatible"
      ? { disabled: true, reason: "仅通用兼容适配器生效" }
      : { disabled: false, reason: "" };

  const disabledItems = [
    thinkingLock.disabled ? "温度/存在/频率惩罚" : "",
    topP.disabled ? "Top P" : "",
    repetitionPenalty.disabled ? "重复度惩罚" : "",
  ].filter(Boolean);

  const hasAnyConstraint = disabledItems.length > 0;
  const summaryHint = hasAnyConstraint
    ? `当前默认模型（${effective.label}${thinking ? " · 思考开启" : ""}）下，${disabledItems.join("、")}由模型或适配器托管，已自动锁定。`
    : "";

  return {
    modelLabel: effective.label,
    adapter,
    thinking,
    temperature: thinkingLock,
    top_p: topP,
    presence_penalty: thinkingLock,
    frequency_penalty: thinkingLock,
    repetition_penalty: repetitionPenalty,
    hasAnyConstraint,
    summaryHint,
  };
}

export interface TemperatureMood {
  label: string;
  caption: string;
  tone: "calm" | "balanced" | "vivid" | "wild";
}

/** 根据创意温度数值返回叙事风味定性与诠释文案。 */
export function describeTemperatureMood(temperature: number): TemperatureMood {
  if (temperature <= 0.55) {
    return { label: "沉静克制", caption: "逻辑缜密 · 紧贴人设与事实", tone: "calm" };
  }
  if (temperature <= 0.85) {
    return { label: "温润均衡", caption: "自然流畅 · 兼顾文采与稳定", tone: "balanced" };
  }
  if (temperature <= 1.25) {
    return { label: "灵动鲜活", caption: "富有想象 · 台词与细节更跳跃", tone: "vivid" };
  }
  return { label: "瑰丽奔放", caption: "发散强烈 · 适合奇幻与戏剧张力", tone: "wild" };
}

export interface ThinkingLevelOption {
  value: string;
  label: string;
  isOff: boolean;
}

/** 生成可视化思考深度档位条的可选项列表。 */
export function buildThinkingLevelOptions(
  capability: ModelCapability | null | undefined,
): ThinkingLevelOption[] {
  if (!capability) return [];
  const options: ThinkingLevelOption[] = [];
  if (capability.thinking !== "always") {
    options.push({ value: "disabled", label: "关闭", isOff: true });
  }
  if (capability.thinking !== "unsupported") {
    if (capability.efforts.length) {
      for (const value of capability.efforts) {
        options.push({ value, label: effortLabel(value), isOff: false });
      }
    } else {
      options.push({ value: "enabled", label: "开启", isOff: false });
    }
  }
  return options;
}

/** 解析当前模型能力下处于激活状态的思考档位值。 */
export function resolveActiveThinkingLevel(
  settings: Pick<AppSettings, "chat_thinking_mode" | "reasoning_effort">,
  capability: ModelCapability | null | undefined,
): string {
  if (!capability || capability.thinking === "unsupported") return "disabled";
  const isOn = capability.thinking === "always" || settings.chat_thinking_mode === "enabled";
  if (!isOn) return "disabled";
  const efforts = capability.efforts || [];
  if (!efforts.length) return "enabled";
  let effort = settings.reasoning_effort || "high";
  if (capability.adapter === "deepseek" && !efforts.includes(effort)) {
    effort =
      ({ minimal: "low", medium: "high", xhigh: "high", ultra: "max" } as Record<string, string>)[
        effort
      ] || effort;
  }
  if (efforts.includes(effort)) return effort;
  if (efforts.includes("high")) return "high";
  return efforts[0] || "enabled";
}
