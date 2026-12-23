<template>
  <view class="panel-stack">
    <!-- 1. 古典藏书票风格「独立世界书库」入口卡 -->
    <view
      class="exlibris-card"
      role="button"
      aria-label="进入独立世界书库"
      tabindex="0"
      @tap="emit('open-lorebooks')"
      @keydown.enter.prevent="emit('open-lorebooks')"
      @keydown.space.prevent="emit('open-lorebooks')"
    >
      <view class="exlibris-ribbon" aria-hidden="true"></view>
      <view class="panel-action-left">
        <view class="exlibris-icon-box">
          <image class="exlibris-icon" src="/static/icons/modal_book_gray.svg" mode="aspectFit" />
        </view>
        <view class="panel-action-copy">
          <text class="exlibris-kicker atelier-mono">LOREBOOK ARCHIVE</text>
          <text class="exlibris-title atelier-serif">独立世界书库</text>
          <text class="panel-action-desc">管理公共设定集、关键词触发与条目优先级</text>
        </view>
      </view>
      <view class="exlibris-arrow-circle" aria-hidden="true">
        <image class="panel-chevron" src="/static/icons/settings_chevron.svg" mode="aspectFit" />
      </view>
    </view>

    <!-- 2. 记忆与认知检索分组 -->
    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">记忆与认知检索</text>
          <view v-if="hasMemoryDirty" class="dirty-dot"></view>
        </view>
        <text
          class="section-text-btn"
          role="button"
          aria-label="恢复记忆与世界参数默认"
          tabindex="0"
          @tap="emit('reset-section')"
          @keydown.enter.prevent="emit('reset-section')"
          @keydown.space.prevent="emit('reset-section')"
        >
          恢复默认
        </text>
      </view>

      <view class="panel-card">
        <!-- 3 格核心参数速览条 -->
        <view class="metric-strip">
          <view class="metric-cell">
            <text class="metric-label">召回上限</text>
            <text class="metric-value atelier-mono">{{ settings.retrieval_top_k }} 条</text>
          </view>
          <view class="metric-cell">
            <text class="metric-label">重要度门槛</text>
            <text class="metric-value atelier-mono">{{ settings.retrieval_min_importance.toFixed(2) }}</text>
          </view>
          <view class="metric-cell">
            <text class="metric-label">衰减半衰期</text>
            <text class="metric-value atelier-mono">{{ settings.retrieval_half_life_turns }} 轮</text>
          </view>
        </view>

        <view class="param-list">
          <!-- 检索记忆数量 -->
          <view class="param-row">
            <view class="param-header">
              <view class="param-copy">
                <view class="param-title-line">
                  <text class="param-name">检索记忆数量</text>
                  <view v-if="dirtyKeys.has('retrieval_top_k')" class="dirty-dot"></view>
                </view>
                <text class="param-desc">每次回复从长期记忆注入的最大条数</text>
              </view>
              <view class="stepper">
                <view
                  class="step-btn"
                  role="button"
                  aria-label="减少检索记忆数量"
                  tabindex="0"
                  @tap="stepInt('retrieval_top_k', -1, 1, 20)"
                  @keydown.enter.prevent="stepInt('retrieval_top_k', -1, 1, 20)"
                  @keydown.space.prevent="stepInt('retrieval_top_k', -1, 1, 20)"
                >
                  −
                </view>
                <text class="step-value atelier-mono">{{ settings.retrieval_top_k }}</text>
                <view
                  class="step-btn"
                  role="button"
                  aria-label="增加检索记忆数量"
                  tabindex="0"
                  @tap="stepInt('retrieval_top_k', 1, 1, 20)"
                  @keydown.enter.prevent="stepInt('retrieval_top_k', 1, 1, 20)"
                  @keydown.space.prevent="stepInt('retrieval_top_k', 1, 1, 20)"
                >
                  +
                </view>
              </view>
            </view>
            <view class="quick-pills">
              <view
                v-for="preset in [3, 5, 8, 12]"
                :key="preset"
                class="quick-pill"
                :class="{ 'is-active': settings.retrieval_top_k === preset }"
                role="button"
                :aria-pressed="settings.retrieval_top_k === preset"
                tabindex="0"
                @tap="setInt('retrieval_top_k', preset, 1, 20)"
                @keydown.enter.prevent="setInt('retrieval_top_k', preset, 1, 20)"
                @keydown.space.prevent="setInt('retrieval_top_k', preset, 1, 20)"
              >
                {{ preset }} 条
              </view>
            </view>
          </view>

          <!-- 记忆最低重要度 -->
          <view class="param-row">
            <view class="param-header">
              <view class="param-copy">
                <view class="param-title-line">
                  <text class="param-name">记忆最低重要度</text>
                  <view v-if="dirtyKeys.has('retrieval_min_importance')" class="dirty-dot"></view>
                </view>
                <text class="param-desc">过滤低于此重要度评分的记忆片段</text>
              </view>
              <text class="param-value-num atelier-mono">{{ settings.retrieval_min_importance.toFixed(2) }}</text>
            </view>
            <view class="slider-wrap">
              <slider
                class="param-slider"
                :value="Math.round(settings.retrieval_min_importance * 100)"
                :min="0"
                :max="100"
                :step="5"
                activeColor="#70ae9b"
                backgroundColor="rgba(124, 137, 131, 0.16)"
                block-color="#ffffff"
                block-size="16"
                @change="setFloat('retrieval_min_importance', Number($event.detail.value) / 100, 0, 1, 2)"
              />
              <view class="slider-bounds">
                <text class="slider-bound-text atelier-mono">0.00</text>
                <text class="slider-bound-text atelier-mono">1.00</text>
              </view>
            </view>
          </view>

          <!-- 记忆最大向量距离 -->
          <view class="param-row">
            <view class="param-header">
              <view class="param-copy">
                <view class="param-title-line">
                  <text class="param-name">记忆最大向量距离</text>
                  <view v-if="dirtyKeys.has('retrieval_max_distance')" class="dirty-dot"></view>
                </view>
                <text class="param-desc">控制语义匹配的宽松度，越小越精确</text>
              </view>
              <text class="param-value-num atelier-mono">{{ settings.retrieval_max_distance.toFixed(1) }}</text>
            </view>
            <view class="slider-wrap">
              <slider
                class="param-slider"
                :value="Math.round(settings.retrieval_max_distance * 10)"
                :min="5"
                :max="30"
                :step="1"
                activeColor="#70ae9b"
                backgroundColor="rgba(124, 137, 131, 0.16)"
                block-color="#ffffff"
                block-size="16"
                @change="setFloat('retrieval_max_distance', Number($event.detail.value) / 10, 0.5, 3.0, 1)"
              />
              <view class="slider-bounds">
                <text class="slider-bound-text atelier-mono">0.5 严格</text>
                <text class="slider-bound-text atelier-mono">3.0 宽松</text>
              </view>
            </view>
          </view>

          <!-- 记忆半衰期 / 候选池放大 / 认知摘要字数 -->
          <view v-for="item in memorySteppers" :key="item.key" class="param-row">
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
            <view v-if="item.presets.length" class="quick-pills">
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
                {{ preset }}{{ item.unit }}
              </view>
            </view>
          </view>
        </view>
      </view>
    </view>

    <!-- 3. 世界书触发与预算分组 -->
    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">世界书触发与预算</text>
          <view v-if="hasLorebookDirty" class="dirty-dot"></view>
        </view>
      </view>

      <view class="panel-card">
        <view class="param-list">
          <view v-for="item in lorebookSteppers" :key="item.key" class="param-row">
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
            <view v-if="item.presets.length" class="quick-pills">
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
                {{ preset }}{{ item.unit }}
              </view>
            </view>
          </view>
        </view>
      </view>
    </view>

    <!-- 4. 提示词缓存优化分组 -->
    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">提示词缓存优化</text>
          <view v-if="hasCacheDirty" class="dirty-dot"></view>
        </view>
      </view>

      <view class="panel-card">
        <view class="param-list">
          <!-- 滚动压缩批量阈值 -->
          <view class="param-row">
            <view class="param-header">
              <view class="param-copy">
                <view class="param-title-line">
                  <text class="param-name">滚动压缩批量阈值</text>
                  <view v-if="dirtyKeys.has('compression_min_batch_messages')" class="dirty-dot"></view>
                </view>
                <text class="param-desc">累计达到该过期消息条数才触发摘要，降低前缀变动频率</text>
              </view>
              <view class="stepper">
                <view
                  class="step-btn"
                  role="button"
                  aria-label="减少滚动压缩批量阈值"
                  tabindex="0"
                  @tap="stepInt('compression_min_batch_messages', -2, 4, 30)"
                  @keydown.enter.prevent="stepInt('compression_min_batch_messages', -2, 4, 30)"
                  @keydown.space.prevent="stepInt('compression_min_batch_messages', -2, 4, 30)"
                >
                  −
                </view>
                <text class="step-value atelier-mono">{{ settings.compression_min_batch_messages }}</text>
                <view
                  class="step-btn"
                  role="button"
                  aria-label="增加滚动压缩批量阈值"
                  tabindex="0"
                  @tap="stepInt('compression_min_batch_messages', 2, 4, 30)"
                  @keydown.enter.prevent="stepInt('compression_min_batch_messages', 2, 4, 30)"
                  @keydown.space.prevent="stepInt('compression_min_batch_messages', 2, 4, 30)"
                >
                  +
                </view>
              </view>
            </view>
            <view class="quick-pills">
              <view
                v-for="preset in [4, 8, 12, 16]"
                :key="preset"
                class="quick-pill"
                :class="{ 'is-active': settings.compression_min_batch_messages === preset }"
                role="button"
                :aria-pressed="settings.compression_min_batch_messages === preset"
                tabindex="0"
                @tap="setInt('compression_min_batch_messages', preset, 4, 30)"
                @keydown.enter.prevent="setInt('compression_min_batch_messages', preset, 4, 30)"
                @keydown.space.prevent="setInt('compression_min_batch_messages', preset, 4, 30)"
              >
                {{ preset }} 条
              </view>
            </view>
          </view>

          <!-- 世界书缓存友好布局 -->
          <view class="param-row">
            <view class="param-header">
              <view class="param-copy">
                <view class="param-title-line">
                  <text class="param-name">世界书缓存友好布局</text>
                  <view v-if="dirtyKeys.has('lorebook_cache_friendly')" class="dirty-dot"></view>
                </view>
                <text class="param-desc">将角色定义前后的动态知识移至本轮背景，保留常驻设定和对话示例的位置</text>
              </view>
              <view
                class="atelier-switch"
                :class="{ 'is-on': settings.lorebook_cache_friendly }"
                role="switch"
                aria-label="切换世界书缓存友好布局"
                :aria-checked="settings.lorebook_cache_friendly"
                tabindex="0"
                @tap="toggleBool('lorebook_cache_friendly')"
                @keydown.enter.prevent="toggleBool('lorebook_cache_friendly')"
                @keydown.space.prevent="toggleBool('lorebook_cache_friendly')"
              >
                <view class="atelier-switch-thumb"></view>
              </view>
            </view>
          </view>

          <!-- Claude 显式缓存断点 -->
          <view class="param-row">
            <view class="param-header">
              <view class="param-copy">
                <view class="param-title-line">
                  <text class="param-name">Claude 显式缓存断点</text>
                  <view v-if="dirtyKeys.has('claude_prompt_cache')" class="dirty-dot"></view>
                </view>
                <text class="param-desc">仅对 Claude 模型生效，不支持的中转将自动回退</text>
              </view>
              <view
                class="atelier-switch"
                :class="{ 'is-on': settings.claude_prompt_cache }"
                role="switch"
                aria-label="切换 Claude 显式缓存断点"
                :aria-checked="settings.claude_prompt_cache"
                tabindex="0"
                @tap="toggleBool('claude_prompt_cache')"
                @keydown.enter.prevent="toggleBool('claude_prompt_cache')"
                @keydown.space.prevent="toggleBool('claude_prompt_cache')"
              >
                <view class="atelier-switch-thumb"></view>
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
import { clampNumericSetting } from "@/utils/settingsDraft";

