<template>
  <view class="graph-panel">
    <view class="graph-toolbar">
      <view class="graph-mode-switch" role="tablist" aria-label="图谱视图切换">
        <view
          class="graph-mode-item"
          :class="{ 'is-active': viewMode === 'orbit' }"
          role="tab"
          :aria-selected="viewMode === 'orbit'"
          @tap="viewMode = 'orbit'"
        >
          <text class="graph-mode-text">星轨</text>
        </view>
        <view class="graph-mode-item" :class="{ 'is-active': viewMode === 'overview' }"
          role="tab" :aria-selected="viewMode === 'overview'" @tap="viewMode = 'overview'">
          <text class="graph-mode-text">全景</text>
        </view>
        <view
          class="graph-mode-item"
          :class="{ 'is-active': viewMode === 'lexicon' }"
          role="tab"
          :aria-selected="viewMode === 'lexicon'"
          @tap="viewMode = 'lexicon'"
        >
          <text class="graph-mode-text">词条簿</text>
        </view>
      </view>
      <view class="graph-toolbar-right">
        <text v-if="graph && graph.stats.entity_count > 0" class="graph-stats-text">
          {{ visibleEntities.length }} 实体 · {{ periodGraph?.relations.length }} 关系
        </text>
        <view
          class="graph-refresh-btn"
          :class="{ 'is-loading': isLoading }"
          role="button"
          aria-label="刷新关系图谱"
          @tap="loadGraph"
        >
          <image class="graph-refresh-icon" src="/static/icons/drawer_sync.svg" mode="aspectFit" />
        </view>
      </view>
    </view>

    <view v-if="graph?.entities.length" class="period-row">
      <view v-for="opt in periods" :key="opt.key" class="period-btn"
        :class="{ 'is-active': period === opt.key }" role="button"
        :aria-pressed="period === opt.key" @tap="period = opt.key">{{ opt.label }}</view>
    </view>
    <scroll-view
      scroll-y
      class="graph-scroll"
      :scroll-into-view="scrollIntoViewId"
      scroll-with-animation
    >
      <view id="graph-top"></view>
      <view v-if="isLoading && !graph" class="graph-skeleton">
        <view class="graph-skeleton-orbit"></view>
        <view class="graph-skeleton-card">
          <view class="graph-sk-line"></view>
          <view class="graph-sk-line is-short"></view>
        </view>
      </view>

      <view v-else-if="loadError" class="graph-empty-state">
        <image class="graph-empty-icon" src="/static/icons/drawer_brain.svg" mode="aspectFit" />
        <text class="graph-empty-title">暂时无法读取关系图谱</text>
        <text class="graph-empty-text">{{ loadError }}</text>
        <view class="graph-empty-action" role="button" @tap="loadGraph">
          <text class="graph-empty-action-text">重新加载</text>
        </view>
      </view>

      <view v-else-if="!graph || graph.entities.length === 0" class="graph-empty-state">
        <image class="graph-empty-icon" src="/static/icons/drawer_brain.svg" mode="aspectFit" />
        <text class="graph-empty-title">关系网还未织成</text>
        <text class="graph-empty-text">随着对话积累与记忆提取，人物、地点、物品和重要约定会自动在这里连成星轨。</text>
      </view>

      <!-- 视图 A：焦点星轨（局部 1 跳关系罗盘） -->
      <view v-else-if="viewMode === 'orbit'" class="orbit-view">
        <scroll-view
          v-if="trail.length > 1"
          scroll-x
          class="trail-scroll"
          :show-scrollbar="false"
        >
          <view class="trail-row">
            <view
              v-for="(item, index) in trail"
              :key="item.key"
              class="trail-step"
              @tap="jumpToTrail(index)"
            >
              <text class="trail-name" :class="{ 'is-current': index === trail.length - 1 }">{{ item.name }}</text>
              <text v-if="index < trail.length - 1" class="trail-sep">›</text>
            </view>
          </view>
        </scroll-view>

        <view class="orbit-stage-wrap">
          <view class="orbit-stage">
            <view class="orbit-ring is-outer"></view>
            <view class="orbit-ring is-inner"></view>
            <view class="orbit-core-glow"></view>

            <!-- 径向连接线 -->
            <view
              v-for="node in orbitLayout.satellites"
              :key="`line-${node.entity.key}`"
              class="orbit-edge-line" :class="{ incoming: node.incoming }"
              :style="{
                left: `${orbitLayout.centerX}rpx`,
                top: `${orbitLayout.centerY}rpx`,
                width: `${node.lineLength}rpx`,
                transform: `rotate(${node.angleDeg}deg)`,
              }"
            ></view>

            <!-- 连线关系微词牌 -->
            <view
              v-for="node in orbitLayout.satellites"
              :key="`label-${node.entity.key}`"
              class="orbit-edge-badge"
              :style="{ left: `${node.labelX}rpx`, top: `${node.labelY}rpx` }"
              role="button" :aria-label="`查看与${node.entity.name}的关系记录`" @tap="showProfile(node.entity)"
            >
              <text class="orbit-edge-text">{{ node.relationLabel }}{{ node.relationCount > 1 ? "+" + (node.relationCount - 1) : "" }}</text>
            </view>

            <!-- 外围卫星节点 -->
            <view
              v-for="node in orbitLayout.satellites"
              :key="`sat-${node.entity.key}`"
              class="orbit-node"
              :class="`tone-${getEntityTypeMeta(node.entity.entity_type).tone}`"
              :style="{ left: `${node.x}rpx`, top: `${node.y}rpx` }"
              role="button"
              :aria-label="`聚焦到 ${node.entity.name}`"
              @tap="focusNode(node.entity.key)"
            >
              <view class="node-dot"></view>
              <text class="node-name">{{ node.entity.name }}</text>
              <text v-if="node.entity.degree > 1" class="node-degree">{{ node.entity.degree }}</text>
            </view>

            <!-- 中心焦点实体 -->
            <view
              v-if="orbitLayout.focusEntity"
              class="orbit-center-node"
              :class="[
                `tone-${getEntityTypeMeta(orbitLayout.focusEntity.entity_type).tone}`,
                { 'is-selected': selectedEvidenceKey === `entity:${orbitLayout.focusEntity.key}` },
              ]"
              role="button"
              :aria-label="`${orbitLayout.focusEntity.name}，点击查看来源记忆`"
              @tap="selectEvidence(`entity:${orbitLayout.focusEntity.key}`, orbitLayout.focusEntity.name, orbitLayout.focusEntity.memory_ids)"
            >
              <text class="center-type-badge">{{ getEntityTypeMeta(orbitLayout.focusEntity.entity_type).label }}</text>
              <text class="center-node-name">{{ orbitLayout.focusEntity.name }}</text>
            </view>
          </view>

          <view
            v-if="orbitLayout.hiddenNeighborCount > 0"
            class="orbit-more-hint"
            role="button"
            @tap="showProfile(null)"
          >
            <text class="orbit-more-text">还有 {{ orbitLayout.hiddenNeighborCount }} 个关联，查看全部关系 ›</text>
          </view>
          <text v-else class="orbit-gesture-hint">{{ orbitLayout.satellites.length ? "点名称切换焦点，点连线标签查看双方关系" : "暂无匹配关系，可切换时间或词条" }}</text>
        </view>

        <!-- 选中的原始记忆证据书签区（置顶展示，点星轨立即可见） -->
        <view v-if="selectedEvidence.length" id="graph-evidence-card" class="evidence-drawer-card">
          <view class="evidence-head">
            <text class="evidence-head-title">来源记忆 · {{ selectedEvidenceTitle }}</text>
            <text class="evidence-close" @tap="clearEvidence">收起</text>
          </view>
          <view
            v-for="mem in selectedEvidence"
            :key="mem.id"
            class="evidence-memory-item" role="button" @tap="emit('open-memory', mem.id)"
            :class="`tone-${getMemoryTypeMeta(mem.memory_type).tone}`"
          >
            <view class="ev-meta">
              <text class="ev-type">{{ getMemoryTypeMeta(mem.memory_type).label }}</text>
              <text v-if="!mem.is_local" class="origin-chip">继承</text>
              <view class="ev-dots" :aria-label="`重要度 ${computeImportanceDots(mem.importance_score)} / 5`">
                <view
                  v-for="idx in 5"
                  :key="idx"
                  class="ev-dot"
                  :class="{ 'is-filled': idx <= computeImportanceDots(mem.importance_score) }"
                ></view>
              </view>
            </view>
            <text class="ev-content">{{ mem.content }}</text>
            <view class="records-head"><text class="record-meta">{{ recordDate(mem.created_at) }}</text><text class="link-text">查看手记 ›</text></view>
          </view>
        </view>

        <!-- 焦点实体详情与关系链卡 -->
        <view v-if="orbitLayout.focusEntity" id="graph-profile" class="focus-detail-card">
          <text class="record-meta">实体档案 · {{ orbitLayout.satellites.length + orbitLayout.hiddenNeighborCount }} 个关联实体</text>
          <view class="detail-head">
            <view class="detail-title-group">
              <view class="entity-seal" :class="`tone-${getEntityTypeMeta(orbitLayout.focusEntity.entity_type).tone}`">
                <text class="entity-seal-text">{{ getEntityTypeMeta(orbitLayout.focusEntity.entity_type).label }}</text>
              </view>
              <text class="detail-name">{{ orbitLayout.focusEntity.name }}</text>
              <text v-if="!orbitLayout.focusEntity.is_local" class="origin-chip">继承</text>
            </view>
            <view
              v-if="orbitLayout.focusEntity.memory_ids.length"
              class="evidence-trigger"
              :class="{ 'is-active': selectedEvidenceKey === `entity:${orbitLayout.focusEntity.key}` }"
              role="button"
              @tap="selectEvidence(`entity:${orbitLayout.focusEntity.key}`, orbitLayout.focusEntity.name, orbitLayout.focusEntity.memory_ids)"
            >
              <text class="evidence-trigger-text">来源 {{ orbitLayout.focusEntity.memory_ids.length }}</text>
            </view>
          </view>

          <view v-if="orbitLayout.focusEntity.aliases.length" class="alias-row">
            <text v-for="alias in orbitLayout.focusEntity.aliases" :key="alias" class="alias-chip">{{ alias }}</text>
          </view>

          <text v-if="orbitLayout.focusEntity.description" class="detail-desc">
            {{ orbitLayout.focusEntity.description }}
          </text>

          <view class="records-head">
            <text>关系记录 · {{ records.length }}</text>
            <text v-if="pair" class="link-text" @tap="pair = null">与{{ pair.name }} · 查看全部</text>
            <text v-else class="record-meta">按最近收录时间排列</text>
          </view>
          <view v-if="records.length" class="relation-list">
            <view
              v-for="record in records"
              :key="record.rel.id"
              class="relation-row"
              :class="{ 'is-active': selectedEvidenceKey === `rel:${record.rel.id}` }"
            >
              <view class="relation-main" @tap="focusOtherEnd(record.rel, orbitLayout.focusEntity.key)">
                <view class="relation-chain">
                  <text class="rel-entity">{{ record.rel.source_name }}</text>
                  <text class="rel-verb">── {{ record.rel.relation_label || record.rel.relation_type }} ──▸</text>
                  <text class="rel-entity is-target">{{ record.rel.target_name }}</text>
                  <text class="rel-temporal">
                    {{ relationPeriodText(record.rel) }}
                  </text>
                </view>
                <text v-if="record.latest" class="record-meta">最近收录于 {{ recordDate(record.latest) }}{{ record.rel.is_local ? '' : ' · 继承' }}</text>
                <text v-if="record.rel.description" class="rel-desc">{{ record.rel.description }}</text>
              </view>
              <view
                v-if="record.rel.memory_ids.length"
                class="rel-evidence-btn"
                role="button"
                aria-label="查看支撑这段关系的记忆"
                @tap.stop="selectEvidence(`rel:${record.rel.id}`, `${record.rel.source_name} → ${record.rel.target_name}`, record.rel.memory_ids)"
              >
                <text class="rel-evidence-text">溯源</text>
              </view>
            </view>
          </view>
          <text v-else class="detail-empty-rel">当前筛选下没有直接关系。</text>
        </view>
      </view>

      <MemoryGraphOverview v-else-if="viewMode === 'overview' && periodGraph"
        :entities="visibleEntities" :relations="periodGraph.relations" @focus="openInOrbit" />

      <!-- 视图 B：词条簿（实体百科卡片流） -->
      <view v-else class="lexicon-view">
        <view class="lexicon-search-row">
          <input
            v-model="lexiconQuery"
            class="lexicon-search-input"
            placeholder="检索实体名、别名或描述…"
            confirm-type="search"
          />
          <view v-if="lexiconQuery" class="lexicon-clear-btn" @tap="lexiconQuery = ''">
            <text class="lexicon-clear-text">×</text>
          </view>
        </view>

        <scroll-view scroll-x class="lexicon-filter-scroll" :show-scrollbar="false">
          <view class="lexicon-filter-row">
            <view
              v-for="opt in typeFilterOptions"
              :key="opt.key"
              class="lexicon-filter-pill"
              :class="{ 'is-active': typeFilter === opt.key }"
              @tap="typeFilter = opt.key"
            >
              <text class="lexicon-filter-text">{{ opt.label }}</text>
            </view>
          </view>
        </scroll-view>

        <view v-if="filteredEntities.length === 0" class="graph-empty-state is-compact">
          <text class="graph-empty-title">没有匹配的词条</text>
          <text class="graph-empty-text">换个关键词或切换类型筛选试试。</text>
        </view>

        <view v-for="entity in filteredEntities" :key="entity.key" class="lexicon-card">
          <view class="lexicon-card-head">
            <view class="detail-title-group">
              <view class="entity-seal" :class="`tone-${getEntityTypeMeta(entity.entity_type).tone}`">
                <text class="entity-seal-text">{{ getEntityTypeMeta(entity.entity_type).label }}</text>
              </view>
              <text class="detail-name">{{ entity.name }}</text>
              <text v-if="!entity.is_local" class="origin-chip">继承</text>
            </view>
            <view class="jump-orbit-btn" @tap="openInOrbit(entity.key)">
              <text class="jump-orbit-text">星轨 ›</text>
            </view>
          </view>

          <view v-if="entity.aliases.length" class="alias-row">
            <text v-for="alias in entity.aliases" :key="alias" class="alias-chip">{{ alias }}</text>
          </view>

          <text v-if="entity.description" class="detail-desc">{{ entity.description }}</text>

          <view v-if="entityRelations(entity.key).length" class="lexicon-relations">
            <view
              v-for="rel in entityRelations(entity.key).slice(0, 4)"
              :key="rel.id"
              class="lexicon-rel-line"
            >
              <text class="rel-entity">{{ rel.source_name }}</text>
              <text class="rel-verb">── {{ rel.relation_label || rel.relation_type }} ──▸</text>
              <text class="rel-entity is-target">{{ rel.target_name }}</text>
              <text v-if="getTemporalStatusLabel(rel.temporal_status)" class="rel-temporal">
                {{ getTemporalStatusLabel(rel.temporal_status) }}
              </text>
            </view>
            <view
              v-if="entityRelations(entity.key).length > 4"
              class="lexicon-more-rel"
              role="button"
              @tap="openInOrbit(entity.key)"
            >
              <text class="lexicon-more-rel-text">
                还有 {{ entityRelations(entity.key).length - 4 }} 条关系，在星轨中查看 ›
              </text>
            </view>
          </view>

          <view v-if="entity.memory_ids.length" class="lexicon-card-footer">
            <view
              class="evidence-trigger"
              :class="{ 'is-active': expandedLexiconKey === entity.key }"
              @tap="expandedLexiconKey = expandedLexiconKey === entity.key ? null : entity.key"
            >
              <text class="evidence-trigger-text">
                {{ expandedLexiconKey === entity.key ? "收起来源记忆" : `来源记忆 · ${entity.memory_ids.length}` }}
              </text>
            </view>
          </view>

          <view v-if="expandedLexiconKey === entity.key" class="lexicon-evidence-list">
            <view
              v-for="mem in resolveEvidenceMemories(graph, entity.memory_ids)"
              :key="mem.id"
              class="evidence-memory-item" role="button" @tap="emit('open-memory', mem.id)"
              :class="`tone-${getMemoryTypeMeta(mem.memory_type).tone}`"
            >
              <view class="ev-meta">
                <text class="ev-type">{{ getMemoryTypeMeta(mem.memory_type).label }}</text>
                <text v-if="!mem.is_local" class="origin-chip">继承</text>
                <view class="ev-dots">
                  <view
                    v-for="idx in 5"
                    :key="idx"
                    class="ev-dot"
                    :class="{ 'is-filled': idx <= computeImportanceDots(mem.importance_score) }"
                  ></view>
                </view>
              </view>
              <text class="ev-content">{{ mem.content }}</text>
            <view class="records-head"><text class="record-meta">{{ recordDate(mem.created_at) }}</text><text class="link-text">查看手记 ›</text></view>
            </view>
          </view>
        </view>
      </view>
    </scroll-view>
  </view>
