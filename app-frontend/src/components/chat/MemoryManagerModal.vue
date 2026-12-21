<template>
  <view v-if="isOpen" class="modal-backdrop" @tap="emit('close')">
    <view class="memory-modal" @tap.stop>
      <view class="sheet-grabber-row" aria-hidden="true">
        <view class="sheet-grabber"></view>
      </view>
      <view class="modal-header">
        <view class="header-title-row">
          <view class="header-copy">
            <text class="modal-title">{{ groupPersonaId ? "记忆手记" : "记忆与图谱" }}</text>
            <text class="modal-subtitle">
              {{ contextTitle ? contextTitle : (groupPersonaId ? "查看成员在本群与继承的回忆" : "故事中记住的细节与关系脉络") }}
            </text>
          </view>
        </view>
        <view class="close-btn" role="button" aria-label="关闭" @tap="emit('close')">
          <image class="close-icon" src="/static/icons/drawer_close.svg" mode="aspectFit" />
        </view>
      </view>

      <view v-if="!groupPersonaId" class="mode-segmented-wrap">
        <view class="mode-segmented" role="tablist" aria-label="记忆与图谱视图">
          <view
            class="mode-seg-item"
            :class="{ 'is-active': activeTab === 'memories' }"
            role="tab"
            :aria-selected="activeTab === 'memories'"
            @tap="setActiveTab('memories')"
          >
            <text class="mode-seg-text">记忆手记</text>
          </view>
          <view
            class="mode-seg-item"
            :class="{ 'is-active': activeTab === 'graph' }"
            role="tab"
            :aria-selected="activeTab === 'graph'"
            @tap="setActiveTab('graph')"
          >
            <text class="mode-seg-text">关系图谱</text>
          </view>
          <view
            class="mode-seg-item"
            :class="{ 'is-active': activeTab === 'consolidation' }"
            role="tab"
            :aria-selected="activeTab === 'consolidation'"
            @tap="setActiveTab('consolidation')"
          >
            <text class="mode-seg-text">整理</text>
          </view>
        </view>
      </view>

      <MemoryDetailPanel
        class="tab-content"
        v-if="!groupPersonaId && detailId !== null && sessionId !== null"
        :session-id="sessionId"
        :memory-id="detailId"
        :graph="graphData"
        :graph-error="graphError"
        :back-label="activeTab === 'graph' ? '返回图谱' : '返回手记'"
        @close="detailId = null"
        @focus="jumpToEntity"
      />
      <view v-if="!groupPersonaId && graphMounted" v-show="activeTab === 'graph' && detailId === null" class="tab-content">
        <MemoryGraphPanel
          class="tab-content"
          :key="sessionId ?? 0"
          :session-id="sessionId"
          :refresh-token="graphRefreshToken"
          :jump="graphJump"
          @loaded="acceptGraph"
          @failed="onGraphFailed"
          @open-memory="openDetail"
        />
      </view>
      <MemoryConsolidationPanel
        v-if="!groupPersonaId && activeTab === 'consolidation' && sessionId !== null"
        :key="sessionId"
        :session-id="sessionId"
        @changed="onMemoryChanged"
      />
      <view v-show="activeTab === 'memories' && detailId === null" class="tab-content">
        <view v-if="!groupPersonaId" class="processing-container">
          <MemoryProcessingPanel :session-id="sessionId" @completed="onMemoryChanged" />
        </view>

        <view class="search-container">
          <view class="search-box">
            <input
              v-model="searchQuery"
              class="search-input"
              placeholder="搜索记忆内容…"
              confirm-type="search"
            />
            <view
              v-if="searchQuery"
              class="search-clear-btn"
              role="button"
              aria-label="清空搜索"
              @tap="searchQuery = ''"
            >
              <text class="search-clear-text">×</text>
            </view>
          </view>
        </view>

        <scroll-view scroll-x class="filter-scroll" :show-scrollbar="false">
          <view class="filter-tabs">
            <view
              v-for="option in filterOptions"
              :key="option.value"
              class="filter-tab"
              :class="{ 'is-active': activeFilter === option.value }"
              @tap="selectFilter(option.value)"
            >
              <text class="filter-tab-text">{{ option.label }}</text>
              <text class="filter-tab-count">{{ option.count }}</text>
            </view>
          </view>
        </scroll-view>

      <scroll-view scroll-y class="memory-list" @scrolltolower="loadMore">
        <view v-if="isLoading" class="skeleton-list">
          <view v-for="index in 3" :key="index" class="memory-card skeleton-card">
            <view class="skeleton-line skeleton-content-line"></view>
            <view class="skeleton-line skeleton-content-line short"></view>
            <view class="skeleton-meta-row">
              <view class="skeleton-line skeleton-pill"></view>
              <view class="skeleton-line skeleton-score"></view>
            </view>
          </view>
        </view>

        <view v-else-if="memories.length === 0" class="empty-state">
          <image class="empty-icon" src="/static/icons/drawer_brain.svg" mode="aspectFit" />
          <text class="empty-title">{{ emptyStateTitle }}</text>
          <text class="empty-text">{{ emptyStateDescription }}</text>
        </view>

        <view v-else>
          <view v-for="row in timeline" :key="row.id" class="timeline-entry">
            <text v-if="row.heading" class="timeline-date">{{ row.heading }}</text>
            <MemoryItemCard
              :item="row.item"
              :is-editing="editingId === row.item.id"
              :editing-content="editingContent"
              :editable="!readOnly && row.item.is_local && !row.item.consolidation_id && !row.item.is_superseded"
              :local-label="localLabel"
              :group-mode="Boolean(groupPersonaId)"
              @open-detail="openDetail"
              @start-edit="startInlineEdit"
              @update:editing-content="editingContent = $event"
              @cancel-edit="cancelInlineEdit"
              @save-edit="saveInlineEdit"
              @delete="deleteMemory"
            />
          </view>
        </view>

        <view v-if="!isLoading && memories.length > 0" class="list-footer">
          <text v-if="isMoreLoading" class="footer-text">正在加载更多...</text>
          <text v-else-if="!hasMore" class="footer-text">没有更多记忆了</text>
        </view>
      </scroll-view>

      <MemoryAddComposer
        v-if="!groupPersonaId"
        v-model="newMemoryContent"
        :expanded="isAddMemoryOpen"
        @open="openAddMemory"
        @cancel="closeAddMemory"
        @submit="addMemory"
      />
      </view>
      <AppConfirmModal
        :is-open="pendingDeleteTarget !== null"
        title="确认删除"
        content="确定要永久删除这条记忆吗？AI 在检索时将不再持有该认知。"
        confirm-text="删除记忆"
        tone="danger"
        @confirm="confirmPendingDelete"
        @cancel="pendingDeleteTarget = null"
      />
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref, computed, watch, onBeforeUnmount } from "vue";
import { recordDate } from "@/utils/memoryGraphView";
import { deleteGroupMemberMemory, getGroupMemberMemories, updateGroupMemberMemory } from "@/api/groupSessions";
import MemoryProcessingPanel from "./MemoryProcessingPanel.vue";
import MemoryConsolidationPanel from "./MemoryConsolidationPanel.vue";
import MemoryDetailPanel from "./MemoryDetailPanel.vue";
import MemoryGraphPanel from "./MemoryGraphPanel.vue";
import MemoryItemCard from "./MemoryItemCard.vue";
import MemoryAddComposer from "./MemoryAddComposer.vue";
import AppConfirmModal from "@/components/common/AppConfirmModal.vue";
import {
  getSessionMemories,
  createSessionMemory,
  updateSessionMemory,
  deleteSessionMemory
} from "@/api/memories";
import type {
  MemoryChunk,
  SessionKnowledgeGraphResponse,
  MemoryScope,
  MemoryStats,
  MemoryStatus
} from "@/types/memories";

