<template>
  <view class="panel-stack">
    <!-- 1. 叙事风味仪表卡 (Tone & Pace Card) -->
    <view class="tone-hero-card" :class="`is-${mood.tone}`">
      <view class="tone-hero-glow" aria-hidden="true"></view>

      <view class="tone-hero-main">
        <view class="tone-copy">
          <text class="tone-eyebrow atelier-mono">TONE &amp; PACE</text>
          <text class="tone-title atelier-serif">{{ mood.label }}</text>
          <text class="tone-caption">{{ mood.caption }}</text>
        </view>
        <view class="tone-temp-box">
          <text class="tone-temp-num atelier-mono">{{ settings.temperature.toFixed(1) }}</text>
          <text class="tone-temp-label atelier-mono">TEMP</text>
        </view>
      </view>

      <view class="tone-metrics">
        <view class="tone-metric-item">
          <text class="tone-metric-label">上下文</text>
          <text class="tone-metric-value atelier-mono">{{ settings.context_history_limit }} 条</text>
        </view>
        <view class="tone-metric-divider"></view>
        <view class="tone-metric-item">
          <text class="tone-metric-label">最大输出</text>
          <text class="tone-metric-value atelier-mono">{{ settings.max_tokens }}</text>
        </view>
        <view class="tone-metric-divider"></view>
        <view class="tone-metric-item">
          <text class="tone-metric-label">Top P</text>
          <text class="tone-metric-value atelier-mono">{{ settings.top_p.toFixed(2) }}</text>
        </view>
      </view>
    </view>

    <!-- 2. 基础生成分组 -->
    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">基础生成</text>
          <view v-if="hasBasicDirty" class="dirty-dot"></view>
        </view>
        <text
          class="section-text-btn"
          role="button"
          aria-label="恢复生成参数默认"
          tabindex="0"
          @tap="emit('reset-section')"
          @keydown.enter.prevent="emit('reset-section')"
          @keydown.space.prevent="emit('reset-section')"
        >
          恢复默认
        </text>
      </view>

      <view class="panel-card">
        <view class="param-list">
          <!-- 创意温度 -->
          <view class="param-row" :class="{ 'is-disabled': constraints.temperature.disabled }">
            <view class="param-header">
              <view class="param-copy">
                <view class="param-title-line">
                  <text class="param-name">创意温度 (Temperature)</text>
                  <view v-if="dirtyKeys.has('temperature')" class="dirty-dot"></view>
                  <text v-if="constraints.temperature.disabled" class="lock-badge">{{ constraints.temperature.reason }}</text>
                </view>
                <text class="param-desc">控制输出随机性，越低越稳定，越高越富有变化</text>
              </view>
              <text class="param-value-num atelier-mono">{{ settings.temperature.toFixed(1) }}</text>
            </view>
            <view class="slider-wrap">
              <slider
                :disabled="constraints.temperature.disabled"
                class="param-slider"
                :value="Math.round(settings.temperature * 10)"
                :min="1"
                :max="20"
                :step="1"
                activeColor="#70ae9b"
                backgroundColor="rgba(124, 137, 131, 0.16)"
                block-color="#ffffff"
                block-size="16"
                @change="updateFloat('temperature', Number($event.detail.value) / 10, 0.1, 2.0, 1)"
              />
              <view class="slider-bounds">
                <text class="slider-bound-text atelier-mono">0.1 保守</text>
                <text class="slider-bound-text atelier-mono">2.0 奔放</text>
              </view>
            </view>
            <view class="quick-pills">
              <view
                v-for="preset in temperaturePresets"
                :key="preset.value"
                class="quick-pill"
                :class="{
                  'is-active': Math.abs(settings.temperature - preset.value) < 0.05,
                  'is-disabled': constraints.temperature.disabled,
                }"
                role="button"
                :aria-pressed="Math.abs(settings.temperature - preset.value) < 0.05"
                tabindex="0"
                @tap="!constraints.temperature.disabled && updateFloat('temperature', preset.value, 0.1, 2.0, 1)"
                @keydown.enter.prevent="!constraints.temperature.disabled && updateFloat('temperature', preset.value, 0.1, 2.0, 1)"
                @keydown.space.prevent="!constraints.temperature.disabled && updateFloat('temperature', preset.value, 0.1, 2.0, 1)"
              >
                {{ preset.label }}
              </view>
            </view>
          </view>

          <!-- 上下文消息数 & 最大输出 Token -->
          <view v-for="item in basicSteppers" :key="item.key" class="param-row">
            <view class="param-header">
              <view class="param-copy">
                <view class="param-title-line">
                  <text class="param-name">{{ item.name }}</text>
                  <view v-if="dirtyKeys.has(item.key)" class="dirty-dot"></view>
                </view>
                <text class="param-desc">{{ item.desc }}</text>
              </view>
              <view class="stepper">
                <view
                  class="step-btn"
                  role="button"
                  :aria-label="`减少${item.name}`"
                  tabindex="0"
                  @tap="stepInt(item.key, -item.step, item.min, item.max)"
                  @keydown.enter.prevent="stepInt(item.key, -item.step, item.min, item.max)"
                  @keydown.space.prevent="stepInt(item.key, -item.step, item.min, item.max)"
                >
                  −
                </view>
                <text class="step-value atelier-mono">{{ settings[item.key] }}</text>
                <view
                  class="step-btn"
                  role="button"
                  :aria-label="`增加${item.name}`"
                  tabindex="0"
                  @tap="stepInt(item.key, item.step, item.min, item.max)"
                  @keydown.enter.prevent="stepInt(item.key, item.step, item.min, item.max)"
                  @keydown.space.prevent="stepInt(item.key, item.step, item.min, item.max)"
                >
                  +
                </view>
              </view>
            </view>
            <view class="quick-pills">
              <view
                v-for="preset in item.presets"
                :key="preset"
                class="quick-pill"
                :class="{ 'is-active': settings[item.key] === preset }"
                role="button"
                :aria-pressed="settings[item.key] === preset"
                tabindex="0"
                @tap="setInt(item.key, preset, item.min, item.max)"
                @keydown.enter.prevent="setInt(item.key, preset, item.min, item.max)"
                @keydown.space.prevent="setInt(item.key, preset, item.min, item.max)"
              >
                {{ preset }}
              </view>
            </view>
          </view>
        </view>
      </view>
    </view>

    <!-- 3. 采样与重复惩罚分组 -->
    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">采样与重复惩罚</text>
          <view v-if="hasSamplingDirty" class="dirty-dot"></view>
        </view>
      </view>

      <view v-if="constraints.hasAnyConstraint" class="notice-banner">
        {{ constraints.summaryHint }}
      </view>

      <view class="panel-card">
        <view class="param-list">
          <view
            v-for="slider in samplingSliders"
            :key="slider.key"
            class="param-row"
            :class="{ 'is-disabled': slider.constraint.disabled }"
          >
            <view class="param-header">
              <view class="param-copy">
                <view class="param-title-line">
                  <text class="param-name">{{ slider.name }}</text>
                  <view v-if="dirtyKeys.has(slider.key)" class="dirty-dot"></view>
                  <text v-if="slider.constraint.disabled" class="lock-badge">{{ slider.constraint.reason }}</text>
                </view>
                <text class="param-desc">{{ slider.desc }}</text>
              </view>
              <text class="param-value-num atelier-mono">{{ Number(settings[slider.key]).toFixed(slider.decimals) }}</text>
            </view>
            <view class="slider-wrap">
              <slider
                :disabled="slider.constraint.disabled"
                class="param-slider"
                :value="Math.round((Number(settings[slider.key]) + slider.offset) * slider.scale)"
                :min="slider.sliderMin"
                :max="slider.sliderMax"
                :step="slider.sliderStep"
                activeColor="#70ae9b"
                backgroundColor="rgba(124, 137, 131, 0.16)"
                block-color="#ffffff"
                block-size="16"
                @change="
                  updateFloat(
                    slider.key,
                    Number($event.detail.value) / slider.scale - slider.offset,
                    slider.min,
                    slider.max,
                    slider.decimals,
                  )
                "
              />
              <view class="slider-bounds">
                <text class="slider-bound-text atelier-mono">{{ slider.minLabel }}</text>
                <text class="slider-bound-text atelier-mono">{{ slider.maxLabel }}</text>
              </view>
            </view>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import type { AppSettings } from "@/api/settings";