</template>

<script setup lang="ts">
import MemoryGraphOverview from "./MemoryGraphOverview.vue";
import { computed, nextTick, onScopeDispose, ref, watch } from "vue";
import { getSessionKnowledgeGraph } from "@/api/memories";
import type { KnowledgeGraphRelation, SessionKnowledgeGraphResponse } from "@/types/memories";
import {
  filterGraphPeriod, recordDate, relationshipRecords, relationPeriodText, type GraphPeriod,
  buildFocusOrbitLayout,
  computeImportanceDots,
  filterLexiconEntities,
  graphRefreshLookup,
  getEntityTypeMeta,
  getMemoryTypeMeta,
  getTemporalStatusLabel,
  resolveEvidenceMemories,
} from "@/utils/memoryGraphView";

const props = withDefaults(
  defineProps<{
    sessionId: number | null;
    refreshToken?: number;
    jump?: { key: string; sequence: number } | null;
  }>(),
  { refreshToken: 0 }
);

const emit = defineEmits<{
  (e: "loaded", graph: SessionKnowledgeGraphResponse): void;
  (e: "failed"): void;
  (e: "open-memory", id: number): void;
}>();
const periods: Array<{ key: GraphPeriod; label: string }> = [
  { key: "all", label: "全部" }, { key: "current", label: "当前" },
  { key: "historical", label: "过去" }, { key: "planned", label: "计划" },
  { key: "unknown", label: "未明" },
];
const period = ref<GraphPeriod>("all");
const pair = ref<{ key: string; name: string } | null>(null);
const viewMode = ref<"orbit" | "lexicon" | "overview">("orbit");
const graph = ref<SessionKnowledgeGraphResponse | null>(null);
const isLoading = ref(false);
const loadError = ref("");
const focusKey = ref<string | null>(null);
const trail = ref<Array<{ key: string; name: string }>>([]);