const props = defineProps<{
  isOpen: boolean;
  sessionId: number | null;
  contextTitle?: string;
  localLabel?: string;
  groupPersonaId?: number;
  readOnly?: boolean;
}>();

const emit = defineEmits<{
  (e: "close"): void;
}>();

const fetchMemories = (sessionId: number, options: import("@/types/memories").GetSessionMemoriesParams) =>
  props.groupPersonaId ? getGroupMemberMemories(sessionId, props.groupPersonaId, options) : getSessionMemories(sessionId, options);
const memories = ref<MemoryChunk[]>([]);
type MemoryPanelTab = "memories" | "graph" | "consolidation";
const activeTab = ref<MemoryPanelTab>("memories");
const showConsolidation = computed({
  get: () => activeTab.value === "consolidation",
  set: (value: boolean) => { activeTab.value = value ? "consolidation" : "memories"; },
});
const graphRefreshToken = ref(0);
const graphMounted = ref(false);
const graphData = ref<SessionKnowledgeGraphResponse | null>(null);
const graphError = ref(false);
const detailId = ref<number | null>(null);
const graphJump = ref<{ key: string; sequence: number } | null>(null);
function acceptGraph(data: SessionKnowledgeGraphResponse) {
  if (data.session_id !== props.sessionId || !props.isOpen) return;
  graphData.value = data;
  graphError.value = false;
}
function onGraphFailed() {
  graphData.value = null;
  graphError.value = true;
}
function openDetail(id: number) {
  if (props.groupPersonaId || props.sessionId === null) return;
  graphMounted.value = true;
  detailId.value = id;
}
function jumpToEntity(key: string) {
  setActiveTab("graph");
  graphJump.value = { key, sequence: (graphJump.value?.sequence ?? 0) + 1 };
}
watch(graphRefreshToken, () => {
  graphData.value = null;
  graphError.value = false;
});
const setActiveTab = (tab: MemoryPanelTab) => {
  detailId.value = null;
  if (tab === "graph") graphMounted.value = true;
  activeTab.value = tab;
};
const onMemoryChanged = () => {
  graphRefreshToken.value++;
  void loadMemories();
};
const searchQuery = ref("");
const isLoading = ref(false);
const isMoreLoading = ref(false);

