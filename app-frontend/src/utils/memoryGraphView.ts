/**
 * 移动端记忆手记与焦点星轨知识图谱的纯视图转换与布局工具。
 * 保持无 Vue/uni 运行时依赖，供组件和离线单测复用。
 */

import type {
  KnowledgeGraphEntity,
  KnowledgeGraphEvidenceMemory,
  KnowledgeGraphRelation,
  SessionKnowledgeGraphResponse,
} from "../types/memories";

export type MemoryToneKey = "pine" | "plum" | "amber" | "mist" | "slate";

/** 在同一故事刷新后重新定位已打开的档案。旧服务按原来的名称键兼容。 */
export function graphRefreshLookup(
  previous: SessionKnowledgeGraphResponse | null,
  next: SessionKnowledgeGraphResponse
) {
  const byKey = new Map(next.entities.map(entity => [entity.key, entity]));
  const byId = new Map<number, KnowledgeGraphEntity>();
  for (const entity of next.entities) {
    if (entity.entity_id == null) continue;
    byId.set(entity.entity_id, entity);
    for (const id of entity.merged_entity_ids ?? []) byId.set(id, entity);
  }
  return (key: string | null) => {
    if (!key || !previous || previous.session_id !== next.session_id) return undefined;
    const id = previous.entities.find(entity => entity.key === key)?.entity_id;
    return id != null && byId.size ? byId.get(id) : byKey.get(key);
  };
}

export interface MemoryTypeMeta {
  label: string;
  tone: MemoryToneKey;
}

export interface EntityTypeMeta {
  key: string;
  label: string;
  tone: MemoryToneKey;
}

export interface OrbitSatelliteNode {
  entity: KnowledgeGraphEntity;
  x: number;
  y: number;
  lineLength: number;
  angleDeg: number;
  labelX: number;
  labelY: number;
  relationLabel: string;
  incoming: boolean;
  relationCount: number;
  maxImportance: number;
  memoryIds: number[];
}

export interface FocusOrbitLayout {
  canvasWidth: number;
  canvasHeight: number;
  centerX: number;
  centerY: number;
  focusEntity: KnowledgeGraphEntity | null;
  satellites: OrbitSatelliteNode[];
  hiddenNeighborCount: number;
  connectedRelations: KnowledgeGraphRelation[];
}

const MEMORY_TYPE_META: Record<string, MemoryTypeMeta> = {
  fact: { label: "事实", tone: "pine" },
  summary: { label: "摘要", tone: "pine" },
  event: { label: "经历", tone: "amber" },
  emotion: { label: "情绪", tone: "plum" },
  relationship: { label: "关系", tone: "plum" },
  preference: { label: "偏好", tone: "mist" },
  personality: { label: "性格", tone: "mist" },
};

export function getMemoryTypeMeta(type: string): MemoryTypeMeta {
  const key = (type || "").trim().toLowerCase();
  return MEMORY_TYPE_META[key] || { label: "其他", tone: "slate" };
}

export function computeImportanceDots(score: number): number {
  const safe = Number.isFinite(score) ? Math.max(0, Math.min(1, score)) : 0.5;
  return Math.max(1, Math.min(5, Math.round(safe * 5)));
}

export function getEntityTypeMeta(type: string): EntityTypeMeta {
  const raw = (type || "").trim().toLowerCase();
  if (raw === "person" || raw === "character" || raw === "user" || raw === "role") {
    return { key: "person", label: "人物", tone: "plum" };
  }
  if (raw === "location" || raw === "place" || raw === "scene") {
    return { key: "location", label: "地点", tone: "pine" };
  }
  if (raw === "item" || raw === "object" || raw === "artifact" || raw === "prop") {
    return { key: "object", label: "物品", tone: "amber" };
  }
  if (raw === "event" || raw === "memory" || raw === "incident") {
    return { key: "event", label: "事件", tone: "mist" };
  }
  if (raw === "organization" || raw === "group" || raw === "faction") {
    return { key: "organization", label: "组织", tone: "slate" };
  }
  return { key: "concept", label: "概念", tone: "slate" };
}

export function getTemporalStatusLabel(status?: string | null): string {
  if (status === "planned") return "计划中";
  if (status === "historical") return "过去";
  return "";
}

export function resolveOrbitFocusEntity(
  graph: SessionKnowledgeGraphResponse | null | undefined,
  focusKey: string | null | undefined
): KnowledgeGraphEntity | null {
  if (!graph || !graph.entities.length) return null;
  const byKey = new Map(graph.entities.map((item) => [item.key, item]));
  if (focusKey && byKey.has(focusKey)) return byKey.get(focusKey)!;
  if (graph.default_focus_key && byKey.has(graph.default_focus_key)) {
    return byKey.get(graph.default_focus_key)!;
  }
  return graph.entities[0];
}