const selectedEvidenceKey = ref<string | null>(null);
const selectedEvidenceTitle = ref("");
const selectedEvidenceIds = ref<number[]>([]);
const scrollIntoViewId = ref("");

const lexiconQuery = ref("");
const typeFilter = ref("all");
const expandedLexiconKey = ref<string | null>(null);

const typeFilterOptions = [
  { key: "all", label: "全部" },
  { key: "person", label: "人物" },
  { key: "location", label: "地点" },
  { key: "object", label: "物品" },
  { key: "event", label: "事件" },
  { key: "organization", label: "组织" },
  { key: "concept", label: "概念" },
];

const periodGraph = computed(() => graph.value && filterGraphPeriod(graph.value, period.value));
const visibleEntities = computed(() => periodGraph.value?.entities.filter(
  entity => period.value === "all" || entity.degree > 0
) || []);
const orbitLayout = computed(() => buildFocusOrbitLayout(periodGraph.value, focusKey.value, 6));
const records = computed(() => {
  const key = orbitLayout.value.focusEntity?.key;
  if (!periodGraph.value || !key) return [];
  const other = pair.value?.key;
  return relationshipRecords(periodGraph.value, key).filter(({ rel }) =>
    !other || rel.source_key === other || rel.target_key === other);
});
const filteredEntities = computed(() =>
  filterLexiconEntities(visibleEntities.value, typeFilter.value, lexiconQuery.value)
);
const selectedEvidence = computed(() =>
  resolveEvidenceMemories(graph.value, selectedEvidenceIds.value)
);