// Pagination states
const limit = 20;
const offset = ref(0);
const hasMore = ref(true);
const facets = ref<MemoryStats>({
  effective_total: 0,
  local_active: 0,
  inherited_active: 0,
  superseded: 0
});

// Inline editing states
const editingId = ref<number | null>(null);
const editingContent = ref("");
const isMutating = ref(false);
const pendingDeleteTarget = ref<{ id: number; sessionId: number; personaId: number | undefined } | null>(null);

// New memory creation states
const newMemoryContent = ref("");
const isAddMemoryOpen = ref(false);

type MemoryFilter = "all" | "local" | "inherited" | "superseded";

const activeFilter = ref<MemoryFilter>("all");
const filterOptions = computed<ReadonlyArray<{
  label: string;
  value: MemoryFilter;
  count: number;
}>>(() => [
  { label: "全部", value: "all", count: facets.value.effective_total },
  {
    label: props.localLabel || "当前故事",
    value: "local",
    count: facets.value.local_active
  },
  { label: "继承", value: "inherited", count: facets.value.inherited_active },
  { label: "历史原卡", value: "superseded", count: facets.value.superseded }
]);

const getFilterQuery = (
  filter: MemoryFilter
): { scope: MemoryScope; status: MemoryStatus } => {
  if (filter === "local") return { scope: "local", status: "active" };
  if (filter === "inherited") return { scope: "inherited", status: "active" };
  if (filter === "superseded") return { scope: "all", status: "superseded" };
  return { scope: "all", status: "active" };
};

const openAddMemory = () => {
  isAddMemoryOpen.value = true;
};

const closeAddMemory = () => {
  isAddMemoryOpen.value = false;
  newMemoryContent.value = "";
};

