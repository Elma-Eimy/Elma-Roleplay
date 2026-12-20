const test = require("node:test");
const assert = require("node:assert/strict");
const { createLoader } = require("./helpers/load-ts.cjs");

const view = createLoader()("utils/memoryGraphView.ts");

function makeGraph() {
  const entities = [
    { key: "lin", id: 1, name: "林深", aliases: ["阿深"], entity_type: "person", description: "旧城书店店主", is_local: true, degree: 7, memory_ids: [10] },
    { key: "user", id: 2, name: "用户", aliases: [], entity_type: "user", description: "旅人", is_local: true, degree: 2, memory_ids: [10] },
    { key: "shop", id: 3, name: "旧城书店", aliases: ["街角书肆"], entity_type: "location", description: "安静的旧书店", is_local: true, degree: 2, memory_ids: [11] },
    { key: "bookmark", id: 4, name: "樱花签", aliases: [], entity_type: "object", description: "压花书签", is_local: false, degree: 1, memory_ids: [12] },
    { key: "rain", id: 5, name: "雨夜长谈", aliases: [], entity_type: "event", description: "坦露心事", is_local: true, degree: 1, memory_ids: [10] },
    { key: "tea", id: 6, name: "乌龙茶", aliases: [], entity_type: "item", description: "热茶", is_local: true, degree: 1, memory_ids: [11] },
    { key: "cat", id: 7, name: "橘猫", aliases: [], entity_type: "concept", description: "店门口的猫", is_local: true, degree: 1, memory_ids: [11] },
    { key: "roof", id: 8, name: "阁楼", aliases: [], entity_type: "place", description: "二楼窗边", is_local: true, degree: 1, memory_ids: [12] },
  ];
  const relations = [
    { id: 1, source_key: "lin", source_name: "林深", target_key: "user", target_name: "用户", relation_type: "信任", description: "", importance: 0.95, temporal_status: "current", temporal_note: null, is_local: true, memory_ids: [10] },
    { id: 2, source_key: "lin", source_name: "林深", target_key: "shop", target_name: "旧城书店", relation_type: "常去", description: "", importance: 0.85, temporal_status: "current", temporal_note: null, is_local: true, memory_ids: [11] },
    { id: 3, source_key: "lin", source_name: "林深", target_key: "bookmark", target_name: "樱花签", relation_type: "珍藏", description: "", importance: 0.8, temporal_status: "historical", temporal_note: null, is_local: false, memory_ids: [12] },
    { id: 4, source_key: "lin", source_name: "林深", target_key: "rain", target_name: "雨夜长谈", relation_type: "经历", description: "", importance: 0.72, temporal_status: "unknown", temporal_note: null, is_local: true, memory_ids: [10] },
    { id: 5, source_key: "lin", source_name: "林深", target_key: "tea", target_name: "乌龙茶", relation_type: "偏爱", description: "", importance: 0.65, temporal_status: "current", temporal_note: null, is_local: true, memory_ids: [11] },
    { id: 6, source_key: "lin", source_name: "林深", target_key: "cat", target_name: "橘猫", relation_type: "照看", description: "", importance: 0.6, temporal_status: "current", temporal_note: null, is_local: true, memory_ids: [11] },
    { id: 7, source_key: "lin", source_name: "林深", target_key: "roof", target_name: "阁楼", relation_type: "约定共赴一段漫长的夜谈", description: "", importance: 0.5, temporal_status: "planned", temporal_note: null, is_local: true, memory_ids: [12] },
  ];
  return {
    session_id: 9,
    default_focus_key: "lin",
    stats: { entity_count: entities.length, relation_count: relations.length, local_entity_count: 7, inherited_entity_count: 1 },
    entities,
    relations,
    evidence_memories: [
      { id: 10, content: "雨夜长谈后林深更信任我。", memory_type: "relationship", importance_score: 0.9, is_local: true, created_at: null },
      { id: 11, content: "林深常去旧城书店喝乌龙茶。", memory_type: "fact", importance_score: 0.7, is_local: true, created_at: null },
      { id: 12, content: "他一直收着樱花签。", memory_type: "event", importance_score: 0.8, is_local: false, created_at: null },
    ],
  };
}