const relationsByEntityKey = computed(() => {
  const map = new Map<string, KnowledgeGraphRelation[]>();
  for (const rel of periodGraph.value?.relations || []) {
    const sourceList = map.get(rel.source_key);
    if (sourceList) sourceList.push(rel);
    else map.set(rel.source_key, [rel]);
    if (rel.target_key !== rel.source_key) {
      const targetList = map.get(rel.target_key);
      if (targetList) targetList.push(rel);
      else map.set(rel.target_key, [rel]);
    }
  }
  return map;
});

const entityRelations = (entityKey: string): KnowledgeGraphRelation[] =>
  relationsByEntityKey.value.get(entityKey) || [];

const clearEvidence = () => {
  selectedEvidenceKey.value = null;
  selectedEvidenceTitle.value = "";
  selectedEvidenceIds.value = [];
  scrollIntoViewId.value = "";
};

const selectEvidence = async (
  key: string,
  title: string,
  memoryIds: number[]
) => {
  if (!memoryIds.length) return;
  if (selectedEvidenceKey.value === key) {
    clearEvidence();
    return;
  }
  selectedEvidenceKey.value = key;
  selectedEvidenceTitle.value = title;
  selectedEvidenceIds.value = memoryIds;
  await scrollToAnchor("graph-evidence-card");
};