let loadRequestId = 0;

async function loadMemories() {
  if (props.sessionId === null) return;
  const requestId = ++loadRequestId;
  const { scope, status } = getFilterQuery(activeFilter.value);
  isLoading.value = true;
  offset.value = 0;
  hasMore.value = true;
  memories.value = [];
  try {
    const res = await fetchMemories(props.sessionId, {
      q: searchQuery.value,
      scope,
      status,
      limit,
      offset: 0,
    });
    if (requestId !== loadRequestId) return;
    memories.value = res.items;
    facets.value = res.facets;
    hasMore.value = res.has_more;
    offset.value = res.offset + res.items.length;
  } catch (e) {
    if (requestId !== loadRequestId) return;
    console.error("Failed to load memories", e);
    uni.showToast({ title: "加载记忆失败", icon: "none" });
  } finally {
    if (requestId === loadRequestId) {
      isLoading.value = false;
    }
  }
}

const selectFilter = async (filter: MemoryFilter) => {
  if (activeFilter.value === filter) return;
  activeFilter.value = filter;
  editingId.value = null;
  editingContent.value = "";
  await loadMemories();
};

// Load memories when modal opens or sessionId changes
let suppressSearchWatch = false;
let searchTimeout: ReturnType<typeof setTimeout> | null = null;
const clearSearchTimer = () => {
  if (searchTimeout) {
    clearTimeout(searchTimeout);
    searchTimeout = null;
  }
};
watch(
  [() => props.isOpen, () => props.sessionId, () => props.groupPersonaId],
  async ([newOpen, newSessionId]) => {
    loadRequestId++;
    clearSearchTimer();
    pendingDeleteTarget.value = null;
    activeTab.value = "memories";
    graphMounted.value = false;
    graphData.value = null;
    graphJump.value = null;
    graphError.value = false;
    detailId.value = null;
    editingId.value = null;
    editingContent.value = "";
    if (newOpen && newSessionId !== null) {
      // 打开弹窗时清空搜索框，避免防抖监听器再发一次重复请求
      suppressSearchWatch = true;
      searchQuery.value = "";
      suppressSearchWatch = false;
      activeFilter.value = "all";
      isAddMemoryOpen.value = false;
      newMemoryContent.value = "";
      facets.value = {
        effective_total: 0,
        local_active: 0,
        inherited_active: 0,
        superseded: 0
      };
      await loadMemories();
    }
  },
  { immediate: true }
);

// 监听搜索词变化并进行防抖检索
watch(searchQuery, () => {
  clearSearchTimer();
  if (suppressSearchWatch) return;
  searchTimeout = setTimeout(async () => {
    searchTimeout = null;
    if (props.isOpen && props.sessionId !== null) {
      await loadMemories();
    }
  }, 300);
});

onBeforeUnmount(() => {
  clearSearchTimer();
});

const loadMore = async () => {
  if (props.sessionId === null || isMoreLoading.value || !hasMore.value) return;
  const requestId = loadRequestId;
  const sessionId = props.sessionId;
  const filter = activeFilter.value;
  const query = searchQuery.value;
  const { scope, status } = getFilterQuery(filter);
  isMoreLoading.value = true;
  try {
    const res = await fetchMemories(sessionId, {
      q: query,
      scope,
      status,
      limit,
      offset: offset.value,
    });
    if (
      requestId !== loadRequestId ||
      props.sessionId !== sessionId ||
      activeFilter.value !== filter ||
      searchQuery.value !== query
    ) return;
    const existingIds = new Set(memories.value.map((memory) => memory.id));
    const newItems = res.items.filter((memory) => !existingIds.has(memory.id));
    memories.value.push(...newItems);
    facets.value = res.facets;
    hasMore.value = res.has_more;
    offset.value = res.offset + res.items.length;
  } catch (e) {
    console.error("Failed to load more memories", e);
  } finally {
    isMoreLoading.value = false;
  }
};

