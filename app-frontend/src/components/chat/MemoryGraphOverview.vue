<template>
  <view class="overview">
    <text v-if="!entities.length" class="guide">这个时间范围内还没有关系记录。</text>
    <template v-else>
      <view class="actions">
        <text class="guide">拖动浏览，点词条查看星轨</text>
        <text class="action" role="button" aria-label="缩小" @tap="zoom = Math.max(0.5, zoom - 0.25)">−</text>
        <text class="action" role="button" aria-label="重置缩放" @tap="zoom = 1">{{ zoom * 100 }}%</text>
        <text class="action" role="button" aria-label="放大" @tap="zoom = Math.min(2, zoom + 0.25)">＋</text>
      </view>
      <movable-area class="viewport">
        <movable-view :key="side" direction="all" class="map"
          :x="offset" :y="offset" :style="{ width: side + 'rpx', height: side + 'rpx' }">
          <view v-for="edge in layout.edges" :key="edge.key" class="line"
            :style="{ left: edge.x * zoom + 'rpx', top: edge.y * zoom + 'rpx',
              width: edge.length * zoom + 'rpx', transform: 'rotate(' + edge.angle + 'rad)' }" />
          <view v-for="node in layout.nodes" :key="node.entity.key" class="point"
            :class="{ hub: node.index === 0 }" role="button" :aria-label="node.entity.name"
            :style="{ left: node.x * zoom + 'rpx', top: node.y * zoom + 'rpx',
              transform: 'translate(-50%, -50%) scale(' + zoom + ')' }"
            @tap="emit('focus', node.entity.key)">
            <text class="name">{{ node.entity.name }}</text>
            <text class="kind">{{ getEntityTypeMeta(node.entity.entity_type).label }} · {{ node.entity.degree }}</text>
          </view>
        </movable-view>
      </movable-area>
      <text class="guide">连线表示双方有关联，方向和不同阶段的记录见星轨档案。</text>
    </template>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import type { KnowledgeGraphEntity, KnowledgeGraphRelation } from "@/types/memories";
import { buildGraphOverview, getEntityTypeMeta } from "@/utils/memoryGraphView";

const props = defineProps<{ entities: KnowledgeGraphEntity[]; relations: KnowledgeGraphRelation[] }>();
const emit = defineEmits<{ (e: "focus", key: string): void }>();
const zoom = ref(1);
const layout = computed(() => buildGraphOverview(props.entities, props.relations));
const side = computed(() => layout.value.size * zoom.value);
const offset = computed(() => uni.upx2px((560 - side.value) / 2));
</script>

<style scoped>
.overview { padding: 16rpx 22rpx; color: var(--app-color-text-secondary, #64716b); }
.actions { display: flex; align-items: center; justify-content: space-between; }
.action { padding: 16rpx; font-size: 26rpx; color: var(--app-color-primary-strong, #427a6a); }
.guide { font-size: 22rpx; line-height: 1.6; }
.viewport {
  margin: 16rpx auto;
  width: 560rpx;
  height: 560rpx;
  overflow: hidden;
  border-radius: 26rpx;
  background: var(--app-color-surface-muted, #f1f5f3);
}
.line { position: absolute; height: 2rpx; background: var(--app-color-border-strong, #bbd4ca); transform-origin: 0 0; }
.point {
  position: absolute;
  width: 132rpx;
  padding: 10rpx 4rpx;
  border-radius: 20rpx;
  border: 1px solid var(--app-color-border-strong, #bbd4ca);
  background: var(--app-color-surface, #fff);
  text-align: center;
}
.hub { border-color: var(--app-color-primary-strong, #427a6a); }
.name { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 24rpx; font-weight: 600; }
.kind { font-size: 19rpx; color: var(--app-color-primary-strong, #427a6a); }
</style>