const props = defineProps<{
  settings: AppSettings;
  dirtyKeys: ReadonlySet<string>;
}>();

const emit = defineEmits<{
  (e: "change", patch: Partial<AppSettings>): void;
  (e: "reset-section"): void;
  (e: "open-lorebooks"): void;
}>();

type MemoryIntKey =
  | "retrieval_top_k"
  | "retrieval_half_life_turns"
  | "retrieval_candidate_multiplier"
  | "cognition_max_words"
  | "lorebook_scan_depth"
  | "lorebook_token_budget"
  | "lorebook_max_recursive_passes"
  | "compression_min_batch_messages";

type MemoryBoolKey = "lorebook_cache_friendly" | "claude_prompt_cache";

const hasMemoryDirty = computed(() =>
  [
    "retrieval_top_k",
    "retrieval_min_importance",
    "retrieval_max_distance",
    "retrieval_half_life_turns",
    "retrieval_candidate_multiplier",
    "cognition_max_words",
  ].some((key) => props.dirtyKeys.has(key)),
);

const hasLorebookDirty = computed(() =>
  [
    "lorebook_scan_depth",
    "lorebook_token_budget",
    "lorebook_max_recursive_passes",
  ].some((key) => props.dirtyKeys.has(key)),
);

const hasCacheDirty = computed(() =>
  [
    "compression_min_batch_messages",
    "lorebook_cache_friendly",
    "claude_prompt_cache",
  ].some((key) => props.dirtyKeys.has(key)),
);