// 只合并相邻日期，保留服务端分页顺序。
const timeline = computed(() => {
  let previous = "";
  return memories.value.map((item) => {
    const date = recordDate(item.created_at) || "日期未记录";
    const heading = date === previous ? "" : date;
    previous = date;
    return { id: item.id, item, heading };
  });
});

const emptyStateTitle = computed(() => {
  if (searchQuery.value.trim()) return "没有找到相关记忆";
  if (activeFilter.value !== "all") return "这个分类还没有记忆";
  return "还没有记忆";
});

const emptyStateDescription = computed(() => {
  if (searchQuery.value.trim()) return "换个关键词试试，或清空搜索内容";
  if (activeFilter.value !== "all") return "可以切换其他分类查看";
  return "聊天过程中，AI 会自动整理值得记住的信息";
});

// Inline editing functions
const canMutateGroupItem = (id: number) => {
  if (!props.groupPersonaId) return true;
  const item = memories.value.find((m) => m.id === id);
  return Boolean(item && item.is_local && !item.is_superseded);
};

const startInlineEdit = (item: MemoryChunk) => {
  if (props.readOnly || !canMutateGroupItem(item.id)) return;
  editingId.value = item.id;
  editingContent.value = item.content;
};

const cancelInlineEdit = () => {
  editingId.value = null;
  editingContent.value = "";
};

watch(
  () => [props.readOnly, props.sessionId, props.groupPersonaId],
  ([ro], [, prevSid, prevPid]) => {
    if (ro || props.sessionId !== prevSid || props.groupPersonaId !== prevPid) {
      cancelInlineEdit();
    }
  }
);

const saveInlineEdit = async (id: number) => {
  if (props.sessionId === null || props.readOnly || isMutating.value || !canMutateGroupItem(id)) return;
  const content = editingContent.value.trim();
  if (!content) {
    uni.showToast({ title: "内容不能为空", icon: "none" });
    return;
  }
  if (props.groupPersonaId && [...content].length > 500) {
    uni.showToast({ title: "记忆内容最多 500 字", icon: "none" });
    return;
  }

  const targetSessionId = props.sessionId;
  const targetPersonaId = props.groupPersonaId;
  isMutating.value = true;
  try {
    uni.showLoading({ title: "正在保存..." });
    if (targetPersonaId) {
      await updateGroupMemberMemory(targetSessionId, targetPersonaId, id, content);
    } else {
      const item = memories.value.find((m) => m.id === id);
      const score = item ? item.importance_score : 0.8;
      await updateSessionMemory(targetSessionId, id, content, score);
    }
    if (props.sessionId === targetSessionId && props.groupPersonaId === targetPersonaId) {
      editingId.value = null;
      editingContent.value = "";
      graphRefreshToken.value++;
      await loadMemories();
    }
    uni.hideLoading();
    uni.showToast({ title: "保存成功", icon: "success" });
  } catch (e) {
    uni.hideLoading();
    console.error("Failed to save memory edit", e);
    const raw = e instanceof Error ? e.message : "";
    const detail = raw.match(/"detail"\s*:\s*"([^"]+)"/)?.[1];
    uni.showToast({ title: detail || "保存失败", icon: "none" });
  } finally {
    isMutating.value = false;
  }
};

const executeDeleteMemory = async (id: number, targetSessionId: number, targetPersonaId: number | undefined) => {
  if (
    isMutating.value
    || props.readOnly
    || props.sessionId !== targetSessionId
    || props.groupPersonaId !== targetPersonaId
    || !canMutateGroupItem(id)
  ) {
    return;
  }
  isMutating.value = true;
  try {
    uni.showLoading({ title: "正在删除..." });
    if (targetPersonaId) {
      await deleteGroupMemberMemory(targetSessionId, targetPersonaId, id);
    } else {
      await deleteSessionMemory(targetSessionId, id);
    }
    if (props.sessionId === targetSessionId && props.groupPersonaId === targetPersonaId) {
      graphRefreshToken.value++;
      await loadMemories();
    }
    uni.hideLoading();
    uni.showToast({ title: "删除成功", icon: "success" });
  } catch (e) {
    uni.hideLoading();
    console.error("Failed to delete memory", e);
    const raw = e instanceof Error ? e.message : "";
    const detail = raw.match(/"detail"\s*:\s*"([^"]+)"/)?.[1];
    uni.showToast({ title: detail || "删除失败", icon: "none" });
  } finally {
    isMutating.value = false;
  }
};

