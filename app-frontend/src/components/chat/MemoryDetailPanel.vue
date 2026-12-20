<template>
  <view class="reader">
    <view class="reader-bar">
      <text class="link" role="button" @tap="back">‹ {{ stack.length > 1 ? "返回上一张" : backLabel }}</text>
      <text class="muted">记忆 #{{ currentId }}</text>
    </view>
    <scroll-view :key="currentId" scroll-y class="reader-scroll">
      <view v-if="failed" class="block">
        <text>这条记忆可能已移除，或暂时无法读取。</text>
        <text class="link" role="button" @tap="load">重新加载</text>
      </view>
      <view v-else-if="!detail" class="block muted">正在翻阅手记…</view>
      <view v-else class="reader-body">
        <view class="block entry">
          <view class="row">
            <text class="type">{{ getMemoryTypeMeta(detail.memory.memory_type).label }}</text>
            <text v-if="!detail.memory.is_local" class="muted">继承</text>
            <text v-if="detail.memory.is_superseded" class="muted">历史原卡</text>
            <text v-if="detail.memory.consolidation_id" class="muted">整理</text>
            <text class="muted">{{ recordDate(detail.memory.created_at) }}</text>
          </view>
          <text class="body" selectable>{{ detail.memory.content }}</text>
          <view v-if="entities.length" class="row">
            <text v-for="entity in entities" :key="entity.key" class="chip" role="button"
              :aria-label="'查看图谱中的' + entity.name" @tap="emit('focus', entity.key)">
              {{ entity.name }} ›
            </text>
          </view>
          <text v-else-if="graphError" class="muted">图谱未能加载，可在关系图谱中重试。</text>
          <text v-else-if="!graph" class="muted">正在查找关联词条…</text>
          <text v-else class="muted">这张卡暂未关联图谱词条。</text>
        </view>
        <view v-if="detail.origins.length" class="block">
          <text class="heading">{{ detail.memory.consolidation_id ? "整理前的记忆" : "上一版记忆" }}</text>
          <view v-for="origin in detail.origins" :key="origin.id" class="origin" role="button"
            @tap="openOrigin(origin.id)">
            <text class="link">#{{ origin.id }} · {{ getMemoryTypeMeta(origin.memory_type).label }} ›</text>
            <text>{{ origin.content }}</text>
          </view>
        </view>
        <view class="block">
          <text class="heading">来源对话{{ detail.messages.length ? ' · ' + detail.messages.length : '' }}</text>
          <text v-if="detail.source_status === 'invalid'" class="muted">消息已变化或不再有效，无法核验原文。</text>
          <text v-else-if="detail.source_status !== 'verified'" class="muted">{{ detail.origins.length ? "可打开上方原卡查看来源。" : "这条记忆没有可核验的消息记录。" }}</text>
          <template v-else>
            <view v-for="msg in detail.messages" :key="msg.id" class="message" :class="{ mine: msg.role === 'user' }">
              <text class="byline">{{ msg.role === "user" ? "我" : "角色" }} · #{{ msg.id }}</text>
              <text class="body" selectable>{{ msg.content }}</text>
            </view>
          </template>
        </view>
      </view>
    </scroll-view>
  </view>
</template>

<script setup lang="ts">
import { computed, onScopeDispose, ref, watch } from "vue";
import { getMemoryDetail } from "@/api/memories";
import type { MemoryDetail, SessionKnowledgeGraphResponse } from "@/types/memories";
import { getMemoryTypeMeta, memoryEntities, recordDate } from "@/utils/memoryGraphView";

const props = defineProps<{
  sessionId: number;
  memoryId: number;
  graph: SessionKnowledgeGraphResponse | null;
  graphError: boolean;
  backLabel: string;
}>();
const emit = defineEmits<{ (e: "close"): void; (e: "focus", key: string): void }>();
const stack = ref<number[]>([]);
const currentId = computed(() => stack.value[stack.value.length - 1] ?? props.memoryId);
const entities = computed(() => memoryEntities(props.graph, currentId.value));
const detail = ref<MemoryDetail | null>(null);
const failed = ref(false);
let version = 0;

async function load() {
  const request = ++version;
  const session = props.sessionId;
  const id = currentId.value;
  detail.value = null;
  failed.value = false;
  try {
    const result = await getMemoryDetail(session, id);
    if (request !== version) return;
    if (result.session_id !== session || result.memory.id !== id) {
      failed.value = true;
      return;
    }
    detail.value = result;
  } catch {
    if (request === version) failed.value = true;
  }
}
function openOrigin(id: number) {
  if (stack.value.includes(id)) return;
  stack.value.push(id);
  void load();
}
function back() {
  if (stack.value.length === 1) return emit("close");
  stack.value.pop();
  void load();
}
watch(() => [props.sessionId, props.memoryId], () => {
  stack.value = [props.memoryId];
  void load();
}, { immediate: true });
onScopeDispose(() => { version++; });
</script>

<style scoped>
.reader, .block, .reader-body, .origin, .message { display: flex; flex-direction: column; }
.reader { flex: 1; min-height: 0; color: var(--app-color-text-primary, #26332e); }
.reader-bar, .row { display: flex; align-items: center; gap: 14rpx; flex-wrap: wrap; }
.reader-bar { justify-content: space-between; padding: 0 30rpx; }
.reader-scroll { flex: 1; height: 0; min-height: 0; }
.reader-body { gap: 20rpx; padding: 12rpx 26rpx calc(38rpx + env(safe-area-inset-bottom)); }
.block { padding: 26rpx; border-radius: 26rpx; background: var(--app-color-surface, #fff); border: 1px solid var(--app-color-border, #dde7e2); gap: 20rpx; font-size: 26rpx; line-height: 1.7; overflow-wrap: anywhere; }
.entry { border-left: 6rpx solid var(--app-color-primary, #609480); }
.heading, .type { font-weight: 650; font-size: 27rpx; }
.muted, .byline { font-size: 22rpx; color: var(--app-color-text-muted, #68766f); }
.link, .chip, .type, .mine .byline { color: var(--app-color-primary-strong, #427a6a); }
.link { padding: 16rpx 0; font-size: 25rpx; font-weight: 600; }
.chip { padding: 9rpx 20rpx; border-radius: 32rpx; background: var(--app-color-primary-soft, #e7f3ed); font-size: 24rpx; }
.body { white-space: pre-wrap; word-break: break-word; }
.entry .body { font-size: 30rpx; line-height: 1.8; }
.origin, .message { border-top: 1px solid var(--app-color-border, #dde7e2); }
.message { padding-top: 16rpx; gap: 8rpx; }
.byline { font-weight: 600; }
</style>