export function buildFocusOrbitLayout(
  graph: SessionKnowledgeGraphResponse | null | undefined,
  focusKey: string | null,
  maxSatellites = 6
): FocusOrbitLayout {
  const canvasWidth = 640;
  const canvasHeight = 560;
  const centerX = canvasWidth / 2;
  const centerY = canvasHeight / 2;

  const focusEntity = resolveOrbitFocusEntity(graph, focusKey);
  if (!graph || !focusEntity) {
    return {
      canvasWidth,
      canvasHeight,
      centerX,
      centerY,
      focusEntity: null,
      satellites: [],
      hiddenNeighborCount: 0,
      connectedRelations: [],
    };
  }

  const entityByKey = new Map(graph.entities.map((item) => [item.key, item]));
  const connectedRelations = graph.relations.filter(
    (rel) => rel.source_key === focusEntity.key || rel.target_key === focusEntity.key
  );

  const neighborMap = new Map<
    string,
    { entity: KnowledgeGraphEntity; relations: KnowledgeGraphRelation[]; maxImportance: number; memoryIds: number[] }
  >();
  for (const rel of connectedRelations) {
    const neighborKey = rel.source_key === focusEntity.key ? rel.target_key : rel.source_key;
    if (neighborKey === focusEntity.key) continue;
    const neighbor = entityByKey.get(neighborKey);
    if (!neighbor) continue;
    let bucket = neighborMap.get(neighborKey);
    if (!bucket) {
      bucket = { entity: neighbor, relations: [], maxImportance: 0, memoryIds: [] };
      neighborMap.set(neighborKey, bucket);
    }
    bucket.relations.push(rel);
    if (rel.importance > bucket.maxImportance) bucket.maxImportance = rel.importance;
    for (const mid of rel.memory_ids) {
      if (!bucket.memoryIds.includes(mid)) bucket.memoryIds.push(mid);
    }
  }

  const sortedNeighbors = Array.from(neighborMap.values()).sort((a, b) => {
    if (b.maxImportance !== a.maxImportance) return b.maxImportance - a.maxImportance;
    if (b.entity.degree !== a.entity.degree) return b.entity.degree - a.entity.degree;
    return a.entity.name.localeCompare(b.entity.name, "zh-Hans-CN");
  });

  const cap = Math.max(0, maxSatellites);
  const visible = sortedNeighbors.slice(0, cap);
  const hiddenNeighborCount = Math.max(0, sortedNeighbors.length - visible.length);

  const rx = 242;
  const ry = 216;
  const total = visible.length;
  const satellites: OrbitSatelliteNode[] = visible.map((bucket, index) => {
    const angleRad = total === 1
      ? -Math.PI / 2
      : -Math.PI / 2 + (index * Math.PI * 2) / total;
    const dx = Math.cos(angleRad) * rx;
    const dy = Math.sin(angleRad) * ry;
    const x = Math.round(centerX + dx);
    const y = Math.round(centerY + dy);
    const lineLength = Math.round(Math.hypot(dx, dy));
    const angleDeg = Math.round(((Math.atan2(dy, dx) * 180) / Math.PI) * 10) / 10;
    const labelX = Math.round(centerX + dx * 0.51);
    const labelY = Math.round(centerY + dy * 0.51);
    const primaryRel = [...bucket.relations].sort((a, b) =>
      Number(b.temporal_status === "current") - Number(a.temporal_status === "current")
      || b.importance - a.importance)[0];
    const rawLabel = (primaryRel?.relation_label?.trim() || primaryRel?.relation_type || "关联").trim();
    const relationLabel = rawLabel.length > 5 ? `${rawLabel.slice(0, 4)}…` : rawLabel;

    return {
      entity: bucket.entity,
      x,
      y,
      lineLength,
      angleDeg,
      labelX,
      labelY,
      relationLabel,
      incoming: primaryRel.target_key === focusEntity.key,
      relationCount: bucket.relations.length,
      maxImportance: bucket.maxImportance,
      memoryIds: bucket.memoryIds,
    };
  });

  return {
    canvasWidth,
    canvasHeight,
    centerX,
    centerY,
    focusEntity,
    satellites,
    hiddenNeighborCount,
    connectedRelations,
  };
}

export function filterLexiconEntities(
  entities: ReadonlyArray<KnowledgeGraphEntity>,
  typeFilter: string,
  query: string
): KnowledgeGraphEntity[] {
  const normalizedType = (typeFilter || "all").trim().toLowerCase();
  const keyword = (query || "").trim().toLowerCase();
  return entities.filter((entity) => {
    if (normalizedType !== "all" && getEntityTypeMeta(entity.entity_type).key !== normalizedType) {
      return false;
    }
    if (!keyword) return true;
    const haystacks = [entity.name, entity.description, ...(entity.aliases || [])];
    return haystacks.some((text) => (text || "").toLowerCase().includes(keyword));
  });
}

