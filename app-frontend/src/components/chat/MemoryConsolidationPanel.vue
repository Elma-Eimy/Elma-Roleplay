<template>
  <scroll-view scroll-y :scroll-into-view="scrollTarget" class="consolidation-panel">
    <view class="intro-card">
      <view class="row">
        <text class="heading">让记忆更精炼，保留故事细节</text>
        <view class="rule-toggle" @tap="showRules = !showRules">
          <text class="rule-toggle-text">{{ showRules ? "收起说明" : "规则说明" }} ▾</text>
        </view>
      </view>
      <view v-if="scanStatus" class="scan-stats-row">
        <view class="scan-stat">
          <text class="scan-stat-num">{{ scanStatus.eligible_count }}</text>
          <text class="scan-stat-label">有效原卡</text>
        </view>
        <view class="scan-stat">
          <text class="scan-stat-num">{{ scanStatus.checked_count }}</text>
          <text class="scan-stat-label">已检查</text>
        </view>
        <view class="scan-stat is-accent">
          <text class="scan-stat-num">{{ scanStatus.pending_count }}</text>
          <text class="scan-stat-label">待检变更</text>
        </view>
      </view>
      <view v-if="showRules" class="rules-box">
        <text class="hint">每批检查当前故事最多 100 张有效原卡，寻找重复内容和同一次经历的碎片。先查看建议再选择应用；原卡保留，可随时撤销。继承记忆暂不参与整理。</text>
        <text class="hint">增量检查仅比较本批新增或变更的卡片，不会关联已检查的旧卡。重新检查全部也会分批进行。</text>
      </view>
      <view class="intro-actions">
        <button class="btn-primary" :disabled="busy" @tap="preview(0, 'incremental')">{{ busy ? "正在处理…" : "检查新增与变更" }}</button>
        <button class="btn-secondary" :disabled="busy" @tap="preview(0, 'full')">重检全部</button>
      </view>
      <text v-if="busy" class="hint">模型整理可能需要一些时间，关闭后可重新进入查看已保存的记录。</text>
    </view>

    <view v-if="error" class="error-box">
      <text>{{ error }}</text>
      <button class="btn-secondary is-small" :disabled="busy" @tap="load">刷新整理记录</button>
    </view>

    <view v-if="current" id="memory-consolidation-current" class="batch">
      <view class="row">
        <text class="heading">{{ statusLabel(current.status) }}</text>
        <text class="hint">检查 {{ current.scanned_count }} / {{ current.remaining_count }} 张待检原卡</text>
      </view>
      <text class="hint">范围：{{ current.scan_mode === "incremental" ? "新增与变更" : "全部原卡（分批）" }}</text>
      <text v-if="current.model_checked === false && current.scanned_count === 1" class="description">本批只有 1 张待检卡，未调用模型，也未记录为已检查；新增其他卡后可再次检查。</text>
      <text v-else-if="!current.scanned_count" class="description">{{ current.scan_mode === "incremental" ? "没有新增或变更的待检记忆。" : "当前范围没有可检查的原卡。" }}</text>
      <text v-if="current.model_checked && current.recorded_count !== undefined && current.recorded_count < current.scanned_count" class="hint">部分原卡在检查期间发生变化，仍需重新检查。</text>
      <text v-if="current.status === 'applied'" class="description">所选原卡已收起到历史原卡，聊天优先检索整理结果。来源和正文仍保留在下方。</text>
      <text v-if="current.status === 'undone'" class="description">当前故事已恢复原卡。此前分叉的故事继续保留各自的整理状态。</text>
      <text v-if="!current.groups.length && current.scanned_count >= 2" class="description">这批没有发现可以稳妥合并的记忆，原卡保持原样；已检查记录会保留。</text>

      <view v-for="group in current.groups" :key="group.id" class="group">
        <view class="row" @tap="toggle(group.id)">
          <text class="group-title">{{ group.kind === "duplicate" ? "重复内容" : "同一次经历" }} · {{ group.source_ids.length }} 张原卡</text>
          <view
            v-if="current.status === 'preview'"
            class="selection-pill"
            :class="{ 'is-checked': selected.includes(group.id), 'is-muted': group.conflict || group.ignored }"
          >
            <text class="selection-text">
              {{ group.conflict ? "存在冲突" : group.ignored ? "已忽略" : selected.includes(group.id) ? "✓ 已选" : "选择" }}
            </text>
          </view>
          <text v-else class="hint">{{ current.selected_group_ids.includes(group.id) ? "已选建议" : "未应用" }}</text>
        </view>
        <text class="reason">{{ group.reason }}</text>
        <text v-if="group.conflict" class="conflict">{{ group.conflict }}</text>
        <text v-if="group.ignored" class="hint">已忽略此组{{ group.ignore_reason ? "：" + group.ignore_reason : "" }}（仅本次预览）</text>
        <text v-else-if="group.ignore_reason" class="hint">审阅备注：{{ group.ignore_reason }}</text>

        <view class="merged-card">
          <text class="label is-accent">合并后</text>
          <text class="result">{{ group.content }}</text>
        </view>
        <view v-if="group.original_content && group.original_content !== group.content" class="source">
          <text class="label">模型原稿</text>
          <text class="source-content">{{ group.original_content }}</text>
        </view>
        <view v-if="current.status === 'preview'" class="review-actions">
          <button v-if="editingId !== group.id" class="btn-secondary is-small" :disabled="busy" @tap="editGroup(group.id)">编辑 / 忽略此组</button>
          <view v-else class="editor">
            <text class="hint">核对原卡后修改正文，保留时间、人物、条件和承诺。保存不会改变原卡。</text>
            <textarea v-model="draftContent" :disabled="busy || !!group.conflict" :maxlength="500" auto-height class="review-input" />
            <text class="hint">{{ draftContent.length }} / 500 字符</text>
            <view class="row">
              <text class="label">忽略此组（可恢复）</text>
              <switch :checked="draftIgnored" :disabled="busy" @change="changeIgnored" />
            </view>
            <textarea v-model="draftReason" :disabled="busy" :maxlength="160" auto-height placeholder="忽略原因或审阅备注（选填）" class="review-input" />
            <view class="row">
              <button class="btn-primary is-small" :disabled="busy" @tap="saveReview">保存审阅</button>
              <button class="btn-secondary is-small" :disabled="busy" @tap="editingId = null">取消</button>
            </view>
          </view>
        </view>
        <view class="sources-block">
          <text class="label">原卡来源</text>
          <view v-for="source in groupSources(group.source_ids)" :key="source.id" class="source">
            <text class="source-content">{{ source.content }}</text>
            <text class="hint">原卡 #{{ source.id }} · {{ sourceLabel(source) }}</text>
          </view>
        </view>
      </view>

      <button v-if="current.status === 'preview' && current.groups.length" class="btn-primary" :disabled="busy || !selected.length || editingId !== null" @tap="apply">应用所选 {{ selected.length }} 组建议</button>
      <button v-if="current.status === 'applied'" class="btn-secondary" :disabled="busy" @tap="undo(current)">撤销本次整理</button>
      <button v-if="current.has_more" class="btn-secondary" :disabled="busy" @tap="continueScan">继续检查此范围的记忆</button>
      <text v-if="current.has_more" class="hint">本批建议已保存，可从下方记录重新打开。</text>
    </view>

    <view v-if="batches.length" class="history">
      <text class="heading">整理记录</text>
      <view v-for="batch in batches" :key="batch.id" class="history-item" @tap="review(batch)">
        <text class="history-title">#{{ batch.id }} · {{ statusLabel(batch.status) }} · {{ batch.groups.length }} 组建议</text>
        <text class="hint">{{ formatDate(batch.created_at) }}</text>
      </view>
      <button v-if="historyHasMore" class="btn-secondary" :disabled="busy" @tap="loadMoreHistory">查看更早的整理记录</button>
    </view>
  </scroll-view>
