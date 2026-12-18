<template>
  <view class="editor app-card">
    <text class="title">模型单价</text>
    <text class="hint">人民币 / 百万 Token · 仅保存在本机，按当前单价估算历史用量。整行留空可移除单价。</text>
    <view v-for="row in drafts" :key="row.model" class="model">
      <text class="name">{{ row.model }}</text>
      <view class="fields">
        <view v-for="(label, i) in labels" :key="label" class="field">
          <text>{{ label }}</text>
          <input v-model="row.fields[i]" type="digit" :aria-label="label" placeholder="未设置" />
        </view>
      </view>
    </view>
    <text class="hint">缓存写入按普通输入计价，推理已包含在输出中。未填单价的模型不计入估算。</text>
    <text v-if="error" class="error">{{ error }}</text>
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
const labels = ["普通输入", "缓存读取", "回复输出"];
const error = ref("");
const drafts = ref(props.models.map((model) => {
  const price = props.prices.find((p) => p.model === model);
  return { model, fields: price ? [price.input, price.cached, price.output].map(String) : ["", "", ""] };
}));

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
.editor, .model, .field { display: flex; flex-direction: column; gap: 8px; }
.editor { padding: 18px; color: var(--app-color-text-primary); }
.title { font: 700 18px var(--app-font-serif, serif); }
.hint, .field { color: var(--app-color-text-secondary); font-size: 13px; line-height: 1.6; }
.model { padding: 12px 0; border-top: 1px solid var(--app-color-border); }
.name { font-size: 14px; font-weight: 600; overflow-wrap: anywhere; }
.fields, .actions { display: flex; gap: 10px; }
.field { flex: 1; min-width: 0; }
.field input { padding: 8px; font-size: 15px; border: 1px solid var(--app-color-border); border-radius: 9px; background: var(--app-color-surface-muted); color: var(--app-color-text-primary); }
.error { color: var(--app-color-danger); font-size: 14px; }
.actions button { flex: 1; font-size: 15px; line-height: 42px; border-radius: 12px; }
.actions button::after { border: none; }
.cancel { color: var(--app-color-text-primary); background: var(--app-color-surface-muted); }
.save { background: var(--app-color-primary-strong); color: var(--app-color-surface); }
</style>
