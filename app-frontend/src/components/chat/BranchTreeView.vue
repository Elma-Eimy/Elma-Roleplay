<template>
  <view class="tree-view-container">
    <view v-if="sessionTreeRoots.length > 0" class="forest-container">
      <view 
        v-for="(root, index) in sessionTreeRoots" 
        :key="root.id" 
        class="tree-root-section"
      >
        <!-- 故事线标题分割线 -->
        <view class="tree-root-header">
          <view class="header-line is-left"></view>
          <text class="header-title">故事线 #{{ sessionTreeRoots.length - index }}</text>
          <view class="header-line is-right"></view>
        </view>
        
        <!-- 树根节点开始渲染 -->
        <view class="tree-content">
          <BranchTreeNode
            :node="root"
            :depth="0"
            :is-last="true"
            :latest-session-id="latestSessionId"
            :current-session-id="currentSessionId"
            @tap-node="emitTapNode"
            @longpress-node="emitLongpressNode"
            @branch-node="emitBranchNode"
          />
        </view>
      </view>
    </view>
    
    <AppStatusState
      v-else
      kind="empty"
      title="故事线还没有分支"
      description="从当前故事开启新的选择后，分支会在这里生长。"
      compact
    />
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import BranchTreeNode from "./BranchTreeNode.vue";
import AppStatusState from "@/components/common/AppStatusState.vue";
import type { BranchTreeSession, BranchTreeNodeData } from "@/types/chat";

const props = defineProps<{
  sessions: BranchTreeSession[];
  currentSessionId?: number | null;
}>();

const emit = defineEmits<{
  (e: 'tap-node', session: BranchTreeSession): void;
  (e: 'longpress-node', session: BranchTreeSession): void;
  (e: 'branch-node', session: BranchTreeSession): void;
}>();

// 将扁平会话列表转换为时空森林（包含多个树）
const sessionTreeRoots = computed(() => {
  const list = props.sessions || [];
  if (list.length === 0) return [];

  const map: { [key: number]: BranchTreeNodeData } = {};
  const roots: BranchTreeNodeData[] = [];

  // 1. 初始化节点映射
  list.forEach(s => {
    map[s.id] = {
      ...s,
      children: [],
      depth: 0
    };
  });

  // 2. 将子节点关联到对应的父节点
  list.forEach(s => {
    const node = map[s.id];
    if (s.parent_session_id && map[s.parent_session_id]) {
      map[s.parent_session_id].children.push(node);
    } else {
      roots.push(node);
    }
  });

  // 3. 递归设置深度并对子分支按创建时间先后排序
  const setDepthAndSort = (node: BranchTreeNodeData, depth: number) => {
    node.depth = depth;
    node.children.sort((a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime());
    node.children.forEach(child => setDepthAndSort(child, depth + 1));
  };

  roots.forEach(root => setDepthAndSort(root, 0));

  // 4. 按各个树的最新更新时间（树中任何分支的最晚活跃时间）降序排列
  roots.sort((a, b) => {
    const getNewestUpdateTime = (node: BranchTreeNodeData): number => {
      let maxTime = new Date(node.updated_at).getTime();
      node.children.forEach(child => {
        const childMax = getNewestUpdateTime(child);
        if (childMax > maxTime) maxTime = childMax;
      });
      return maxTime;
    };
    return getNewestUpdateTime(b) - getNewestUpdateTime(a);
  });

  return roots;
});

// 计算哪个时空会话是最近活跃的
const latestSessionId = computed(() => {
  const list = props.sessions || [];
  if (list.length === 0) return null;
  let latest = list[0];
  let latestTime = new Date(latest.updated_at).getTime();
  
  list.forEach(s => {
    const time = new Date(s.updated_at).getTime();
    if (time > latestTime) {
      latest = s;
      latestTime = time;
    }
  });
  return latest.id;
});

const emitTapNode = (session: BranchTreeSession) => emit('tap-node', session);
const emitLongpressNode = (session: BranchTreeSession) => emit('longpress-node', session);
const emitBranchNode = (session: BranchTreeSession) => emit('branch-node', session);
</script>

<style scoped>
.tree-view-container {
  width: 100%;
  display: flex;
  flex-direction: column;
}

.forest-container {
  display: flex;
  flex-direction: column;
  gap: 40rpx;
  padding: 0rpx 0rpx;
}

.tree-root-section {
  display: flex;
  flex-direction: column;
}

/* ===== 时空宇宙线的分隔条 ===== */
.tree-root-header {
  display: flex;
  align-items: center;
  margin-bottom: 28rpx;
  padding: 0 10rpx;
}

.header-line {
  flex: 1;
  height: 1px;
}

.header-line.is-left {
  background: linear-gradient(90deg, transparent 0%, var(--app-color-border-strong, rgba(38, 51, 46, 0.14)) 100%);
}

.header-line.is-right {
  background: linear-gradient(90deg, var(--app-color-border-strong, rgba(38, 51, 46, 0.14)) 0%, transparent 100%);
}

.header-title {
  font-size: 22rpx;
  color: var(--app-color-text-muted, #68766f);
  font-weight: 600;
  padding: 0 20rpx;
  letter-spacing: 0.6rpx;
}

.tree-content {
  display: flex;
  flex-direction: column;
  width: 100%;
}

</style>