import {
  clampNumericSetting,
  describeTemperatureMood,
  getSamplingConstraints,
} from "@/utils/settingsDraft";

const props = defineProps<{
  settings: AppSettings;
  dirtyKeys: ReadonlySet<string>;
}>();

const emit = defineEmits<{
  (e: "change", patch: Partial<AppSettings>): void;
  (e: "reset-section"): void;
}>();

const constraints = computed(() => getSamplingConstraints(props.settings));
const mood = computed(() => describeTemperatureMood(props.settings.temperature));

const hasBasicDirty = computed(
  () =>
    props.dirtyKeys.has("temperature") ||
    props.dirtyKeys.has("context_history_limit") ||
    props.dirtyKeys.has("max_tokens"),
);

const hasSamplingDirty = computed(
  () =>
    props.dirtyKeys.has("top_p") ||
    props.dirtyKeys.has("presence_penalty") ||
    props.dirtyKeys.has("frequency_penalty") ||
    props.dirtyKeys.has("repetition_penalty"),
);

const temperaturePresets = [
  { value: 0.5, label: "0.5 冷静" },
  { value: 0.7, label: "0.7 均衡" },
  { value: 1.0, label: "1.0 活跃" },
  { value: 1.3, label: "1.3 奔放" },
];

type NumericKey =
  | "temperature"
  | "context_history_limit"
  | "max_tokens"
  | "top_p"
  | "presence_penalty"
  | "frequency_penalty"
  | "repetition_penalty";

