const test = require("node:test");
const assert = require("node:assert/strict");
const { createLoader } = require("./helpers/load-ts.cjs");

function loadDraftModule() {
  const load = createLoader({
    mocks: {
      "./config": { request: async () => ({}) },
    },
  });
  const settingsMod = load("api/settings.ts");
  const draftMod = load("utils/settingsDraft.ts");
  return { ...draftMod, DEFAULT_SETTINGS: settingsMod.DEFAULT_SETTINGS };
}

test("cloneAppSettings deep-clones model_profiles, efforts, and model_catalog", () => {
  const { cloneAppSettings, DEFAULT_SETTINGS } = loadDraftModule();
  const origin = {
    ...DEFAULT_SETTINGS,
    model_profiles: [{ id: "m1", label: "M1", adapter: "deepseek", thinking: "toggle", efforts: ["low", "high"] }],
    model_catalog: [{ id: "c1", label: "C1", adapter: "compatible", thinking: "unsupported", efforts: [] }],
  };
  const copy = cloneAppSettings(origin);
  copy.model_profiles[0].label = "Changed";
  copy.model_profiles[0].efforts.push("max");
  copy.model_catalog[0].efforts.push("low");

  assert.equal(origin.model_profiles[0].label, "M1");
  assert.deepEqual(Array.from(origin.model_profiles[0].efforts), ["low", "high"]);
  assert.deepEqual(Array.from(origin.model_catalog[0].efforts), []);
});

test("diffEngineSettings ignores float noise, model_catalog, and reasoning_mode", () => {
  const { cloneAppSettings, diffEngineSettings, DEFAULT_SETTINGS } = loadDraftModule();
  const saved = cloneAppSettings({
    ...DEFAULT_SETTINGS,
    default_chat_model: "deepseek-flash",
    temperature: 0.7,
    model_catalog: [{ id: "a", label: "A", adapter: "compatible", thinking: "unsupported", efforts: [] }],
  });
  const draft = cloneAppSettings(saved);
  draft.temperature = 0.7000001;
  draft.reasoning_mode = true;
  draft.model_catalog = [];
  assert.deepEqual(Array.from(diffEngineSettings(saved, draft)), []);

  draft.temperature = 0.9;
  draft.retrieval_top_k = 6;
  assert.deepEqual(Array.from(diffEngineSettings(saved, draft)), ["temperature", "retrieval_top_k"]);
});

test("diffEngineSettings performs deep comparison on model_profiles", () => {
  const { cloneAppSettings, diffEngineSettings, DEFAULT_SETTINGS } = loadDraftModule();
  const saved = cloneAppSettings({
    ...DEFAULT_SETTINGS,
    model_profiles: [{ id: "m1", label: "Model 1", adapter: "deepseek", thinking: "toggle", efforts: ["low", "high"] }],
  });
  const draft = cloneAppSettings(saved);
  assert.deepEqual(Array.from(diffEngineSettings(saved, draft)), []);

  draft.model_profiles[0].efforts = ["low", "max"];
  assert.deepEqual(Array.from(diffEngineSettings(saved, draft)), ["model_profiles"]);

  draft.model_profiles[0].efforts = ["low", "high"];
  draft.model_profiles[0].thinking = "always";
  assert.deepEqual(Array.from(diffEngineSettings(saved, draft)), ["model_profiles"]);
});

test("buildSettingsPatch excludes model_catalog, reasoning_mode, and blank required model IDs", () => {
  const { cloneAppSettings, buildSettingsPatch, DEFAULT_SETTINGS } = loadDraftModule();
  const saved = cloneAppSettings({
    ...DEFAULT_SETTINGS,
    default_chat_model: "deepseek-flash",
    memory_model: "deepseek-flash",
    translation_model: "deepseek-flash",
    tts_preprocess_model: "deepseek-flash",
    group_director_model: "deepseek-flash",
  });
  const draft = cloneAppSettings(saved);
  draft.default_chat_model = "   ";
  draft.memory_model = "";
  draft.group_director_model = "   ";
  draft.temperature = 1.1;
  draft.reasoning_mode = true;
  draft.model_catalog = [{ id: "x", label: "X", adapter: "compatible", thinking: "unsupported", efforts: [] }];
  draft.model_profiles = [{ id: "custom-1", label: "Custom", adapter: "compatible" }];

  const patch = buildSettingsPatch(saved, draft);
  assert.equal(Object.hasOwn(patch, "default_chat_model"), false);
  assert.equal(Object.hasOwn(patch, "memory_model"), false);
  assert.equal(Object.hasOwn(patch, "model_catalog"), false);
  assert.equal(Object.hasOwn(patch, "reasoning_mode"), false);
  assert.equal(patch.group_director_model, "   ");
  assert.equal(patch.temperature, 1.1);
  assert.equal(patch.model_profiles.length, 1);

  patch.model_profiles[0].label = "Mutated";
  assert.equal(draft.model_profiles[0].label, "Custom");
});

