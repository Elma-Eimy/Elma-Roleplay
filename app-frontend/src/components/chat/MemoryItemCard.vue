<template>
  <view
    class="memory-card"
    :class="[
      `tone-${typeMeta.tone}`,
      { 'is-inherited': !item.is_local, 'is-superseded': item.is_superseded },
    ]"
  >
    <view v-if="isEditing" class="edit-mode-container">
      <textarea
        v-model="draftContent"
        class="card-textarea"
        :maxlength="-1"
        :show-confirm-bar="false"
      />
      <view class="edit-actions">
        <view class="edit-btn cancel" @tap="emit('cancel-edit')">取消</view>
        <view class="edit-btn save" @tap="emit('save-edit', item.id)">保存</view>
      </view>
    </view>

    <template v-else>
      <view class="card-top-meta">
        <view class="tag-row">
          <text class="memory-type-badge">{{ typeMeta.label }}</text>
          <text v-if="!item.is_local" class="origin-badge">
            {{ groupMode ? "入群继承" : "前传继承" }}
          </text>
          <text v-if="item.is_superseded" class="superseded-badge">历史原卡</text>
          <text v-else-if="item.consolidation_id" class="origin-badge">整理</text>
          <text v-if="item.indexed === false" class="pending-index-dot">待索引</text>
        </view>
        <view class="top-right-tools">
          <view class="importance-dots" :aria-label="`重要度 ${importanceDots} / 5`">
            <view
              v-for="idx in 5"
              :key="idx"
              class="imp-dot"
              :class="{ 'is-filled': idx <= importanceDots }"
            ></view>
          </view>
          <view
            v-if="hasExtraDetails"
            class="more-trigger"
            role="button"
            aria-label="展开操作与来源"
            @tap.stop="detailsExpanded = !detailsExpanded"
          >
            <text class="more-dots">···</text>
          </view>
        </view>
      </view>

      <view class="card-body" @tap="hasExtraDetails && (detailsExpanded = !detailsExpanded)">
        <text class="content-text">{{ item.content }}</text>
      </view>

      <view v-if="!groupMode" class="detail-link" role="button" @tap.stop="emit('open-detail', item.id)">
        <text>{{ recordDate(item.created_at) }}</text>
        <text class="detail-action">详情与溯源 ›</text>
      </view>

      <view v-if="detailsExpanded && hasExtraDetails" class="card-footer">
        <view class="footer-meta">
          <text v-if="item.source_start_message_id || item.source_message_id" class="source-text">
            {{ formatMemorySource(item) }}
          </text>
          <text v-if="item.indexed !== undefined" class="source-text">
            {{ item.indexed ? "已建索引" : "索引待同步" }}
          </text>
          <text class="source-text">权重 {{ (item.importance_score ?? 0.5).toFixed(1) }}</text>
        </view>
        <view v-if="editable" class="card-actions">
          <view class="action-icon-btn" @tap.stop="emit('start-edit', item)">
            <image class="action-svg-icon" src="/static/icons/char_pencil.svg" mode="aspectFit" />
            <text class="action-icon-text">编辑</text>
          </view>
          <view class="action-icon-btn danger" @tap.stop="emit('delete', item.id)">
            <image class="action-svg-icon" src="/static/icons/drawer_trash.svg" mode="aspectFit" />
            <text class="action-icon-text">删除</text>
          </view>
        </view>
      </view>
    </template>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import type { MemoryChunk } from "@/types/memories";
import { computeImportanceDots, getMemoryTypeMeta, recordDate } from "@/utils/memoryGraphView";

const props = withDefaults(
  defineProps<{
    item: MemoryChunk;
    isEditing: boolean;
    editingContent: string;
    editable: boolean;
    localLabel?: string;
    groupMode?: boolean;
  }>(),
  {
    localLabel: "",
    groupMode: false,
  }
);

const emit = defineEmits<{
  (e: "open-detail", id: number): void;
  (e: "start-edit", item: MemoryChunk): void;
  (e: "update:editing-content", value: string): void;
  (e: "cancel-edit"): void;
  (e: "save-edit", id: number): void;
  (e: "delete", id: number): void;
}>();

const detailsExpanded = ref(false);

const draftContent = computed({
  get: () => props.editingContent,
  set: (value: string) => emit("update:editing-content", value),
});

const memoryTypeLabels: Record<string, string> = {
  fact: "事实",
  event: "经历",
  emotion: "情绪",
  relationship: "关系",
  preference: "偏好",
  personality: "性格",
  summary: "摘要",
};

const getMemoryTypeLabel = (type: string) =>
  memoryTypeLabels[type.trim().toLowerCase()] || "其他";

const formatMemorySource = (item: MemoryChunk) => {
  const startId = item.source_start_message_id || item.source_message_id;
  const endId = item.source_message_id;
  if (startId && endId && startId !== endId) {
    return `消息 #${startId}–#${endId}`;
  }
  return `消息 #${startId}`;
};

const typeMeta = computed(() => getMemoryTypeMeta(props.item.memory_type));
const importanceDots = computed(() => computeImportanceDots(props.item.importance_score));
const hasExtraDetails = computed(
  () =>
    props.editable
    || !!(props.item.source_start_message_id || props.item.source_message_id)
    || props.item.indexed !== undefined
);

defineExpose({ getMemoryTypeLabel, formatMemorySource, draftContent });
</script>