const basicSteppers: Array<{
  key: "context_history_limit" | "max_tokens";
  name: string;
  desc: string;
  min: number;
  max: number;
  step: number;
  presets: number[];
}> = [
  {
    key: "context_history_limit",
    name: "上下文消息数",
    desc: "每次请求附带的近期对话历史条数",
    min: 5,
    max: 100,
    step: 5,
    presets: [10, 20, 40, 60],
  },
  {
    key: "max_tokens",
    name: "最大输出 Token",
    desc: "单次回复允许生成的最大长度上限",
    min: 256,
    max: 16384,
    step: 256,
    presets: [1024, 2048, 4096, 8192],
  },
];

const samplingSliders = computed(() => [
  {
    key: "top_p" as NumericKey,
    name: "核采样 (Top P)",
    desc: "仅从概率累加达到此阈值的候选词中采样",
    decimals: 2,
    min: 0.1,
    max: 1.0,
    minLabel: "0.10",
    maxLabel: "1.00",
    scale: 100,
    offset: 0,
    sliderMin: 10,
    sliderMax: 100,
    sliderStep: 5,
    constraint: constraints.value.top_p,
  },
  {
    key: "presence_penalty" as NumericKey,
    name: "存在惩罚",
    desc: "对已出现过的词施加惩罚，鼓励切换新话题",
    decimals: 1,
    min: -2.0,
    max: 2.0,
    minLabel: "-2.0",
    maxLabel: "2.0",
    scale: 10,
    offset: 2,
    sliderMin: 0,
    sliderMax: 40,
    sliderStep: 1,
    constraint: constraints.value.presence_penalty,
  },
  {
    key: "frequency_penalty" as NumericKey,
    name: "频率惩罚",
    desc: "按词汇累计出现频次抑制重复用词",
    decimals: 1,
    min: -2.0,
    max: 2.0,
    minLabel: "-2.0",
    maxLabel: "2.0",
    scale: 10,
    offset: 2,
    sliderMin: 0,
    sliderMax: 40,
    sliderStep: 1,
    constraint: constraints.value.frequency_penalty,
  },
  {
    key: "repetition_penalty" as NumericKey,
    name: "重复度惩罚",
    desc: "乘积型防复读参数，1.0 表示不额外惩罚",
    decimals: 2,
    min: 0.5,
    max: 2.0,
    minLabel: "0.50",
    maxLabel: "2.00",
    scale: 100,
    offset: 0,
    sliderMin: 50,
    sliderMax: 200,
    sliderStep: 5,
    constraint: constraints.value.repetition_penalty,
  },
]);