const confirmPendingDelete = () => {
  const target = pendingDeleteTarget.value;
  pendingDeleteTarget.value = null;
  if (!target) return;
  void executeDeleteMemory(target.id, target.sessionId, target.personaId);
};

// Delete memory
const deleteMemory = (id: number) => {
  if (props.sessionId === null || props.readOnly || isMutating.value || !canMutateGroupItem(id)) return;
  const targetSessionId = props.sessionId;
  const targetPersonaId = props.groupPersonaId;
  const host = globalThis as Record<string, unknown>;
  if (
    !("window" in host) &&
    !("wx" in host) &&
    !("plus" in host) &&
    typeof uni !== "undefined" &&
    typeof uni.showModal === "function"
  ) {
    uni.showModal({
      title: "确认删除",
      content: "确定要永久删除这条记忆吗？AI 在检索时将不再持有该认知。",
      confirmColor: "#d9655d",
      cancelColor: "#64716b",
      success: async (res) => {
        if (!res.confirm) return;
        await executeDeleteMemory(id, targetSessionId, targetPersonaId);
      }
    });
    return;
  }
  pendingDeleteTarget.value = { id, sessionId: targetSessionId, personaId: targetPersonaId };
};

// Add memory
const addMemory = async () => {
  if (props.sessionId === null || props.groupPersonaId) return;
  const content = newMemoryContent.value.trim();
  if (!content) return;

  try {
    uni.showLoading({ title: "正在写入..." });
    await createSessionMemory(props.sessionId, content, 0.8);
    closeAddMemory();
    activeFilter.value = "local";
    graphRefreshToken.value++;
    await loadMemories();
    uni.hideLoading();
    uni.showToast({ title: "写入成功", icon: "success" });
  } catch (e) {
    uni.hideLoading();
    console.error("Failed to add memory", e);
    uni.showToast({ title: "写入失败", icon: "none" });
  }
};
</script>