<style scoped>
.detail-link {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10rpx 0;
  color: var(--app-color-text-muted, #68766f);
  font-size: 22rpx;
}
.detail-action { font-size: 24rpx; color: var(--app-color-primary-strong, #427a6a); font-weight: 600; }
.memory-card {
  --seal-color: #3f7e6d;
  --seal-soft: rgba(112, 174, 155, 0.14);
  background-color: var(--app-color-surface, #ffffff);
  border-radius: 20rpx;
  padding: 20rpx 22rpx 20rpx 24rpx;
  margin-bottom: 16rpx;
  box-shadow: var(--app-shadow-soft, 0 6rpx 18rpx rgba(45, 72, 62, 0.05));
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  border-left: 5rpx solid var(--seal-color);
  transition: transform 0.16s ease, border-color 0.16s ease;
}

.tone-pine { --seal-color: var(--app-tone-pine, #3f7e6d); --seal-soft: var(--app-tone-pine-soft, rgba(112, 174, 155, 0.14)); }
.tone-plum { --seal-color: var(--app-tone-plum, #9c5b6d); --seal-soft: var(--app-tone-plum-soft, rgba(156, 91, 109, 0.13)); }
.tone-amber { --seal-color: var(--app-tone-amber, #a16f37); --seal-soft: var(--app-tone-amber-soft, rgba(186, 134, 78, 0.14)); }
.tone-mist { --seal-color: var(--app-tone-mist, #4a6f9c); --seal-soft: var(--app-tone-mist-soft, rgba(104, 148, 200, 0.14)); }
.tone-slate { --seal-color: var(--app-tone-slate, #64716b); --seal-soft: var(--app-tone-slate-soft, rgba(100, 113, 107, 0.12)); }

.memory-card.is-inherited {
  border-left-style: dashed;
}

.memory-card.is-superseded {
  opacity: 0.62;
  box-shadow: none;
}

.card-top-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
  margin-bottom: 10rpx;
}

.tag-row {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 8rpx;
  flex-wrap: wrap;
  min-width: 0;
}

.memory-type-badge {
  font-size: 19rpx;
  font-weight: 650;
  color: var(--seal-color);
  background-color: var(--seal-soft);
  padding: 3rpx 12rpx;
  border-radius: 8rpx;
  line-height: 1.4;
}

.origin-badge {
  font-size: 18rpx;
  font-weight: 560;
  color: var(--app-color-text-secondary, #64716b);
  background-color: var(--app-color-surface-muted, #f1f5f3);
  padding: 3rpx 10rpx;
  border-radius: 999rpx;
  line-height: 1.4;
}

.superseded-badge {
  font-size: 18rpx;
  font-weight: 600;
  color: var(--app-color-warning, #c08532);
  background-color: rgba(214, 156, 74, 0.14);
  padding: 3rpx 10rpx;
  border-radius: 999rpx;
  line-height: 1.4;
}

.pending-index-dot {
  font-size: 18rpx;
  font-weight: 550;
  color: var(--app-color-warning, #c08532);
}

.top-right-tools {
  display: flex;
  align-items: center;
  gap: 10rpx;
  flex-shrink: 0;
}

.importance-dots {
  display: inline-flex;
  align-items: center;
  gap: 5rpx;
}

.imp-dot {
  width: 7rpx;
  height: 7rpx;
  border-radius: 50%;
  background-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
}

.imp-dot.is-filled {
  background-color: var(--seal-color);
}

.more-trigger {
  min-width: 44rpx;
  height: 36rpx;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999rpx;
  background-color: transparent;
}

.more-trigger:active {
  background-color: var(--app-color-surface-muted, #f1f5f3);
}

.more-dots {
  font-size: 24rpx;
  font-weight: 700;
  color: var(--app-color-text-muted, #68766f);
  line-height: 1;
}

.card-body {
  padding: 0;
}

.content-text {
  font-size: 27rpx;
  color: var(--app-color-text-primary, #26332e);
  line-height: 1.66;
  word-break: break-word;
}

.card-footer {
  display: flex;
  flex-direction: column;
  gap: 10rpx;
  margin-top: 14rpx;
  padding-top: 12rpx;
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.footer-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12rpx;
}

.source-text {
  font-size: 20rpx;
  color: var(--app-color-text-muted, #68766f);
}

.card-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8rpx;
}

.action-icon-btn {
  display: inline-flex;
  align-items: center;
  gap: 6rpx;
  padding: 8rpx 16rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  transition: background-color 0.16s ease;
}

.action-icon-btn:active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.action-svg-icon {
  width: 24rpx;
  height: 24rpx;
  flex-shrink: 0;
  opacity: 0.72;
  filter: var(--app-icon-filter, none);
}

.action-icon-text {
  font-size: 22rpx;
  color: var(--app-color-text-secondary, #64716b);
  font-weight: 560;
}

.action-icon-btn.danger {
  background-color: rgba(217, 101, 93, 0.09);
}

.action-icon-btn.danger .action-icon-text {
  color: var(--app-color-danger, #d9655d);
}

/* Editing mode */
.edit-mode-container {
  display: flex;
  flex-direction: column;
  gap: 14rpx;
}

.card-textarea {
  width: 100%;
  min-height: 128rpx;
  background-color: var(--app-color-background, #f7f9f7);
  border: 1px solid var(--app-color-primary, #70ae9b);
  border-radius: 14rpx;
  padding: 16rpx 18rpx;
  font-size: 27rpx;
  color: var(--app-color-text-primary, #26332e);
  line-height: 1.58;
  box-sizing: border-box;
}

.edit-actions {
  display: flex;
  justify-content: flex-end;
  gap: 12rpx;
}

.edit-btn {
  padding: 10rpx 26rpx;
  border-radius: 999rpx;
  font-size: 23rpx;
  font-weight: 600;
}

.edit-btn.cancel {
  background-color: var(--app-color-surface-muted, #f1f5f3);
  color: var(--app-color-text-secondary, #64716b);
}

.edit-btn.save {
  background-color: var(--app-color-primary-strong, #427a6a);
  color: #ffffff;
}
</style>