function updateFloat(
  key: NumericKey,
  value: number,
  min: number,
  max: number,
  decimals: number,
) {
  emit("change", {
    [key]: clampNumericSetting(value, min, max, decimals),
  } as Partial<AppSettings>);
}

function setInt(
  key: "context_history_limit" | "max_tokens",
  value: number,
  min: number,
  max: number,
) {
  emit("change", {
    [key]: clampNumericSetting(value, min, max, 0),
  } as Partial<AppSettings>);
}

function stepInt(
  key: "context_history_limit" | "max_tokens",
  delta: number,
  min: number,
  max: number,
) {
  const next = clampNumericSetting(props.settings[key] + delta, min, max, 0);
  if (next !== props.settings[key]) {
    emit("change", { [key]: next } as Partial<AppSettings>);
  }
}
</script>

<style scoped>
@import "./settingsPanels.css";

/* ===== 叙事风味仪表卡 ===== */
.tone-hero-card {
  position: relative;
  padding: 26rpx 28rpx 22rpx;
  display: flex;
  flex-direction: column;
  gap: 20rpx;
  border-radius: 28rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background: linear-gradient(
    145deg,
    var(--app-color-surface-elevated, rgba(252, 253, 251, 0.96)) 0%,
    var(--app-color-surface-muted, #eff3f0) 100%
  );
  box-shadow: var(--app-shadow-soft, 0 8rpx 26rpx rgba(36, 58, 49, 0.05));
  overflow: hidden;
}

.tone-hero-glow {
  position: absolute;
  top: -64rpx;
  right: -40rpx;
  width: 220rpx;
  height: 220rpx;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(112, 174, 155, 0.22) 0%, transparent 72%);
  pointer-events: none;
}

.tone-hero-card.is-calm .tone-hero-glow {
  background: radial-gradient(circle, rgba(139, 184, 220, 0.24) 0%, transparent 72%);
}

.tone-hero-card.is-vivid .tone-hero-glow,
.tone-hero-card.is-wild .tone-hero-glow {
  background: radial-gradient(circle, rgba(241, 201, 141, 0.28) 0%, transparent 72%);
}

.tone-hero-main {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
}

.tone-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6rpx;
}

.tone-eyebrow {
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 19rpx;
  font-weight: 700;
  letter-spacing: 2rpx;
}

.tone-title {
  color: var(--app-color-text-primary, #26332e);
  font-size: 36rpx;
  font-weight: 700;
}

.tone-caption {
  color: var(--app-color-text-secondary, #64716b);
  font-size: 22rpx;
}

.tone-temp-box {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  flex-shrink: 0;
}

.tone-temp-num {
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 52rpx;
  font-weight: 700;
  line-height: 1;
}

.tone-temp-label {
  margin-top: 4rpx;
  color: var(--app-color-text-muted, #8a9790);
  font-size: 18rpx;
  letter-spacing: 1.4rpx;
}

.tone-metrics {
  position: relative;
  z-index: 1;
  padding: 14rpx 8rpx 2rpx;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.tone-metric-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2rpx;
}

.tone-metric-label {
  color: var(--app-color-text-muted, #8a9790);
  font-size: 19rpx;
}

.tone-metric-value {
  color: var(--app-color-text-primary, #26332e);
  font-size: 24rpx;
  font-weight: 680;
}

.tone-metric-divider {
  width: 1px;
  height: 28rpx;
  background-color: var(--app-color-border, rgba(38, 51, 46, 0.08));
}
</style>
