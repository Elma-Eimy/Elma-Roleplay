<template>
  <view class="editor app-card">
    <view class="editor-head">
      <text class="title">模型单价</text>
      <text class="unit-badge">¥ / 百万 Token</text>
    </view>
    <text class="hint">仅保存在本机，按当前单价估算账本费用</text>

    <view class="model-list">
      <view v-for="row in drafts" :key="row.model" class="model-card">
        <view class="model-head">
          <text class="name">{{ row.model }}</text>
          <text
            v-if="hasAnyField(row.fields)"
            class="clear-btn"
            role="button"
            tabindex="0"
            @tap="clearRow(row)"
            @keydown.enter.prevent="clearRow(row)"
            @keydown.space.prevent="clearRow(row)"
          >清空</text>
        </view>

        <view class="rate-list">
          <view v-for="(meta, i) in rateFields" :key="meta.label" class="rate-row">
            <view class="rate-meta">
              <view class="rate-dot" :style="{ backgroundColor: meta.color }"></view>
              <view class="rate-copy">
                <text class="rate-label">{{ meta.label }}</text>
                <text class="rate-sub">{{ meta.sub }}</text>
              </view>
            </view>

            <view
              class="input-shell"
              :class="{ 'is-focused': focusedKey === row.model + ':' + i }"
            >
              <text class="currency">¥</text>
              <input
                v-model="row.fields[i]"
                class="price-input"
                type="digit"
                :aria-label="row.model + ' ' + meta.label"
                placeholder="未设置"
                placeholder-class="price-placeholder"
                @focus="focusedKey = row.model + ':' + i"
                @blur="focusedKey = ''"
              />
              <text class="per-unit">/M</text>
            </view>
          </view>
        </view>
      </view>
    </view>

    <text class="footnote">缓存写入按普通输入计价，整行留空可移除单价。</text>
    <view v-if="error" class="error-banner">
      <text class="error-text">{{ error }}</text>
    </view>
    <view class="actions">
      <button class="cancel" @tap="emit('close')">取消</button>
      <button class="save" @tap="submit">保存单价</button>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { parsePrice, type ModelPrice } from "@/utils/dashboardLedger";

const props = defineProps<{ models: string[]; prices: ModelPrice[]; storageKey: string }>();
const emit = defineEmits<{ close: []; save: [prices: ModelPrice[]] }>();
const rateFields = [
  { label: "普通输入", sub: "未命中缓存", color: "#86a9c5" },
  { label: "缓存读取", sub: "命中缓存折扣", color: "var(--app-color-primary-strong, #427a6a)" },
  { label: "回复输出", sub: "生成含推理", color: "#dca656" },
] as const;
const error = ref("");
const focusedKey = ref("");
const drafts = ref(props.models.map((model) => {
  const price = props.prices.find((p) => p.model === model);
  return { model, fields: price ? [price.input, price.cached, price.output].map(String) : ["", "", ""] };
}));

function hasAnyField(fields: string[]) {
  return fields.some((v) => v.trim().length > 0);
}

function clearRow(row: { model: string; fields: string[] }) {
  row.fields = ["", "", ""];
  error.value = "";
}

function submit() {
  const prices = props.prices.filter((p) => !props.models.includes(p.model));
  for (const row of drafts.value) {
    if (row.fields.every((v) => !v.trim())) continue;
    const price = parsePrice(row.model, row.fields);
    if (!price) {
      error.value = row.model + " 请填全三项非负单价，或整行留空";
      return;
    }
    prices.push(price);
  }
  try {
    uni.setStorageSync(props.storageKey, prices);
    emit("save", prices);
  } catch {
    error.value = "本机存储不可用，单价未保存";
  }
}
</script>

<style scoped>
.editor {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 18px;
  background-color: var(--app-color-surface, #ffffff);
  color: var(--app-color-text-primary);
}
.editor-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.title {
  font: 700 18px/1.25 var(--app-font-serif, serif);
  color: var(--app-color-text-primary);
}
.unit-badge {
  padding: 3px 10px;
  border-radius: 999rpx;
  background: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 11px;
  font-weight: 600;
  flex-shrink: 0;
}
.hint,
.footnote {
  color: var(--app-color-text-secondary);
  font-size: 12px;
  line-height: 1.5;
}
.footnote {
  color: var(--app-color-text-muted);
}
.model-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.model-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
  border-radius: 14px;
  background: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}
.model-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.name {
  font-size: 14px;
  font-weight: 650;
  color: var(--app-color-text-primary);
  overflow-wrap: anywhere;
  min-width: 0;
}
.clear-btn {
  flex-shrink: 0;
  padding: 2px 9px;
  border-radius: 999rpx;
  background: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  color: var(--app-color-text-secondary);
  font-size: 11px;
  font-weight: 600;
  line-height: 20px;
  cursor: pointer;
}
.rate-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.rate-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.rate-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex: 1;
}
.rate-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.rate-copy {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}
.rate-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--app-color-text-primary);
  line-height: 1.3;
}
.rate-sub {
  font-size: 11px;
  color: var(--app-color-text-muted);
  line-height: 1.3;
}
.input-shell {
  width: 146px;
  height: 40px;
  padding: 0 10px;
  border-radius: 10px;
  background: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  display: flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
  box-sizing: border-box;
  transition:
    border-color var(--app-motion-fast, 160ms) ease,
    box-shadow var(--app-motion-fast, 160ms) ease;
}
.input-shell.is-focused {
  border-color: var(--app-color-primary-strong, #427a6a);
  box-shadow: 0 0 0 3px var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}
.currency,
.per-unit {
  font-size: 12px;
  font-weight: 600;
  color: var(--app-color-text-muted);
  flex-shrink: 0;
  line-height: 1;
}
.price-input {
  flex: 1;
  min-width: 0;
  height: 100%;
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: var(--app-color-text-primary);
  background: transparent;
  border: none;
  text-align: right;
  padding: 0;
}
.price-placeholder {
  color: var(--app-color-text-muted);
  font-size: 12px;
  font-weight: 400;
}
.error-banner {
  padding: 8px 12px;
  border-radius: 10px;
  background: rgba(217, 101, 93, 0.1);
  border: 1px solid rgba(217, 101, 93, 0.24);
}
.error-text {
  color: var(--app-color-danger, #d9655d);
  font-size: 12px;
  line-height: 1.5;
}
.actions {
  display: flex;
  gap: 10px;
  margin-top: 2px;
}
.actions button {
  flex: 1;
  height: 42px;
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  line-height: 42px;
  border-radius: 12px;
}
.actions button::after {
  border: none;
}
.cancel {
  color: var(--app-color-text-primary);
  background: var(--app-color-surface-muted);
}
.save {
  background: var(--app-color-primary-strong);
  color: var(--app-color-surface);
}
@media (max-width: 360px) {
  .input-shell {
    width: 128px;
    padding: 0 8px;
  }
}
</style>