test("buildFocusOrbitLayout caps satellites, ranks by importance, and computes radial coordinates", () => {
  const graph = makeGraph();
  const layout = view.buildFocusOrbitLayout(graph, null, 6);
  assert.equal(layout.focusEntity.key, "lin");
  assert.equal(layout.satellites.length, 6);
  assert.equal(layout.hiddenNeighborCount, 1);
  assert.equal(layout.satellites[0].entity.key, "user");
  assert.equal(layout.satellites[0].x, layout.centerX);
  assert.ok(layout.satellites[0].y < layout.centerY);
  assert.ok(layout.satellites[0].lineLength > 0);
  assert.equal(layout.satellites[0].relationLabel, "信任");

  const empty = view.buildFocusOrbitLayout({ ...graph, entities: [], relations: [] }, null);
  assert.equal(empty.focusEntity, null);
  assert.equal(empty.satellites.length, 0);
});

test("lexicon filter, evidence resolution, and metadata helpers behave consistently", () => {
  const graph = makeGraph();
  assert.deepEqual(
    Array.from(view.filterLexiconEntities(graph.entities, "location", "书肆").map((item) => item.key)),
    ["shop"]
  );
  assert.deepEqual(
    Array.from(view.resolveEvidenceMemories(graph, [12, 10, 12, 999]).map((item) => item.id)),
    [12, 10]
  );
  assert.equal(view.computeImportanceDots(0), 1);
  assert.equal(view.computeImportanceDots(0.5), 3);
  assert.equal(view.computeImportanceDots(1), 5);
  assert.deepEqual(JSON.parse(JSON.stringify(view.getMemoryTypeMeta("emotion"))), { label: "情绪", tone: "plum" });
  assert.deepEqual(JSON.parse(JSON.stringify(view.getEntityTypeMeta("object"))), { key: "object", label: "信物", tone: "amber" });
  assert.equal(view.getTemporalStatusLabel("planned"), "计划中");
  assert.equal(view.getTemporalStatusLabel("historical"), "过去");
  assert.equal(view.getTemporalStatusLabel("current"), "");
});

test("getSessionKnowledgeGraph hits branch endpoint and returns mock graph offline", async () => {
  const calls = [];
  const onlineApi = createLoader({
    mocks: {
      "./config": {
        USE_MOCK: false,
        request: async (url, init) => {
          calls.push([url, init.method]);
          return { session_id: 7, default_focus_key: null, stats: { entity_count: 0, relation_count: 0, local_entity_count: 0, inherited_entity_count: 0 }, entities: [], relations: [], evidence_memories: [] };
        },
      },
      "./mock/memories": {},
    },
  })("api/memories.ts");
  await onlineApi.getSessionKnowledgeGraph(7);
  assert.deepEqual(calls, [["/sessions/7/knowledge-graph", "GET"]]);

  const mockDb = {
    sessions: [{ id: 3, character_id: 1, parent_session_id: null }],
    characters: [{ id: 1, name: "林深" }],
    memories: {
      3: [{ id: 101, content: "雨天一起躲进旧城书店", memory_type: "event", importance_score: 0.85, is_local: true, created_at: "2026-12-20T00:00:00Z" }],
    },
  };
  const mockApi = createLoader({
    mocks: {
      "./config": { USE_MOCK: true },
      "../config": { USE_MOCK: true, getMockDB: () => mockDb, setMockDB: () => {} },
      "./sessions": { getSessions: async () => ({ sessions: [], total: 0 }) },
    },
  })("api/memories.ts");
  const sample = await mockApi.getSessionKnowledgeGraph(3);
  assert.equal(sample.session_id, 3);
  assert.ok(sample.entities.length > 0);
  assert.ok(sample.evidence_memories.some((mem) => mem.id === 101));

  const empty = await mockApi.getSessionKnowledgeGraph(99);
  assert.equal(empty.entities.length, 0);
});
