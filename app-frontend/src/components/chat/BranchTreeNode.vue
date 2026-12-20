<template>
  <view class="branch-tree-node" :class="{ 'is-root': depth === 0 }">
    <!-- 节点行（包含连接线和卡片） -->
    <view class="node-card-row">
      <!-- 非根节点的连接线区域 -->
      <view v-if="depth > 0" class="connector-line-wrapper">
        <view class="connector-line-curve"></view>
        <view v-if="!isLast" class="connector-line-tail"></view>
      </view>

      <!-- 卡片主体 -->
      <view 
        class="node-card" 
        :class="{ 'is-latest': node.id === latestSessionId, 'is-current': currentSessionId !== undefined && currentSessionId !== null && node.id === currentSessionId }"
        @tap="onTap"
        @longpress="onLongPress"
        @contextmenu.prevent="onLongPress"
      >
        <!-- 卡片头部信息 -->
        <view class="card-header">
          <text class="card-title">{{ node.title || '未命名故事' }}</text>
          <view
            v-if="(currentSessionId !== undefined && currentSessionId !== null && node.id === currentSessionId) || node.id === latestSessionId"
            class="card-badges"
          >
            <view v-if="currentSessionId !== undefined && currentSessionId !== null && node.id === currentSessionId" class="current-badge">
              <view class="current-badge-dot"></view>
              <text class="current-badge-text">当前所在</text>
            </view>
            <view v-if="node.id === latestSessionId" class="latest-badge">
              <text class="latest-badge-text">最近续写</text>
            </view>
          </view>
        </view>

        <!-- 聊天信息预览 -->
        <text class="card-preview">{{ node.lastMessage || '从这里开始新的故事…' }}</text>

        <!-- 状态标签 -->
        <view v-if="node.persona?.affection_score !== undefined || node.persona?.current_mood" class="card-meta">
          <view v-if="node.persona?.affection_score !== undefined" class="meta-tag affection">
            <image class="affection-heart-icon-node" src="/static/icons/meta_heart.svg" mode="aspectFit" />
            <text class="tag-val">{{ node.persona.affection_score }}</text>
          </view>
          <view v-if="node.persona?.current_mood" class="meta-tag mood">
            <text class="tag-val">{{ node.persona.current_mood }}</text>
          </view>
        </view>

        <!-- 卡片底部操作栏 -->
        <view class="card-footer">
          <text class="card-date">{{ formattedDate }}</text>

          <view class="card-actions">
            <view class="action-btn branch" @tap.stop="onBranch">
              <image class="action-icon" src="/static/icons/header_plus.svg" mode="aspectFit" />
              <text class="action-text">从此分叉</text>
            </view>
            <view class="action-btn enter" @tap.stop="onTap">
              <text class="action-text enter-text">继续 ›</text>
            </view>
          </view>
        </view>
      </view>
    </view>

    <!-- 递归子节点列表 -->
    <view v-if="node.children && node.children.length > 0" class="children-wrapper">
      <BranchTreeNode
        v-for="(child, index) in node.children"
        :key="child.id"
        :node="child"
        :depth="depth + 1"
        :is-last="index === node.children.length - 1"
        :latest-session-id="latestSessionId"
        :current-session-id="currentSessionId"
        @tap-node="emitTapNode"
        @longpress-node="emitLongpressNode"
        @branch-node="emitBranchNode"
      />
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";

// 声明组件选项（Vue 3.3+）
defineOptions({
  name: 'BranchTreeNode'
});

import type { BranchTreeSession, BranchTreeNodeData } from "@/types/chat";

const props = defineProps<{
  node: BranchTreeNodeData;
  depth: number;
  isLast: boolean;
  latestSessionId: number | null;
  currentSessionId?: number | null;
}>();

const emit = defineEmits<{
  (e: 'tap-node', session: BranchTreeSession): void;
  (e: 'longpress-node', session: BranchTreeSession): void;
  (e: 'branch-node', session: BranchTreeSession): void;
}>();

const formattedDate = computed(() => {
  if (!props.node.updated_at) return "";
  const date = new Date(props.node.updated_at);
  const now = new Date();
  const isToday = date.toDateString() === now.toDateString();
  
  if (isToday) {
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
  }
  return date.toLocaleDateString([], { month: 'short', day: 'numeric' });
});

const onTap = () => {
  emit('tap-node', props.node);
};

const onLongPress = () => {
  emit('longpress-node', props.node);
};

const onBranch = () => {
  emit('branch-node', props.node);
};

// 递归向上传递事件
const emitTapNode = (session: BranchTreeSession) => emit('tap-node', session);
const emitLongpressNode = (session: BranchTreeSession) => emit('longpress-node', session);
const emitBranchNode = (session: BranchTreeSession) => emit('branch-node', session);
</script>

<style scoped>
.branch-tree-node {
  display: flex;
  flex-direction: column;
  width: 100%;
}