const memorySteppers: Array<{
  key: MemoryIntKey;
  name: string;
  desc: string;
  min: number;
  max: number;
  step: number;
  presets: number[];
  unit: string;
}> = [
  {
    key: "retrieval_half_life_turns",
    name: "记忆半衰期",
    desc: "记忆权重随对话轮数衰减一半的轮数",
    min: 5,
    max: 500,
    step: 5,
    presets: [20, 50, 100, 200],
    unit: " 轮",
  },
  {
    key: "retrieval_candidate_multiplier",
    name: "候选池放大倍数",
    desc: "粗筛记忆候选用量相对于召回数的倍率",
    min: 1,
    max: 20,
    step: 1,
    presets: [],
    unit: "",
  },
  {
    key: "cognition_max_words",
    name: "认知摘要字数上限",
    desc: "角色微观认知状态摘要的最大字数",
    min: 50,
    max: 500,
    step: 50,
    presets: [100, 200, 350],
    unit: " 字",
  },
];

const lorebookSteppers: Array<{
  key: MemoryIntKey;
  name: string;
  desc: string;
  min: number;
  max: number;
  step: number;
  presets: number[];
  unit: string;
}> = [
  {
    key: "lorebook_scan_depth",
    name: "扫描历史深度",
    desc: "匹配世界书关键词时回溯的消息条数",
    min: 1,
    max: 20,
    step: 1,
    presets: [],
    unit: "",
  },
  {
    key: "lorebook_token_budget",
    name: "注入 Token 预算",
    desc: "单轮允许注入世界书设定的上限额度",
    min: 500,
    max: 10000,
    step: 500,
    presets: [1500, 3000, 6000],
    unit: "",
  },
  {
    key: "lorebook_max_recursive_passes",
    name: "递归级联层数",
    desc: "已激活条目内容继续触发其他条目的层数",
    min: 1,
    max: 10,
    step: 1,
    presets: [],
    unit: "",
  },
];