<style scoped>
.tab-content {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  height: 0;
}
.processing-container { padding: 8rpx 28rpx 4rpx; flex-shrink: 0; }
.mode-segmented-wrap {
  padding: 0 32rpx;
  flex-shrink: 0;
  background-color: var(--app-color-surface, #fff);
}
.mode-segmented {
  display: flex;
  gap: 44rpx;
}
.mode-seg-item {
  height: 72rpx;
  display: flex;
  align-items: center;
  border-bottom: 4rpx solid transparent;
  transition: border-color 0.18s ease;
}
.mode-seg-item.is-active {
  border-color: var(--app-color-primary-strong, #427a6a);
}
.mode-seg-text {
  font-size: 28rpx;
  font-weight: 560;
  color: var(--app-color-text-secondary, #64716b);
}
.mode-seg-item.is-active .mode-seg-text {
  color: var(--app-color-primary-strong, #427a6a);
  font-weight: 680;
}
/* Backdrop */
.modal-backdrop {
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  height: 100dvh;
  background-color: var(--app-color-mask, rgba(25, 37, 32, 0.42));
  backdrop-filter: blur(10px);
  z-index: 110; /* Higher than ChatDrawer's 100 */
  display: flex;
  align-items: flex-end;
  justify-content: center;
  animation: fadeIn 0.22s ease;
}

@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

/* Modal Body — 移动端底部大画幅 Sheet */
.memory-modal {
  width: 100vw;
  max-width: 820rpx;
  height: 88vh;
  height: 88dvh;
  background-color: var(--app-color-background, #f7f9f7);
  border-radius: 36rpx 36rpx 0 0;
  display: flex;
  flex-direction: column;
  box-shadow: var(--app-shadow-raised, 0 -12rpx 48rpx rgba(25, 37, 32, 0.16));
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  overflow: hidden;
  animation: sheetSlideUp 0.28s cubic-bezier(0.16, 1, 0.3, 1);
}

@keyframes sheetSlideUp {
  from { transform: translateY(100%); }
  to { transform: translateY(0); }
}

.sheet-grabber-row {
  display: flex;
  justify-content: center;
  padding: 14rpx 0 4rpx;
  background-color: var(--app-color-surface, #ffffff);
  flex-shrink: 0;
}

.sheet-grabber {
  width: 68rpx;
  height: 7rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.18));
}

@media (min-width: 900px) {
  .modal-backdrop {
    align-items: center;
  }
  .memory-modal {
    width: 90vw;
    max-width: 740rpx;
    height: 82vh;
    border-radius: 32rpx;
    border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
    animation: scaleUp 0.26s cubic-bezier(0.16, 1, 0.3, 1);
  }
  .sheet-grabber-row {
    display: none;
  }
}

@keyframes scaleUp {
  from { transform: scale(0.96); opacity: 0; }
  to { transform: scale(1); opacity: 1; }
}

/* Header */
.modal-header {
  padding: 12rpx 32rpx;
  display: flex;
  justify-content: space-between;
  align-items: center;
  background-color: var(--app-color-surface, #ffffff);
  flex-shrink: 0;
}

.header-title-row {
  display: flex;
  align-items: center;
  gap: 12rpx;
  min-width: 0;
}

.header-copy {
  display: flex;
  flex-direction: column;
  gap: 2rpx;
  min-width: 0;
}

.modal-title {
  font-size: 36rpx;
  font-weight: 700;
  color: var(--app-color-text-primary, #26332e);
  letter-spacing: -0.3px;
}

.modal-subtitle {
  font-size: 23rpx;
  line-height: 1.35;
  color: var(--app-color-text-secondary, #64716b);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.close-btn {
  width: 56rpx;
  height: 56rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border-radius: 50%;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  transition: background-color 0.2s;
}

.close-btn:active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.close-icon {
  width: 24rpx;
  height: 24rpx;
  opacity: 0.68;
  filter: var(--app-icon-filter, none);
}

/* Search Box */
.search-container {
  padding: 10rpx 28rpx 8rpx;
  background-color: var(--app-color-background, #f7f9f7);
  flex-shrink: 0;
}

.search-box {
  position: relative;
  display: flex;
  align-items: center;
}

.search-input {
  width: 100%;
  height: 64rpx;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.1));
  border-radius: 999rpx;
  padding: 0 60rpx 0 24rpx;
  font-size: 25rpx;
  color: var(--app-color-text-primary, #26332e);
  box-sizing: border-box;
}

.search-clear-btn {
  position: absolute;
  right: 12rpx;
  width: 42rpx;
  height: 42rpx;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--app-color-surface-muted, #f1f5f3);
}

.search-clear-text {
  font-size: 24rpx;
  color: var(--app-color-text-secondary, #64716b);
  line-height: 1;
}

.filter-scroll {
  width: 100%;
  flex-shrink: 0;
  background-color: var(--app-color-background, #f7f9f7);
}

.filter-tabs {
  display: inline-flex;
  align-items: center;
  gap: 10rpx;
  padding: 4rpx 28rpx 12rpx;
}

.filter-tab {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8rpx;
  height: 48rpx;
  padding: 0 10rpx;
  border-radius: 999rpx;
  transition: background-color 0.18s ease, border-color 0.18s ease, transform 0.16s ease;
}

.filter-tab:active {
  transform: scale(0.96);
}

.filter-tab.is-active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
}

.filter-tab-text {
  color: var(--app-color-text-secondary, #64716b);
  font-size: 24rpx;
  font-weight: 560;
  white-space: nowrap;
}

.filter-tab.is-active .filter-tab-text {
  color: var(--app-color-primary-strong, #427a6a);
  font-weight: 680;
}

.filter-tab-count {
  min-width: 26rpx;
  height: 26rpx;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 13rpx;
  color: var(--app-color-text-muted, #68766f);
  font-size: 21rpx;
  font-weight: 620;
  line-height: 1;
}

.filter-tab.is-active .filter-tab-count {
  color: var(--app-color-primary-strong, #427a6a);
  background-color: var(--app-color-surface, #ffffff);
}

/* Memory List */
.memory-list {
  flex: 1;
  height: 0;
  min-height: 0;
  padding: 6rpx 28rpx 16rpx;
  box-sizing: border-box;
}

.timeline-entry {
  margin-left: 10rpx;
  border-left: 1px solid var(--app-color-border-strong, #cfddd7);
  padding: 0 0 16rpx 26rpx;
}

.timeline-date {
  display: block;
  position: relative;
  padding: 14rpx 0 18rpx;
  font-size: 24rpx;
  line-height: 34rpx;
  color: var(--app-color-text-secondary, #526b62);
  font-weight: 600;
}

.timeline-date::before {
  content: "";
  position: absolute;
  left: -27rpx;
  top: 31rpx;
  transform: translate(-50%, -50%);
  width: 14rpx;
  height: 14rpx;
  border-radius: 50%;
  background-color: var(--app-color-primary-strong, #427a6a);
  box-shadow: 0 0 0 6rpx var(--app-color-background, #f7f9f7);
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 100rpx 32rpx;
}

.empty-icon {
  width: 72rpx;
  height: 72rpx;
  margin-bottom: 24rpx;
  opacity: 0.2;
  filter: var(--app-icon-filter, none);
}

.empty-title {
  margin-bottom: 10rpx;
  color: var(--app-color-text-primary, #26332e);
  font-size: 28rpx;
  font-weight: 650;
}

.empty-text {
  max-width: 460rpx;
  font-size: 23rpx;
  line-height: 1.5;
  color: var(--app-color-text-secondary, #64716b);
  text-align: center;
}

/* Loading skeleton */
.skeleton-list {
  width: 100%;
}

.skeleton-card {
  padding: 24rpx;
  margin-bottom: 16rpx;
  border-radius: 20rpx;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  overflow: hidden;
}

.skeleton-line {
  position: relative;
  overflow: hidden;
  background-color: var(--app-color-surface-muted, rgba(112, 174, 155, 0.12));
}

.skeleton-line::after {
  position: absolute;
  top: 0;
  bottom: 0;
  left: -80%;
  width: 70%;
  content: "";
  background: linear-gradient(90deg, transparent, var(--app-color-skeleton-shine, rgba(255, 255, 255, 0.7)), transparent);
  animation: skeletonShimmer 1.35s ease-in-out infinite;
}

.skeleton-content-line {
  width: 100%;
  height: 24rpx;
  border-radius: 8rpx;
  margin-bottom: 14rpx;
}

.skeleton-content-line.short {
  width: 66%;
  margin-bottom: 22rpx;
}

.skeleton-meta-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.skeleton-pill {
  width: 132rpx;
  height: 30rpx;
  border-radius: 15rpx;
}

.skeleton-score {
  width: 76rpx;
  height: 20rpx;
  border-radius: 8rpx;
}

@keyframes skeletonShimmer {
  to { left: 130%; }
}

/* Pagination Footer */
.list-footer {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20rpx 0 32rpx 0;
}

.footer-text {
  font-size: 22rpx;
  color: var(--app-color-text-muted, #89958f);
  letter-spacing: 0.2px;
}

@media (prefers-reduced-motion: reduce) {
  .modal-backdrop,
  .memory-modal,
  .skeleton-line::after {
    animation: none !important;
  }
  .mode-seg-item,
  .filter-tab {
    transition: none;
  }
}
</style>
