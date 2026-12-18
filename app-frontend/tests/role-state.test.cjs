const test = require("node:test");
const assert = require("node:assert/strict");
const { ref, effectScope, nextTick } = require("vue");
const { createLoader, deferred } = require("./helpers/load-ts.cjs");
const plain = value => JSON.parse(JSON.stringify(value));
const snapshot = (scene = "客厅", revision = "r1") => ({ session_id: 1, revision, state: { scene, characters: { 露娜: { posture: "坐着", clothing: "白衬衫" } } } });
const flush = async () => { for (let i = 0; i < 5; i++) await nextTick(); };

function fixture(api = {}) {
  const id = ref(1), generating = ref(false);
  let server = "https://one.test";
  const load = createLoader({ mocks: {
    "@/api/config": { getBaseUrl: () => server },
    "@/api/roleStates": { getRoleState: async () => snapshot(), updateRoleState: async () => snapshot("窗边", "r2"), ...api },
  } });
  const scope = effectScope();
  const state = scope.run(() => load("composables/useRoleState.ts").useRoleState(() => id.value, () => generating.value));
  return { ...state, scope, id, generating, setServer: value => { server = value; } };
}

test("manual save sends only changed fields including explicit clearing", async () => {
  let request;
  const state = fixture({ updateRoleState: async (...args) => { request = args; return snapshot("客厅", "r2"); } });
  await flush();
  state.beginEdit();
  state.actors.value[0].posture = "站着";
  state.actors.value[0].clothing = "";
  await state.save();
  assert.deepEqual(plain(request), [1, "r1", { characters: { 露娜: { posture: "站着", clothing: null } } }]);
  assert.equal(state.editing.value, false);
  state.scope.stop();
});

test("a late load from an old story cannot replace current state", async () => {
  const pending = deferred();
  const state = fixture({ getRoleState: id => id === 1 ? pending.promise : Promise.resolve({ ...snapshot("新故事"), session_id: 2 }) });
  state.id.value = 2;
  await flush();
  pending.resolve(snapshot("旧故事"));
  await flush();
  assert.equal(state.snapshot.value.state.scene, "新故事");
  state.scope.stop();
});

test("conflict keeps drafts and cancel refreshes the current authoritative state", async () => {
  let current = snapshot();
  const state = fixture({ getRoleState: async () => current, updateRoleState: async () => { throw new Error('409 {"detail":"剧情或状态已变化"}'); } });
  await flush();
  state.beginEdit();
  state.scene.value = "手动草稿";
  await state.load();
  assert.equal(state.scene.value, "手动草稿");
  await state.save();
  assert.equal(state.editing.value, true);
  assert.equal(state.scene.value, "手动草稿");
  assert.match(state.error.value, /剧情或状态已变化/);
  current = snapshot("新剧情", "r2");
  await state.cancel();
  assert.equal(state.snapshot.value.state.scene, "新剧情");
  state.scope.stop();
});

test("late save after leaving the story or changing servers cannot mutate new state", async () => {
  const pending = deferred();
  const state = fixture({ updateRoleState: () => pending.promise });
  await flush();
  state.beginEdit();
  state.scene.value = "旧服务器草稿";
  const saving = state.save();
  state.setServer("https://two.test");
  state.id.value = 2;
  await flush();
  pending.resolve(snapshot("旧保存结果", "old"));
  await saving;
  assert.equal(state.snapshot.value.state.scene, "客厅");
  assert.equal(state.busy.value, false);
  state.scope.stop();
});

test("generation blocks editing and saving while removing an actor clears only its known fields", async () => {
  let request;
  const state = fixture({ updateRoleState: async (...args) => { request = args; return snapshot(); } });
  await flush();
  state.generating.value = true;
  state.beginEdit();
  assert.equal(state.editing.value, false);
  state.generating.value = false;
  state.beginEdit();
  state.actors.value = [];
  state.generating.value = true;
  await state.save();
  assert.equal(request, undefined);
  state.generating.value = false;
  await state.save();
  assert.deepEqual(plain(request[2]), { characters: { 露娜: { posture: null, clothing: null } } });
  state.scope.stop();
});

test("API uses authenticated request boundary and offline Mock explicitly rejects unsupported writes", async () => {
  const calls = [];
  const api = createLoader({ mocks: { "./config": { USE_MOCK: false, request: async (...args) => { calls.push(args); return snapshot(); } } } })("api/roleStates.ts");
  await api.getRoleState(3);
  await api.updateRoleState(3, "revision", { scene: "窗边" });
  assert.equal(calls[0][0], "/sessions/3/role-state");
  assert.equal(calls[1][1].method, "PUT");
  assert.deepEqual(JSON.parse(calls[1][1].body), { expected_revision: "revision", patch: { scene: "窗边" } });
  const offline = createLoader({ mocks: { "./config": { USE_MOCK: true } } })("api/roleStates.ts");
  await assert.rejects(offline.updateRoleState(3, "r1", {}), /离线模式/);
});