</template>

<script setup lang="ts">
import { ref, nextTick } from "vue";
import { useMemoryConsolidation } from "@/composables/useMemoryConsolidation";
import type { ConsolidationSource, MemoryConsolidation } from "@/types/memories";

const props = defineProps<{ sessionId: number }>();
const emit = defineEmits<{ (event: "changed"): void }>();
const {
  batches, current, selected, busy, error, historyHasMore, scanStatus,
  choose, toggle, load, loadMoreHistory, preview, continueScan, apply, undo,
  editingId, draftContent, draftReason, draftIgnored, editGroup, saveReview,
} = useMemoryConsolidation(() => props.sessionId, () => emit("changed"));

const scrollTarget = ref("");
const showRules = ref(false);
const changeIgnored = (event: Event) => {
  draftIgnored.value = (event as unknown as { detail: { value: boolean } }).detail.value;
};
const review = async (batch: MemoryConsolidation) => {
  if (busy.value) return;
  if (!choose(batch)) return;
  scrollTarget.value = "";
  await nextTick();
  scrollTarget.value = "memory-consolidation-current";
};
const statusLabel = (status: MemoryConsolidation["status"]) =>
  ({ preview: "待审阅", applied: "已应用", undone: "已撤销" }[status]);
const groupSources = (ids: number[]) =>
  current.value?.sources.filter(source => ids.includes(source.id)) || [];