.node-card-row {
  display: flex;
  flex-direction: row;
  align-items: flex-start;
  position: relative;
}

/* ===== 连接线连接层样式 ===== */
.connector-line-wrapper {
  position: relative;
  width: 40rpx;
  align-self: stretch;
  flex-shrink: 0;
}

.connector-line-curve {
  position: absolute;
  left: 18rpx;
  top: -24rpx;
  width: 22rpx;
  height: 68rpx;
  border-left: 2rpx solid var(--app-color-border-strong, rgba(38, 51, 46, 0.16));
  border-bottom: 2rpx solid var(--app-color-border-strong, rgba(38, 51, 46, 0.16));
  border-bottom-left-radius: 14rpx;
  box-sizing: border-box;
}

.connector-line-tail {
  position: absolute;
  left: 18rpx;
  top: 30rpx;
  bottom: -24rpx;
  width: 2rpx;
  background-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.16));
}

/* ===== 故事卡片主体 ===== */
.node-card {
  flex: 1;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  border-radius: 20rpx;
  padding: 24rpx 24rpx;
  display: flex;
  flex-direction: column;
  gap: 12rpx;
  box-shadow: 0 4rpx 14rpx rgba(45, 72, 62, 0.04);
  transition: all 0.25s cubic-bezier(0.16, 1, 0.3, 1);
  margin-bottom: 24rpx;
  position: relative;
}

.node-card:active {
  transform: scale(0.985);
  border-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
}

/* 最新故事的高亮框线 */
.node-card.is-latest {
  border-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  background-color: var(--app-color-surface, #ffffff);
}

.node-card.is-current {
  border-color: var(--app-color-primary, #70ae9b);
  box-shadow: var(--app-shadow-soft, 0 8rpx 22rpx rgba(45, 72, 62, 0.08)), 0 0 0 2rpx var(--app-color-primary-soft, rgba(112, 174, 155, 0.2));
}

.card-badges {
  display: flex;
  align-items: center;
  gap: 8rpx;
  flex-shrink: 0;
}

.current-badge {
  display: inline-flex;
  align-items: center;
  gap: 6rpx;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  border: 1px solid var(--app-color-primary, #70ae9b);
  border-radius: 999rpx;
  padding: 3rpx 12rpx;
}

.current-badge-dot {
  width: 8rpx;
  height: 8rpx;
  border-radius: 50%;
  background-color: var(--app-color-primary-strong, #427a6a);
}

.current-badge-text {
  font-size: 19rpx;
  color: var(--app-color-primary-strong, #427a6a);
  font-weight: 650;
}

.latest-badge {
  background-color: var(--app-tone-amber-soft, rgba(186, 134, 78, 0.14));
  border-radius: 999rpx;
  padding: 3rpx 12rpx;
}

.latest-badge-text {
  font-size: 19rpx;
  color: var(--app-tone-amber, #a16f37);
  font-weight: 600;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12rpx;
}

.card-title {
  font-size: 29rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #26332e);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
  min-width: 0;
}

.card-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8rpx;
}

.meta-tag {
  display: inline-flex;
  align-items: center;
  gap: 5rpx;
  font-size: 20rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  padding: 4rpx 14rpx;
  border-radius: 999rpx;
}

.meta-tag.affection {
  font-weight: 600;
  color: var(--app-tone-plum, #9c5b6d);
  background-color: var(--app-tone-plum-soft, rgba(156, 91, 109, 0.13));
  border-color: transparent;
}

.affection-heart-icon-node {
  width: 18rpx;
  height: 18rpx;
  flex-shrink: 0;
}

.meta-tag.mood {
  font-weight: 500;
  color: var(--app-color-text-secondary, #64716b);
}

.card-preview {
  font-size: 25rpx;
  color: var(--app-color-text-secondary, #64716b);
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.5;
  min-height: 36rpx;
}

.card-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12rpx;
  margin-top: 2rpx;
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  padding-top: 12rpx;
}

.card-date {
  font-size: 21rpx;
  color: var(--app-color-text-muted, #68766f);
  font-weight: 500;
}

.card-actions {
  display: flex;
  gap: 12rpx;
}

.action-btn {
  display: flex;
  align-items: center;
  gap: 6rpx;
  padding: 8rpx 18rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  transition: all 0.2s;
}

.action-btn:active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.action-btn.enter {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  border-color: var(--app-color-primary, #70ae9b);
}

.action-btn.enter:active {
  opacity: 0.85;
}

.action-icon {
  width: 22rpx;
  height: 22rpx;
  filter: var(--app-icon-filter, none);
}

.action-text {
  font-size: 21rpx;
  font-weight: 600;
  color: var(--app-color-text-secondary, #64716b);
}

.action-text.enter-text {
  color: var(--app-color-primary-strong, #427a6a);
}

/* ===== 子节点缩进容器 ===== */
.children-wrapper {
  position: relative;
  padding-left: 32rpx;
}
</style>