const syncInitialTrail = (nextKey: string | null) => {
  if (!graph.value || !nextKey) {
    trail.value = [];
    return;
  }
  const target = graph.value.entities.find((item) => item.key === nextKey);
  trail.value = target ? [{ key: target.key, name: target.name }] : [];
};

const focusNode = (key: string) => {
  if (!graph.value) return;
  const target = graph.value.entities.find((item) => item.key === key);
  if (!target) return;
  clearEvidence();
  pair.value = null;
  void scrollToAnchor("graph-top");
  focusKey.value = key;
  const existingIndex = trail.value.findIndex((item) => item.key === key);
  if (existingIndex >= 0) {
    trail.value = trail.value.slice(0, existingIndex + 1);
  } else {
    trail.value = [...trail.value.slice(-5), { key: target.key, name: target.name }];
  }
};

const jumpToTrail = (index: number) => {
  const target = trail.value[index];
  if (!target) return;
  clearEvidence();
  pair.value = null;
  focusKey.value = target.key;
  trail.value = trail.value.slice(0, index + 1);
};

const focusOtherEnd = (rel: KnowledgeGraphRelation, currentKey: string) => {
  const otherKey = rel.source_key === currentKey ? rel.target_key : rel.source_key;
  if (otherKey && otherKey !== currentKey) {
    focusNode(otherKey);
  }
};

const openInOrbit = (key: string) => {
  focusNode(key);
  viewMode.value = "orbit";
};

async function scrollToAnchor(id: string) {
  scrollIntoViewId.value = "";
  await nextTick();
  scrollIntoViewId.value = id;
}

function showProfile(entity: { key: string; name: string } | null) {
  clearEvidence();
  pair.value = entity;
  void scrollToAnchor("graph-profile");
}

watch(period, () => {
  clearEvidence();
  expandedLexiconKey.value = null;
});
watch(viewMode, () => void scrollToAnchor("graph-top"));
watch(() => props.jump?.sequence, () => {
  if (!props.jump) return;
  period.value = "all";
  openInOrbit(props.jump.key);
});

let requestVersion = 0;
onScopeDispose(() => { requestVersion++; });
async function loadGraph() {
  if (props.sessionId === null) {
    graph.value = null;
    loadError.value = "";
    return;
  }
  const version = ++requestVersion;
  const targetSessionId = props.sessionId;
  isLoading.value = true;
  loadError.value = "";
  try {
    const res = await getSessionKnowledgeGraph(targetSessionId);
    if (version !== requestVersion || props.sessionId !== targetSessionId) return;
    if (res.session_id !== targetSessionId) throw new Error("图谱与当前故事不匹配，请重新加载。");
    const lookup = graphRefreshLookup(graph.value, res);
    const focus = lookup(focusKey.value);
    const refreshedTrail = new Map<string, string>();
    for (const item of trail.value) {
      const target = lookup(item.key);
      if (!target) continue;
      refreshedTrail.delete(target.key);
      refreshedTrail.set(target.key, target.name);
    }
    expandedLexiconKey.value = lookup(expandedLexiconKey.value)?.key ?? null;
    graph.value = res;
    clearEvidence();
    pair.value = null;
    trail.value = Array.from(refreshedTrail, ([key, name]) => ({ key, name }));
    focusKey.value = focus?.key ?? res.default_focus_key ?? res.entities[0]?.key ?? null;
    if (!focus) syncInitialTrail(focusKey.value);
    emit("loaded", res);
  } catch (cause) {
    if (version !== requestVersion || props.sessionId !== targetSessionId) return;
    graph.value = null;
    emit("failed");
    loadError.value = cause instanceof Error ? cause.message : "请稍后重试。";
  } finally {
    if (version === requestVersion) isLoading.value = false;
  }
}

watch(
  () => [props.sessionId, props.refreshToken] as const,
  ([nextSession], prev) => {
    if (nextSession !== prev?.[0]) {
      graph.value = null;
      period.value = "all";
      pair.value = null;
      focusKey.value = null;
      trail.value = [];
      clearEvidence();
      expandedLexiconKey.value = null;
      lexiconQuery.value = "";
      typeFilter.value = "all";
    }
    void loadGraph();
  },
  { immediate: true }
);
</script>

<style scoped>
.graph-panel {
  flex: 1;
  min-height: 0;
  height: 0;
  display: flex;
  flex-direction: column;
}