test("external group mode uses onSave with null tombstones and resets draft on stateKey change", async () => {
  const saved = [];
  let singleCalls = 0;
  const { ref, effectScope } = require("vue");
  const sessionId = ref(9);
  const memberKey = ref("p1");
  const current = ref({
    scene: "酒馆",
    characters: { "角色A": { posture: "坐姿", mood: "平静" } },
  });
  const loader = createLoader({
    mocks: {
      "@/api/config": { getBaseUrl: () => "http://127.0.0.1:8000", USE_MOCK: false },
      "@/api/roleStates": {
        getRoleState: async () => { singleCalls += 1; return {}; },
        updateRoleState: async () => { singleCalls += 1; return {}; },
      },
    },
  });
  const { useRoleState } = loader("composables/useRoleState.ts");
  const scope = effectScope();
  const state = scope.run(() =>
    useRoleState(() => sessionId.value, () => false, {
      externalState: () => current.value,
      stateKey: () => memberKey.value,
      onSave: async (patch) => {
        saved.push(patch);
        current.value = { scene: patch.scene ?? current.value.scene, characters: {} };
        return current.value;
      },
    })
  );
  state.beginEdit();
  assert.equal(state.editing.value, true);
  assert.equal(state.scene.value, "酒馆");
  assert.equal(state.actors.value[0].posture, "坐姿");
  state.scene.value = "钟楼";
  state.actors.value[0].posture = "";
  await state.save();
  assert.equal(singleCalls, 0);
  assert.equal(saved.length, 1);
  assert.equal(saved[0].scene, "钟楼");
  assert.equal(saved[0].characters["角色A"].posture, null);
  assert.equal(state.editing.value, false);

  state.beginEdit();
  assert.equal(state.editing.value, true);
  memberKey.value = "p2";
  await Promise.resolve();
  assert.equal(state.editing.value, false);
  scope.stop();
});

test("external mode stays active when externalState resolves asynchronously from undefined", async () => {
  const saved = [];
  let singleCalls = 0;
  const { ref, effectScope } = require("vue");
  const external = ref(undefined);
  const loader = createLoader({
    mocks: {
      "@/api/config": { getBaseUrl: () => "http://127.0.0.1:8000", USE_MOCK: false },
      "@/api/roleStates": {
        getRoleState: async () => { singleCalls += 1; return {}; },
        updateRoleState: async () => { singleCalls += 1; return {}; },
      },
    },
  });
  const { useRoleState } = loader("composables/useRoleState.ts");
  const scope = effectScope();
  const state = scope.run(() =>
    useRoleState(() => null, () => false, {
      externalState: () => external.value,
      stateKey: () => "p1",
      onSave: async (patch) => {
        saved.push(patch);
        return { scene: patch.scene || "异步酒馆", characters: {} };
      },
    })
  );
  external.value = { scene: "初始驿站", characters: {} };
  await Promise.resolve();
  state.beginEdit();
  assert.equal(state.editing.value, true);
  state.scene.value = "异步酒馆";
  await state.save();
  assert.equal(singleCalls, 0);
  assert.deepEqual(JSON.parse(JSON.stringify(saved)), [{ scene: "异步酒馆" }]);
  assert.equal(state.editing.value, false);
  scope.stop();
});

test("relationship, intent and story time round trip without overwriting other state", async () => {
  let patch;
  const initial = snapshot();
  initial.state.time = "清晨";
  Object.assign(initial.state.characters.露娜, { intent: "还书", plans: "周末看展", relationship: "同学", feelings: "信赖、戒备" });
  const state = fixture({
    getRoleState: async () => initial,
    updateRoleState: async (_, __, delta) => { patch = delta; return snapshot(); },
  });
  await flush();
  state.beginEdit();
  assert.equal(state.storyTime.value, "清晨");
  assert.equal(state.actors.value[0].feelings, "信赖、戒备");
  assert.equal(state.actors.value[0].plans, "周末看展");
  state.storyTime.value = "午后";
  Object.assign(state.actors.value[0], { intent: "", holding: "借书证", activity: "排队", attitude: "依然信任你" });
  await state.save();
  assert.deepEqual(plain(patch), { time: "午后", characters: {
    露娜: { intent: null, holding: "借书证", activity: "排队", attitude: "依然信任你" },
  } });
  state.scope.stop();
});

test("future plans can be cleared without cancelling the immediate intention", async () => {
  const initial = snapshot();
  Object.assign(initial.state.characters.露娜, { intent: "还书", plans: "周末看展" });
  let patch;
  const state = fixture({
    getRoleState: async () => initial,
    updateRoleState: async (_, __, delta) => { patch = delta; return snapshot(); },
  });
  await flush();
  state.beginEdit();
  state.actors.value[0].plans = "";
  await state.save();
  assert.deepEqual(plain(patch), { characters: { 露娜: { plans: null } } });
  state.scope.stop();
});
