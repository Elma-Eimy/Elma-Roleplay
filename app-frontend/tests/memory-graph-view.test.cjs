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
    { id: 1, source_key: "lin", source_name: "林深", target_key: "user", target_name: "用户", relation_type: "trusts", relation_label: "信任", description: "", importance: 0.95, temporal_status: "current", temporal_note: null, is_local: true, memory_ids: [10] },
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

test("graph refresh follows renamed and merged entities only in the same story", () => {
  const old = makeGraph();
  const next = makeGraph();
  assert.equal(view.graphRefreshLookup(old, next)("lin").name, "林深");
  old.entities[0].entity_id = 10;
  old.entities[1].entity_id = 11;
  next.entities[0] = { ...next.entities[0], id: 99, entity_id: 10, merged_entity_ids: [11],
    key: "shen", name: "沈星" };
  next.entities[1] = { ...next.entities[1], entity_id: 22, key: "lin" };
  const lookup = view.graphRefreshLookup(old, next);
  assert.equal(lookup("lin").key, "shen");
  assert.equal(lookup("user").key, "shen");
  assert.equal(view.graphRefreshLookup(old, { ...next, session_id: 10 })("lin"), undefined);
  next.entities.shift();
  assert.equal(view.graphRefreshLookup(old, next)("lin"), undefined);
});

test("timeline keeps the recorded clock alongside its date and tolerates missing times", () => {
  assert.equal(view.recordTime("2026-12-21T22:16:00Z"), "22:16");
  assert.equal(view.recordTime("2026-12-21 07:05:12"), "07:05");
  assert.equal(view.recordTime("2026-12-21"), "");
  assert.equal(view.recordTime(null), "");
});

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

  delete graph.relations[0].relation_label;
  assert.equal(view.buildFocusOrbitLayout(graph, null).satellites[0].relationLabel, "trus…");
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
  assert.deepEqual(JSON.parse(JSON.stringify(view.getEntityTypeMeta("object"))), { key: "object", label: "物品", tone: "amber" });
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
  await onlineApi.getMemoryDetail(7, 101);
  assert.deepEqual(calls, [["/sessions/7/knowledge-graph", "GET"], ["/sessions/7/memories/101", "GET"]]);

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
  assert.ok(sample.entities.every(entity => entity.entity_id === entity.id));
  assert.ok(sample.evidence_memories.some((mem) => mem.id === 101));

  assert.equal(sample.relations[0].relation_label, "信任");
  mockDb.sessions.push({ id: 4, parent_session_id: 3, fork_message_id: 20 });
  mockDb.memories[3][0].source_message_id = 20;
  mockDb.memories[3].push({ id: 102, source_message_id: 21 });
  const detail = await mockApi.getMemoryDetail(4, 101);
  assert.equal(detail.memory.is_local, false);
  assert.equal(detail.source_status, "unavailable");
  assert.equal(detail.messages.length, 0);
  await assert.rejects(mockApi.getMemoryDetail(4, 102));
  const empty = await mockApi.getSessionKnowledgeGraph(99);
  assert.equal(empty.entities.length, 0);
});

test("periods preserve isolated focus and keep per-relation direction and dates", () => {
  const graph = makeGraph();
  const prev = { ...graph.relations[0], id: 8, importance: 1, temporal_status: "historical",
    relation_label: "怀疑", memory_ids: [20], temporal_note: "相识时" };
  graph.relations.push(prev);
  graph.evidence_memories.push({ id: 20, created_at: "2026-11-02T00:00:00" });
  graph.evidence_memories[0].created_at = "2026-12-03T00:00:00";
  const past = view.filterGraphPeriod(graph, "historical");
  assert.equal(past.relations.length, 2);
  assert.equal(past.entities.find(e => e.key === "tea").degree, 0);
  assert.equal(view.buildFocusOrbitLayout(past, "tea").focusEntity.key, "tea");
  assert.equal(view.filterGraphPeriod(graph, "unknown").relations.length, 1);
  assert.equal(view.filterGraphPeriod(graph, "planned").relations.length, 1);
  assert.equal(view.filterGraphPeriod(graph, "current").relations.length, 4);
  const node = view.buildFocusOrbitLayout(graph, "user").satellites[0];
  assert.equal(node.relationCount, 2);
  assert.equal(node.relationLabel, "信任");
  assert.equal(node.incoming, prev.target_key === "user");
  const records = view.relationshipRecords(graph, "user");
  assert.equal(view.recordDate(records[0].latest), "2026 年 12 月 3 日");
  assert.equal(view.relationPeriodText(records[1].rel), "过去 · 相识时");
  assert.deepEqual(Array.from(view.memoryEntities(graph, 20), e => e.key).sort(), ["lin", "user"]);
});

test("overview keeps isolated nodes, bundles reverse links and fits every ring", () => {
  const { entities, relations } = makeGraph();
  for (let i = 0; i < 20; i++) entities.push({ ...entities[0], key: "extra" + i, degree: 0 });
  const rel = relations[0];
  const layout = view.buildGraphOverview(entities, [...relations,
    { ...rel, source_key: rel.target_key, target_key: rel.source_key }]);
  assert.equal(layout.edges.length, relations.length);
  assert.equal(layout.nodes.length, entities.length);
  assert.equal(new Set(layout.nodes.map(n => n.x + "," + n.y)).size, entities.length);
  assert.ok(layout.nodes.every(n => Math.min(n.x, n.y, layout.size-n.x, layout.size-n.y) >= 70));
});