.tone-pine { --seal-color: var(--app-tone-pine, #3f7e6d); --seal-soft: var(--app-tone-pine-soft, rgba(112, 174, 155, 0.14)); }
.tone-plum { --seal-color: var(--app-tone-plum, #9c5b6d); --seal-soft: var(--app-tone-plum-soft, rgba(156, 91, 109, 0.13)); }
.tone-amber { --seal-color: var(--app-tone-amber, #a16f37); --seal-soft: var(--app-tone-amber-soft, rgba(186, 134, 78, 0.14)); }
.tone-mist { --seal-color: var(--app-tone-mist, #4a6f9c); --seal-soft: var(--app-tone-mist-soft, rgba(104, 148, 200, 0.14)); }
.tone-slate { --seal-color: var(--app-tone-slate, #64716b); --seal-soft: var(--app-tone-slate-soft, rgba(100, 113, 107, 0.12)); }

.graph-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
  padding: 14rpx 28rpx 12rpx;
  flex-shrink: 0;
}

.graph-mode-switch {
  display: inline-flex;
  align-items: center;
  padding: 4rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.graph-mode-item {
  height: 46rpx;
  padding: 0 20rpx;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999rpx;
  transition: background-color 0.18s ease, color 0.18s ease;
}

.graph-mode-item.is-active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  box-shadow: var(--app-shadow-soft, 0 4rpx 12rpx rgba(45, 72, 62, 0.06));
}

.graph-mode-text {
  font-size: 22rpx;
  font-weight: 550;
  color: var(--app-color-text-secondary, #64716b);
}

.graph-mode-item.is-active .graph-mode-text {
  color: var(--app-color-primary-strong, #427a6a);
  font-weight: 650;
}

.graph-toolbar-right {
  display: flex;
  align-items: center;
  gap: 12rpx;
}

.graph-stats-text {
  font-size: 21rpx;
  color: var(--app-color-text-muted, #68766f);
  white-space: nowrap;
}

.graph-refresh-btn {
  width: 48rpx;
  height: 48rpx;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.graph-refresh-btn.is-loading .graph-refresh-icon {
  animation: graphSpin 0.9s linear infinite;
}

.graph-refresh-icon {
  width: 24rpx;
  height: 24rpx;
  filter: var(--app-icon-filter, none);
  opacity: 0.72;
}

@keyframes graphSpin {
  to { transform: rotate(360deg); }
}

.graph-scroll {
  flex: 1;
  min-height: 0;
  height: 0;
}

.orbit-view,
.lexicon-view {
  padding: 4rpx 28rpx calc(36rpx + env(safe-area-inset-bottom));
  display: flex;
  flex-direction: column;
  gap: 20rpx;
}

/* 面包屑探索路径 */
.trail-scroll {
  width: 100%;
  flex-shrink: 0;
}

.trail-row {
  display: inline-flex;
  align-items: center;
  gap: 8rpx;
  padding: 4rpx 0;
}

.trail-step {
  display: inline-flex;
  align-items: center;
  gap: 8rpx;
}

.trail-name {
  font-size: 22rpx;
  color: var(--app-color-text-muted, #68766f);
  white-space: nowrap;
}

.trail-name.is-current {
  color: var(--app-color-primary-strong, #427a6a);
  font-weight: 650;
}

.trail-sep {
  font-size: 22rpx;
  color: var(--app-color-text-muted, #68766f);
  opacity: 0.6;
}

/* 星轨画布 */
.orbit-stage-wrap {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12rpx;
  padding: 18rpx 12rpx 16rpx;
  border-radius: 28rpx;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  box-shadow: var(--app-shadow-soft, 0 10rpx 28rpx rgba(45, 72, 62, 0.06));
  overflow: hidden;
}

.orbit-stage {
  position: relative;
  width: 640rpx;
  height: 560rpx;
  flex-shrink: 0;
}

.orbit-ring {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  border-radius: 50%;
  border: 1px dashed var(--app-color-border-strong, rgba(38, 51, 46, 0.18));
  pointer-events: none;
}

.orbit-ring.is-outer {
  width: 428rpx;
  height: 404rpx;
  opacity: 0.9;
}

.orbit-ring.is-inner {
  width: 244rpx;
  height: 228rpx;
  opacity: 0.65;
}

.orbit-core-glow {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 210rpx;
  height: 210rpx;
  transform: translate(-50%, -50%);
  border-radius: 50%;
  background: radial-gradient(circle, var(--app-color-primary-soft, rgba(112, 174, 155, 0.16)) 0%, transparent 72%);
  pointer-events: none;
}

.orbit-edge-line {
  position: absolute;
  height: 2rpx;
  transform-origin: 0 50%;
  background-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.18));
  pointer-events: none;
}

.orbit-edge-line::after {
  content: "";
  position: absolute;
  left: 73%;
  top: -6rpx;
  border-left: 12rpx solid var(--app-color-primary-strong, #427a6a);
  border-block: 7rpx solid transparent;
}
.orbit-edge-line.incoming::after { transform: rotate(180deg); }
.period-row, .records-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8rpx;
  font-size: 24rpx;
  color: var(--app-color-text-secondary, #64716b);
}
.records-head { margin-top: 16rpx; flex-wrap: wrap; }
.period-row { padding: 0 20rpx 12rpx; }
.period-btn { flex: 1; text-align: center; padding: 12rpx 0; border-radius: 16rpx; }
.period-btn.is-active { background: var(--app-color-primary-soft, #e4f2ec); font-weight: 600; }
.link-text, .period-btn.is-active { color: var(--app-color-primary-strong, #427a6a); }
.record-meta { color: var(--app-color-text-muted, #68766f); font-size: 21rpx; }
.orbit-edge-badge {
  position: absolute;
  transform: translate(-50%, -50%);
  padding: 2rpx 10rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.12));
  z-index: 5;
}

.orbit-edge-text {
  font-size: 17rpx;
  font-weight: 560;
  color: var(--app-color-text-secondary, #64716b);
  white-space: nowrap;
  line-height: 1.3;
}

.orbit-node {
  position: absolute;
  transform: translate(-50%, -50%);
  display: inline-flex;
  align-items: center;
  gap: 7rpx;
  max-width: 172rpx;
  padding: 10rpx 16rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--seal-soft, var(--app-color-border-strong));
  box-shadow: var(--app-shadow-soft, 0 8rpx 22rpx rgba(45, 72, 62, 0.08));
  z-index: 3;
  transition: transform 0.18s cubic-bezier(0.16, 1, 0.3, 1);
}

.orbit-node:active {
  transform: translate(-50%, -50%) scale(0.94);
}

.node-dot {
  width: 10rpx;
  height: 10rpx;
  border-radius: 50%;
  flex-shrink: 0;
  background-color: var(--seal-color, var(--app-color-primary));
}

.node-name {
  font-size: 22rpx;
  font-weight: 600;
  color: var(--app-color-text-primary, #26332e);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.node-degree {
  font-size: 17rpx;
  font-weight: 650;
  min-width: 24rpx;
  height: 24rpx;
  padding: 0 5rpx;
  border-radius: 12rpx;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background-color: var(--seal-soft, var(--app-color-primary-soft));
  color: var(--seal-color, var(--app-color-primary-strong));
}

.orbit-center-node {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  min-width: 128rpx;
  max-width: 184rpx;
  padding: 12rpx 22rpx;
  border-radius: 999rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4rpx;
  background-color: var(--app-color-surface, #ffffff);
  border: 2rpx solid var(--seal-color, var(--app-color-primary));
  box-shadow: 0 0 0 8rpx var(--seal-soft, var(--app-color-primary-soft)), var(--app-shadow-soft, 0 10rpx 28rpx rgba(45, 72, 62, 0.12));
  z-index: 4;
  transition: transform 0.2s cubic-bezier(0.16, 1, 0.3, 1);
}

.orbit-center-node:active {
  transform: translate(-50%, -50%) scale(0.96);
}

.orbit-center-node.is-selected {
  background-color: var(--seal-soft, var(--app-color-primary-soft));
}

.center-type-badge {
  font-size: 17rpx;
  font-weight: 650;
  letter-spacing: 0.06em;
  color: var(--seal-color, var(--app-color-primary-strong));
}

.center-node-name {
  font-size: 26rpx;
  font-weight: 700;
  color: var(--app-color-text-primary, #26332e);
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 168rpx;
}

.orbit-gesture-hint {
  font-size: 21rpx;
  color: var(--app-color-text-muted, #68766f);
}

.orbit-more-hint {
  padding: 6rpx 18rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.12));
}

.orbit-more-text {
  font-size: 21rpx;
  font-weight: 600;
  color: var(--app-color-primary-strong, #427a6a);
}

/* 焦点详情卡与词条卡 */
.focus-detail-card,
.lexicon-card,
.evidence-drawer-card {
  padding: 24rpx 26rpx;
  border-radius: 24rpx;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  box-shadow: var(--app-shadow-soft, 0 8rpx 24rpx rgba(45, 72, 62, 0.05));
  display: flex;
  flex-direction: column;
  gap: 14rpx;
}

.detail-head,
.lexicon-card-head,
.evidence-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.detail-title-group {
  display: flex;
  align-items: center;
  gap: 10rpx;
  min-width: 0;
  flex-wrap: wrap;
}

.entity-seal {
  padding: 4rpx 12rpx;
  border-radius: 8rpx;
  background-color: var(--seal-soft, var(--app-color-primary-soft));
}

.entity-seal-text {
  font-size: 19rpx;
  font-weight: 650;
  color: var(--seal-color, var(--app-color-primary-strong));
}

.detail-name {
  font-size: 28rpx;
  font-weight: 700;
  color: var(--app-color-text-primary, #26332e);
}

.origin-chip {
  font-size: 18rpx;
  font-weight: 600;
  padding: 3rpx 10rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  color: var(--app-color-text-secondary, #64716b);
}

.alias-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8rpx;
}

.alias-chip {
  font-size: 20rpx;
  padding: 3rpx 12rpx;
  border-radius: 999rpx;
  border: 1px dashed var(--app-color-border-strong, rgba(38, 51, 46, 0.16));
  color: var(--app-color-text-secondary, #64716b);
}

.detail-desc {
  font-size: 24rpx;
  line-height: 1.62;
  color: var(--app-color-text-secondary, #64716b);
}

.evidence-trigger,
.jump-orbit-btn {
  flex-shrink: 0;
  padding: 6rpx 16rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.evidence-trigger.is-active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  border-color: var(--app-color-primary, #70ae9b);
}

.evidence-trigger-text,
.jump-orbit-text {
  font-size: 21rpx;
  font-weight: 600;
  color: var(--app-color-primary-strong, #427a6a);
}

/* 关系链条 */
.relation-list,
.lexicon-relations {
  display: flex;
  flex-direction: column;
  gap: 10rpx;
  padding-top: 8rpx;
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.relation-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12rpx;
  padding: 12rpx 14rpx;
  border-radius: 14rpx;
  background-color: var(--app-color-background, #f7f9f7);
  border: 1px solid transparent;
}

.relation-row.is-active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.12));
  border-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
}

.relation-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6rpx;
}

.relation-chain,
.lexicon-rel-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8rpx;
}

.rel-entity {
  font-size: 23rpx;
  font-weight: 600;
  color: var(--app-color-text-primary, #26332e);
}

.rel-entity.is-target {
  color: var(--app-color-primary-strong, #427a6a);
}

.rel-verb {
  font-size: 21rpx;
  color: var(--app-color-text-muted, #68766f);
}

.rel-temporal {
  font-size: 18rpx;
  padding: 2rpx 8rpx;
  border-radius: 6rpx;
  background-color: var(--app-tone-amber-soft, rgba(186, 134, 78, 0.14));
  color: var(--app-tone-amber, #a16f37);
}

.rel-desc {
  font-size: 22rpx;
  line-height: 1.5;
  color: var(--app-color-text-secondary, #64716b);
}

.rel-evidence-btn {
  flex-shrink: 0;
  padding: 6rpx 14rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.1));
}

.rel-evidence-text {
  font-size: 20rpx;
  font-weight: 600;
  color: var(--app-color-primary-strong, #427a6a);
}

.detail-empty-rel {
  font-size: 22rpx;
  color: var(--app-color-text-muted, #68766f);
}

/* 来源记忆证据书签 */
.evidence-drawer-card {
  border-left: 5rpx solid var(--app-color-primary, #70ae9b);
}

.evidence-head-title {
  font-size: 24rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #26332e);
}

.evidence-close {
  font-size: 22rpx;
  color: var(--app-color-text-secondary, #64716b);
  padding: 4rpx 8rpx;
}

.lexicon-evidence-list {
  display: flex;
  flex-direction: column;
  gap: 10rpx;
}

.evidence-memory-item {
  padding: 14rpx 18rpx;
  border-radius: 14rpx;
  background-color: var(--app-color-background, #f7f9f7);
  border-left: 4rpx solid var(--seal-color, var(--app-color-primary));
  display: flex;
  flex-direction: column;
  gap: 8rpx;
}

.ev-meta {
  display: flex;
  align-items: center;
  gap: 8rpx;
}

.ev-type {
  font-size: 19rpx;
  font-weight: 650;
  color: var(--seal-color, var(--app-color-primary-strong));
}

.ev-dots {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 5rpx;
}

.ev-dot {
  width: 8rpx;
  height: 8rpx;
  border-radius: 50%;
  background-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.16));
}

.ev-dot.is-filled {
  background-color: var(--seal-color, var(--app-color-primary));
}

.ev-content {
  font-size: 24rpx;
  line-height: 1.62;
  color: var(--app-color-text-primary, #26332e);
}

/* 词条簿搜索与筛选 */
.lexicon-search-row {
  position: relative;
  display: flex;
  align-items: center;
}

.lexicon-search-input {
  width: 100%;
  height: 68rpx;
  padding: 0 64rpx 0 24rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  font-size: 25rpx;
  color: var(--app-color-text-primary, #26332e);
  box-sizing: border-box;
}

.lexicon-clear-btn {
  position: absolute;
  right: 14rpx;
  width: 44rpx;
  height: 44rpx;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--app-color-surface-muted, #f1f5f3);
}

.lexicon-clear-text {
  font-size: 26rpx;
  color: var(--app-color-text-secondary, #64716b);
  line-height: 1;
}

.lexicon-filter-scroll {
  width: 100%;
}

.lexicon-filter-row {
  display: inline-flex;
  align-items: center;
  gap: 10rpx;
}

.lexicon-filter-pill {
  height: 48rpx;
  padding: 0 20rpx;
  border-radius: 999rpx;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.lexicon-filter-pill.is-active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  border-color: var(--app-color-primary, #70ae9b);
}

.lexicon-filter-text {
  font-size: 22rpx;
  font-weight: 560;
  color: var(--app-color-text-secondary, #64716b);
  white-space: nowrap;
}

.lexicon-filter-pill.is-active .lexicon-filter-text {
  color: var(--app-color-primary-strong, #427a6a);
  font-weight: 650;
}

.lexicon-card-footer {
  display: flex;
  justify-content: flex-end;
}

.lexicon-more-rel {
  padding: 4rpx 0;
}

.lexicon-more-rel-text {
  font-size: 21rpx;
  font-weight: 560;
  color: var(--app-color-primary-strong, #427a6a);
}

/* 空态与骨架 */
.graph-empty-state {
  padding: 100rpx 44rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 14rpx;
}

.graph-empty-state.is-compact {
  padding: 64rpx 32rpx;
}

.graph-empty-icon {
  width: 72rpx;
  height: 72rpx;
  opacity: 0.22;
  filter: var(--app-icon-filter, none);
}

.graph-empty-title {
  font-size: 28rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #26332e);
}

.graph-empty-text {
  max-width: 480rpx;
  font-size: 23rpx;
  line-height: 1.6;
  color: var(--app-color-text-secondary, #64716b);
}

.graph-empty-action {
  margin-top: 8rpx;
  padding: 12rpx 28rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.graph-empty-action-text {
  font-size: 24rpx;
  font-weight: 600;
  color: var(--app-color-primary-strong, #427a6a);
}

.graph-skeleton {
  padding: 16rpx 28rpx;
  display: flex;
  flex-direction: column;
  gap: 20rpx;
}

.graph-skeleton-orbit {
  height: 460rpx;
  border-radius: 28rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
}

.graph-skeleton-card {
  padding: 24rpx;
  border-radius: 24rpx;
  background-color: var(--app-color-surface, #ffffff);
  display: flex;
  flex-direction: column;
  gap: 14rpx;
}

.graph-sk-line {
  height: 24rpx;
  border-radius: 8rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
}

.graph-sk-line.is-short {
  width: 62%;
}

@media (prefers-reduced-motion: reduce) {
  .orbit-node,
  .orbit-center-node,
  .graph-mode-item,
  .graph-refresh-btn.is-loading .graph-refresh-icon {
    transition: none;
    animation: none;
  }
}
</style>