const sourceLabel = (source: ConsolidationSource) => {
  if (!source.source_message_id) return "手动记录或来源未标注";
  const start = source.source_start_message_id || source.source_message_id;
  return start === source.source_message_id ? `消息 #${start}` : `消息 #${start}–#${source.source_message_id}`;
};
const formatDate = (value: string | null) => value ? value.replace("T", " ").slice(0, 16) : "";
</script>

<style scoped>
.consolidation-panel {
  flex: 1;
  min-height: 0;
  height: 0;
  background: var(--app-color-background, #f7f9f7);
}
.intro-card {
  margin: 14rpx 28rpx 8rpx;
  padding: 22rpx 24rpx;
  border-radius: 24rpx;
  background: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  box-shadow: var(--app-shadow-soft, 0 6rpx 18rpx rgba(45, 72, 62, 0.05));
  display: flex;
  flex-direction: column;
  gap: 16rpx;
}
.batch, .history {
  padding: 18rpx 28rpx;
  display: flex;
  flex-direction: column;
  gap: 16rpx;
}
.heading {
  font-size: 27rpx;
  font-weight: 680;
  color: var(--app-color-text-primary, #26332e);
}
.rule-toggle {
  padding: 4rpx 12rpx;
  border-radius: 999rpx;
  background: var(--app-color-surface-muted, #f1f5f3);
}
.rule-toggle-text {
  font-size: 21rpx;
  color: var(--app-color-text-secondary, #64716b);
}
.scan-stats-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10rpx;
}
.scan-stat {
  padding: 12rpx 10rpx;
  border-radius: 14rpx;
  background: var(--app-color-background, #f7f9f7);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2rpx;
}
.scan-stat.is-accent {
  background: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}
.scan-stat-num {
  font-size: 30rpx;
  font-weight: 700;
  color: var(--app-color-text-primary, #26332e);
}
.scan-stat.is-accent .scan-stat-num {
  color: var(--app-color-primary-strong, #427a6a);
}
.scan-stat-label {
  font-size: 20rpx;
  color: var(--app-color-text-secondary, #64716b);
}
.rules-box {
  padding: 14rpx 16rpx;
  border-radius: 14rpx;
  background: var(--app-color-background, #f7f9f7);
  display: flex;
  flex-direction: column;
  gap: 8rpx;
}
.intro-actions {
  display: grid;
  grid-template-columns: 1.5fr 1fr;
  gap: 12rpx;
}
.description, .source-content, .result {
  font-size: 25rpx;
  line-height: 1.66;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  color: var(--app-color-text-primary, #26332e);
}
.hint, .reason {
  font-size: 22rpx;
  line-height: 1.5;
  color: var(--app-color-text-secondary, #64716b);
}
.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}
.group {
  display: flex;
  flex-direction: column;
  gap: 14rpx;
  padding: 22rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  border-radius: 22rpx;
  background: var(--app-color-surface, #ffffff);
  box-shadow: var(--app-shadow-soft, 0 6rpx 18rpx rgba(45, 72, 62, 0.04));
}
.group-title {
  font-size: 25rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #26332e);
}
.selection-pill {
  padding: 6rpx 18rpx;
  border-radius: 999rpx;
  background: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.1));
}
.selection-pill.is-checked {
  background: var(--app-color-primary-soft, rgba(112, 174, 155, 0.18));
  border-color: var(--app-color-primary, #70ae9b);
}
.selection-pill.is-muted {
  opacity: 0.65;
}
.selection-text {
  font-size: 22rpx;
  font-weight: 600;
  color: var(--app-color-text-secondary, #64716b);
}
.selection-pill.is-checked .selection-text {
  color: var(--app-color-primary-strong, #427a6a);
}
.label {
  font-size: 20rpx;
  font-weight: 600;
  color: var(--app-color-text-muted, #68766f);
}
.label.is-accent {
  color: var(--app-color-primary-strong, #427a6a);
}
.merged-card {
  padding: 16rpx 18rpx;
  border-radius: 16rpx;
  background: var(--app-color-primary-soft, rgba(112, 174, 155, 0.1));
  border-left: 4rpx solid var(--app-color-primary, #70ae9b);
  display: flex;
  flex-direction: column;
  gap: 8rpx;
}
.sources-block {
  display: flex;
  flex-direction: column;
  gap: 10rpx;
  padding-top: 8rpx;
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}
.source {
  display: flex;
  flex-direction: column;
  gap: 4rpx;
  padding: 12rpx 14rpx;
  border-radius: 12rpx;
  background: var(--app-color-background, #f7f9f7);
}
.editor { display: flex; flex-direction: column; gap: 14rpx; }
.review-input {
  box-sizing: border-box;
  width: 100%;
  min-height: 90rpx;
  padding: 16rpx;
  font-size: 25rpx;
  line-height: 1.65;
  color: var(--app-color-text-primary, #26332e);
  background: var(--app-color-background, #f7f9f7);
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  border-radius: 14rpx;
}
.conflict {
  font-size: 23rpx;
  line-height: 1.55;
  color: var(--app-color-danger, #d9655d);
}
button {
  margin: 0;
  font-size: 24rpx;
  font-weight: 600;
  border-radius: 999rpx;
  height: 68rpx;
  line-height: 68rpx;
  padding: 0 24rpx;
}
button::after {
  border: 0;
  display: none;
}
.btn-primary {
  background: var(--app-color-primary-strong, #427a6a);
  color: #ffffff;
}
.btn-secondary {
  background: var(--app-color-surface-muted, #f1f5f3);
  color: var(--app-color-text-secondary, #64716b);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}
button.is-small {
  height: 54rpx;
  line-height: 54rpx;
  font-size: 22rpx;
  padding: 0 20rpx;
}
button[disabled] {
  opacity: 0.45;
}
.error-box {
  margin: 12rpx 28rpx;
  padding: 18rpx 20rpx;
  background: rgba(217, 101, 93, 0.08);
  border: 1px solid rgba(217, 101, 93, 0.2);
  color: var(--app-color-danger, #d9655d);
  font-size: 23rpx;
  line-height: 1.55;
  border-radius: 16rpx;
  display: flex;
  flex-direction: column;
  gap: 12rpx;
}
.history {
  padding-bottom: calc(36rpx + env(safe-area-inset-bottom));
}
.history-item {
  display: flex;
  flex-direction: column;
  gap: 6rpx;
  padding: 16rpx 18rpx;
  border-radius: 16rpx;
  background: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}
.history-title {
  font-size: 24rpx;
  font-weight: 600;
  color: var(--app-color-text-primary, #26332e);
}
</style>