test("countDirtyBySection and resetSectionDefaults work per section independently", () => {
  const { cloneAppSettings, countDirtyBySection, resetSectionDefaults, diffEngineSettings, DEFAULT_SETTINGS } = loadDraftModule();
  const counts = {
    ...countDirtyBySection([
      "default_chat_model",
      "temperature",
      "max_tokens",
      "retrieval_top_k",
      "lorebook_token_budget",
    ]),
  };
  assert.deepEqual(counts, { models: 1, generation: 2, memory: 2 });

  const custom = cloneAppSettings({
    ...DEFAULT_SETTINGS,
    default_chat_model: "custom-chat",
    temperature: 1.4,
    max_tokens: 8192,
    retrieval_top_k: 12,
    lorebook_token_budget: 6000,
  });
  const resetGen = resetSectionDefaults(custom, "generation");
  assert.equal(resetGen.temperature, DEFAULT_SETTINGS.temperature);
  assert.equal(resetGen.max_tokens, DEFAULT_SETTINGS.max_tokens);
  assert.equal(resetGen.retrieval_top_k, 12);
  assert.equal(resetGen.default_chat_model, "custom-chat");

  const resetMem = resetSectionDefaults(custom, "memory");
  assert.equal(resetMem.retrieval_top_k, DEFAULT_SETTINGS.retrieval_top_k);
  assert.equal(resetMem.lorebook_token_budget, DEFAULT_SETTINGS.lorebook_token_budget);
  assert.equal(resetMem.temperature, 1.4);
  assert.deepEqual(Array.from(diffEngineSettings(DEFAULT_SETTINGS, resetMem)).sort(), ["default_chat_model", "max_tokens", "temperature"]);
});

test("clampNumericSetting bounds and rounds safely", () => {
  const { clampNumericSetting } = loadDraftModule();
  assert.equal(clampNumericSetting(2.5, 0.1, 2.0, 1), 2.0);
  assert.equal(clampNumericSetting(-3, 0.1, 2.0, 1), 0.1);
  assert.equal(clampNumericSetting(0.3500000004, 0, 1, 2), 0.35);
  assert.equal(clampNumericSetting(Number.NaN, 5, 100, 0), 5);
});

test("getSamplingConstraints matches adapter and thinking lock rules", () => {
  const { getSamplingConstraints, DEFAULT_SETTINGS } = loadDraftModule();

  // compatible + no thinking: only temperature/penalties enabled, repetition_penalty enabled
  const compat = getSamplingConstraints({
    ...DEFAULT_SETTINGS,
    default_chat_model: "compat-1",
    chat_thinking_mode: "disabled",
    model_catalog: [{ id: "compat-1", label: "Compat", adapter: "compatible", thinking: "unsupported", efforts: [] }],
  });
  assert.equal(compat.temperature.disabled, false);
  assert.equal(compat.top_p.disabled, false);
  assert.equal(compat.repetition_penalty.disabled, false);
  assert.equal(compat.hasAnyConstraint, false);

  // deepseek flash with thinking disabled: top_p disabled, repetition_penalty disabled
  const dsFlashOff = getSamplingConstraints({
    ...DEFAULT_SETTINGS,
    default_chat_model: "deepseek-flash",
    chat_thinking_mode: "disabled",
    model_catalog: [{ id: "deepseek-flash", label: "DS Flash", adapter: "deepseek", thinking: "toggle", efforts: ["low", "high"] }],
  });
  assert.equal(dsFlashOff.temperature.disabled, false);
  assert.equal(dsFlashOff.top_p.disabled, true);
  assert.equal(dsFlashOff.repetition_penalty.disabled, true);
  assert.equal(dsFlashOff.hasAnyConstraint, true);

  // deepseek flash with thinking enabled: temperature/penalties disabled, top_p enabled
  const dsFlashOn = getSamplingConstraints({
    ...DEFAULT_SETTINGS,
    default_chat_model: "deepseek-flash",
    chat_thinking_mode: "enabled",
    model_catalog: [{ id: "deepseek-flash", label: "DS Flash", adapter: "deepseek", thinking: "toggle", efforts: ["low", "high"] }],
  });
  assert.equal(dsFlashOn.temperature.disabled, true);
  assert.equal(dsFlashOn.presence_penalty.disabled, true);
  assert.equal(dsFlashOn.frequency_penalty.disabled, true);
  assert.equal(dsFlashOn.top_p.disabled, false);
  assert.equal(dsFlashOn.repetition_penalty.disabled, true);

  // reasoning adapter: always thinking, all locked
  const reasoning = getSamplingConstraints({
    ...DEFAULT_SETTINGS,
    default_chat_model: "o3",
    chat_thinking_mode: "disabled",
    model_catalog: [{ id: "o3", label: "O3", adapter: "reasoning", thinking: "always", efforts: ["low", "high"] }],
  });
  assert.equal(reasoning.temperature.disabled, true);
  assert.equal(reasoning.top_p.disabled, true);
  assert.equal(reasoning.repetition_penalty.disabled, true);
});