export function resolveEvidenceMemories(
  graph: SessionKnowledgeGraphResponse | null | undefined,
  memoryIds: ReadonlyArray<number>
): KnowledgeGraphEvidenceMemory[] {
  if (!graph || !memoryIds.length) return [];
  const byId = new Map(graph.evidence_memories.map((item) => [item.id, item]));
  const result: KnowledgeGraphEvidenceMemory[] = [];
  const seen = new Set<number>();
  for (const id of memoryIds) {
    if (seen.has(id)) continue;
    seen.add(id);
    const match = byId.get(id);
    if (match) result.push(match);
  }
  return result;
}


export type GraphPeriod = "all" | "current" | "historical" | "planned" | "unknown";

export function filterGraphPeriod(graph: SessionKnowledgeGraphResponse, period: GraphPeriod) {
  if (period === "all") return graph;
  const degree = new Map<string, number>();
  const relations = graph.relations.filter(rel => {
    const status = ["current", "historical", "planned"].includes(rel.temporal_status)
      ? rel.temporal_status : "unknown";
    if (status !== period) return false;
    for (const key of new Set([rel.source_key, rel.target_key])) {
      degree.set(key, (degree.get(key) || 0) + 1);
    }
    return true;
  });
  return { ...graph, relations, entities: graph.entities.map(entity => ({
    ...entity, degree: degree.get(entity.key) || 0,
  })) };
}

export function memoryEntities(graph: SessionKnowledgeGraphResponse | null, id: number) {
  if (!graph) return [];
  const keys = new Set<string>();
  for (const rel of graph.relations) {
    if (rel.memory_ids.includes(id)) {
      keys.add(rel.source_key);
      keys.add(rel.target_key);
    }
  }
  return graph.entities.filter(entity => keys.has(entity.key) || entity.memory_ids.includes(id));
}

export function recordDate(value?: string | null): string {
  const match = value?.match(/^(\d{4})-(\d{2})-(\d{2})/);
  return match ? `${match[1]} 年 ${Number(match[2])} 月 ${Number(match[3])} 日` : "";
}

export function recordTime(value?: string | null): string {
  return value?.match(/^\d{4}-\d{2}-\d{2}[T ](\d{2}:\d{2})/)?.[1] ?? "";
}

export function relationPeriodText(rel: KnowledgeGraphRelation): string {
  return [getTemporalStatusLabel(rel.temporal_status) ||
    (rel.temporal_status === "current" ? "当前" : "时间未明"), rel.temporal_note].filter(Boolean).join(" · ");
}

export function relationshipRecords(graph: SessionKnowledgeGraphResponse, focus: string) {
  const dates = new Map(graph.evidence_memories.map(m => [m.id, m.created_at || ""]));
  return graph.relations.filter(rel => rel.source_key === focus || rel.target_key === focus)
    .map(rel => {
      const latest = rel.memory_ids.reduce((value, id) => {
        const stamp = dates.get(id) || "";
        return stamp > value ? stamp : value;
      }, "");
      return { rel, latest };
    })
    .sort((a, b) => b.latest.localeCompare(a.latest) || b.rel.id - a.rel.id);
}

/** 同一对实体只画一条线，方向和多条关系在星轨档案逐条显示。 */
export function buildGraphOverview(entities: KnowledgeGraphEntity[], relations: KnowledgeGraphRelation[]) {
  const ordered = [...entities].sort((a, b) => b.degree - a.degree || a.key.localeCompare(b.key));
  const rings = Math.ceil((Math.sqrt(1 + Math.max(0, ordered.length - 1)) - 1) / 2);
  const size = Math.max(560, 192 + rings * 416);
  let ring = 0;
  const nodes = ordered.map((entity, index) => {
    if (index > 4 * ring * (ring + 1)) ring++;
    const start = 1 + 4 * ring * (ring - 1);
    const count = Math.min(8 * ring, ordered.length - start);
    const angle = ring ? (index - start) * 2 * Math.PI / count - Math.PI / 2 + ring * 0.17 : 0;
    return {
      entity, index,
      x: Math.round(size / 2 + Math.cos(angle) * ring * 208),
      y: Math.round(size / 2 + Math.sin(angle) * ring * 208),
    };
  });
  const positions = new Map(nodes.map(node => [node.entity.key, node]));
  const edges = new Map<string, { key: string; x: number; y: number; length: number; angle: number }>();
  for (const rel of relations) {
    const a = positions.get(rel.source_key);
    const b = positions.get(rel.target_key);
    if (!a || !b || a === b) continue;
    const key = [a.index, b.index].sort().join("-");
    if (edges.has(key)) continue;
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    edges.set(key, { key, x: a.x, y: a.y, length: Math.hypot(dx, dy), angle: Math.atan2(dy, dx) });
  }
  return { nodes, edges: [...edges.values()], size };
}