function setFloat(
  key: "retrieval_min_importance" | "retrieval_max_distance",
  value: number,
  min: number,
  max: number,
  decimals: number,
) {
  emit("change", {
    [key]: clampNumericSetting(value, min, max, decimals),
  } as Partial<AppSettings>);
}

function setInt(key: MemoryIntKey, value: number, min: number, max: number) {
  emit("change", {
    [key]: clampNumericSetting(value, min, max, 0),
  } as Partial<AppSettings>);
}

function stepInt(key: MemoryIntKey, delta: number, min: number, max: number) {
  const next = clampNumericSetting(props.settings[key] + delta, min, max, 0);
  if (next !== props.settings[key]) {
    emit("change", { [key]: next } as Partial<AppSettings>);
  }
}

function toggleBool(key: MemoryBoolKey) {
  emit("change", { [key]: !props.settings[key] } as Partial<AppSettings>);
}
</script>

<style scoped>
@import "./settingsPanels.css";

/* ===== 古典藏书票入口卡 ===== */
.exlibris-card {
  position: relative;
  padding: 24rpx 24rpx 24rpx 28rpx;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18rpx;
  border-radius: 28rpx;
  border: 1px solid rgba(112, 174, 155, 0.24);
  background: linear-gradient(
    138deg,
    var(--app-color-primary-soft, rgba(112, 174, 155, 0.14)) 0%,
    var(--app-color-surface-elevated, rgba(252, 253, 251, 0.94)) 72%
  );
  box-shadow: var(--app-shadow-soft, 0 8rpx 26rpx rgba(36, 58, 49, 0.05));
  cursor: pointer;
  overflow: hidden;
  transition: transform var(--app-motion-fast, 160ms) ease;
}