test("describeTemperatureMood maps temperature intervals to editorial mood tones", () => {
  const { describeTemperatureMood } = loadDraftModule();
  assert.equal(describeTemperatureMood(0.4).tone, "calm");
  assert.equal(describeTemperatureMood(0.55).label, "沉静克制");
  assert.equal(describeTemperatureMood(0.7).tone, "balanced");
  assert.equal(describeTemperatureMood(0.85).label, "温润均衡");
  assert.equal(describeTemperatureMood(1.0).tone, "vivid");
  assert.equal(describeTemperatureMood(1.4).tone, "wild");
  assert.equal(describeTemperatureMood(1.4).label, "瑰丽奔放");
});

test("buildThinkingLevelOptions and resolveActiveThinkingLevel handle toggle, always, and unsupported models", () => {
  const { buildThinkingLevelOptions, resolveActiveThinkingLevel } = loadDraftModule();

  assert.deepEqual(Array.from(buildThinkingLevelOptions(null)), []);

  const dsCap = {
    id: "deepseek-flash",
    label: "DeepSeek Flash",
    adapter: "deepseek",
    thinking: "toggle",
    efforts: ["low", "high", "max"],
  };
  const dsOptions = Array.from(buildThinkingLevelOptions(dsCap)).map((item) => ({ ...item }));
  assert.deepEqual(dsOptions, [
    { value: "disabled", label: "关闭", isOff: true },
    { value: "low", label: "低", isOff: false },
    { value: "high", label: "高", isOff: false },
    { value: "max", label: "最高", isOff: false },
  ]);
  assert.equal(
    resolveActiveThinkingLevel({ chat_thinking_mode: "disabled", reasoning_effort: "high" }, dsCap),
    "disabled",
  );
  assert.equal(
    resolveActiveThinkingLevel({ chat_thinking_mode: "enabled", reasoning_effort: "medium" }, dsCap),
    "high",
  );

  const alwaysCap = {
    id: "o3",
    label: "O3",
    adapter: "reasoning",
    thinking: "always",
    efforts: [],
  };
  assert.deepEqual(
    Array.from(buildThinkingLevelOptions(alwaysCap)).map((item) => ({ ...item })),
    [{ value: "enabled", label: "开启", isOff: false }],
  );
  assert.equal(
    resolveActiveThinkingLevel({ chat_thinking_mode: "disabled", reasoning_effort: null }, alwaysCap),
    "enabled",
  );

  const plainCap = {
    id: "gpt-4o",
    label: "GPT-4o",
    adapter: "compatible",
    thinking: "unsupported",
    efforts: [],
  };
  assert.deepEqual(
    Array.from(buildThinkingLevelOptions(plainCap)).map((item) => ({ ...item })),
    [{ value: "disabled", label: "关闭", isOff: true }],
  );
  assert.equal(
    resolveActiveThinkingLevel({ chat_thinking_mode: "enabled", reasoning_effort: "high" }, plainCap),
    "disabled",
  );
});

test("prompt cache settings track dirty counts, patch payloads, and memory resets", () => {
  const {
    cloneAppSettings,
    diffEngineSettings,
    buildSettingsPatch,
    countDirtyBySection,
    resetSectionDefaults,
    DEFAULT_SETTINGS,
  } = loadDraftModule();

  assert.equal(DEFAULT_SETTINGS.compression_min_batch_messages, 12);
  assert.equal(DEFAULT_SETTINGS.lorebook_cache_friendly, true);
  assert.equal(DEFAULT_SETTINGS.claude_prompt_cache, true);

  const saved = cloneAppSettings(DEFAULT_SETTINGS);
  const draft = cloneAppSettings(DEFAULT_SETTINGS);
  draft.compression_min_batch_messages = 16;
  draft.lorebook_cache_friendly = false;
  draft.claude_prompt_cache = false;

  const dirtyKeys = Array.from(diffEngineSettings(saved, draft)).sort();
  assert.deepEqual(dirtyKeys, [
    "claude_prompt_cache",
    "compression_min_batch_messages",
    "lorebook_cache_friendly",
  ]);
  assert.deepEqual(
    { ...countDirtyBySection(dirtyKeys) },
    { models: 0, generation: 0, memory: 3 },
  );

  const patch = buildSettingsPatch(saved, draft);
  assert.deepEqual(
    { ...patch },
    {
      compression_min_batch_messages: 16,
      lorebook_cache_friendly: false,
      claude_prompt_cache: false,
    },
  );

  const resetMem = resetSectionDefaults(draft, "memory");
  assert.equal(resetMem.compression_min_batch_messages, 12);
  assert.equal(resetMem.lorebook_cache_friendly, true);
  assert.equal(resetMem.claude_prompt_cache, true);
  assert.deepEqual(Array.from(diffEngineSettings(saved, resetMem)), []);
});
