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
    return { key: "object", label: "信物", tone: "amber" };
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

  const rx = 210;
  const ry = 198;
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
    const labelX = Math.round(centerX + dx * 0.56);
    const labelY = Math.round(centerY + dy * 0.56);
    const primaryRel = [...bucket.relations].sort((a, b) => b.importance - a.importance)[0];
    const rawLabel = (primaryRel?.relation_type || "关联").trim();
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