.exlibris-card:active {
  transform: scale(0.99);
}

.exlibris-card:focus-visible {
  outline: 4rpx solid rgba(66, 122, 106, 0.28);
  outline-offset: 2rpx;
}

.exlibris-ribbon {
  position: absolute;
  top: 20rpx;
  bottom: 20rpx;
  left: 0;
  width: 7rpx;
  border-radius: 0 999rpx 999rpx 0;
  background-color: var(--app-color-primary, #70ae9b);
}

.exlibris-icon-box {
  width: 72rpx;
  height: 72rpx;
  border-radius: 20rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--app-color-surface, #ffffff);
  box-shadow: 0 4rpx 14rpx rgba(36, 58, 49, 0.08);
  flex-shrink: 0;
}

.exlibris-icon {
  width: 36rpx;
  height: 36rpx;
  filter: var(--app-icon-filter, none);
}

.exlibris-kicker {
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 18rpx;
  font-weight: 700;
  letter-spacing: 1.8rpx;
}

.exlibris-title {
  color: var(--app-color-text-primary, #26332e);
  font-size: 31rpx;
  font-weight: 700;
}

.exlibris-arrow-circle {
  width: 52rpx;
  height: 52rpx;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--app-color-surface-muted, #eff3f0);
  flex-shrink: 0;
}

/* ===== 跨端开关控件 ===== */
.atelier-switch {
  width: 84rpx;
  height: 46rpx;
  padding: 4rpx;
  box-sizing: border-box;
  border-radius: 999rpx;
  border: 2rpx solid var(--app-color-border, rgba(38, 51, 46, 0.14));
  background-color: var(--app-color-surface-muted, #e6ece8);
  display: flex;
  align-items: center;
  flex-shrink: 0;
  cursor: pointer;
  transition:
    background-color var(--app-motion-fast, 160ms) ease,
    border-color var(--app-motion-fast, 160ms) ease;
}

.atelier-switch.is-on {
  background-color: var(--app-color-primary, #70ae9b);
  border-color: var(--app-color-primary-strong, #427a6a);
}

.atelier-switch:focus-visible {
  outline: 4rpx solid var(--app-focus-ring, rgba(66, 122, 106, 0.28));
  outline-offset: 2rpx;
}

.atelier-switch-thumb {
  width: 36rpx;
  height: 36rpx;
  border-radius: 50%;
  background-color: #ffffff;
  box-shadow: 0 2rpx 6rpx rgba(22, 34, 29, 0.2);
  transition: transform var(--app-motion-fast, 160ms) ease;
}

.atelier-switch.is-on .atelier-switch-thumb {
  transform: translateX(36rpx);
}

@media (prefers-reduced-motion: reduce) {
  .exlibris-card,
  .atelier-switch,
  .atelier-switch-thumb {
    transition: none;
  }
}
</style>
