const test = require("node:test");
const assert = require("node:assert/strict");
const { effectScope } = require("vue");
const fs = require("node:fs");
const path = require("node:path");
const { createLoader, deferred, sourceRoot } = require("./helpers/load-ts.cjs");

const plain = value => JSON.parse(JSON.stringify(value));
const character = id => ({ id, name: `actor${id}`, avatar_path: "" });
const group = (id, title = `group${id}`) => ({ kind: "group", session_id: id, title, members: [], can_generate: false });
const page = (items = [], more = false, offset = 0) => ({ sessions: items, total: items.length, has_more: more, offset, limit: 20 });
const flush = async () => { for (let i = 0; i < 8; i++) await Promise.resolve(); };

function fixture(kind, overrides = {}, mock = false, platform = "H5") {
  let server = "https://a.invalid";
  const listeners = new Set();
  const navigations = [];
  const calls = [];
  const storage = new Map();
  const api = {
    getGroupSessions: async () => page(), getGroupSession: async id => group(id),
    getGroupRounds: async () => ({ rounds: [], total: 0, limit: 20, offset: 0, has_more: false }),
    createGroupSession: async value => { calls.push(value); return group(50); },
    deleteGroupSession: async id => { calls.push(id); return { deleted_session_id: id }; },
    ...overrides,
  };
  const load = createLoader({ platform, globals: { uni: {
    getStorageSync: key => storage.get(key), setStorageSync: (key, value) => storage.set(key, plain(value)),
    removeStorageSync: key => storage.delete(key),
  } }, mocks: {
    "@/api/config": { getBaseUrl: () => server, USE_MOCK: mock },
    "@/api/characters": { getCharacters: overrides.getCharacters ?? (async () => ({ characters: [1, 2, 3, 4].map(character) })),
      getCharacter: overrides.getCharacter ?? (async id => ({ ...character(id), first_mes: "hello {{user}}", extensions: { alternate_greetings: ["", "alternate {{char}}"] } })) },
    "@/api/sessions": { getSessions: overrides.getSessions ?? (async () => page()) },
    "@/api/groupSessions": api,
    "@/api/portraits": { getPortraits: async () => ({ portraits: [], total: 0, has_more: false }) },
    "@/utils/connectionEvents": { onServerChange: callback => { listeners.add(callback); return () => listeners.delete(callback); } },
  } });
  const scope = effectScope();
  const hooks = scope.run(() => load("composables/useGroupSessions.ts"));
  const state = scope.run(() => kind === "create" ? hooks.useGroupSessionCreate(value => navigations.push(value.session_id))
    : kind === "detail" ? hooks.useGroupSessionDetail(() => navigations.push("deleted")) : hooks.useGroupSessionList());
  const setServer = value => { server = value; for (const listener of [...listeners]) listener(); };
  return { state, scope, setServer, navigations, calls, listeners };
}
function fill(f) {
  f.state.title.value = "group";
  f.state.toggleCharacter(character(1));
  f.state.toggleCharacter(character(2));
}

const roundPage = (items = [], more = false, offset = 0) => ({ rounds: items, total: 3,
  limit: 20, offset, has_more: more });
const round = id => ({ round_id: id, round_index: id, candidate_id: id,
  status: "failed", confirmed: false, user_content: "sample", utterances: [] });

test("mixed origins submit edited public openings only for card members and retain alternate indexes", async () => {
  const f = fixture("create", { getSessions: async () => page([{ id: 10, title: "source" }]) });
  f.state.show(); await flush(); fill(f); await flush();
  const [a, b] = f.state.members.value;
  f.state.selectGreeting(a, 2);
  assert.equal(a.greetingContent, "alternate {{char}}");
  a.greetingContent = "edited {{user}}";
  f.state.setMode(b, "single_snapshot"); await flush(); b.sourceSessionId = 10;
  await f.state.submit();
  assert.deepEqual(plain(f.calls[0].members), [
    { character_id: 1, greeting_index: 1, greeting_content: "edited {{user}}", origin: { mode: "card" } },
    { character_id: 2, origin: { mode: "single_snapshot", session_id: 10 } },
  ]);
  f.scope.stop();
});

test("late opening reads cannot overwrite a replacement, mode change or server and failed reads can retry", async () => {
  const old = deferred(); let reads = 0;
  const f = fixture("create", { getCharacter: async () => {
    if (++reads === 1) return old.promise;
    if (reads === 2) throw new Error("offline");
    return { first_mes: "fresh", extensions: {} };
  } });
  f.state.show(); await flush();
  f.state.toggleCharacter(character(1));
  const removed = f.state.members.value[0];
  f.state.toggleCharacter(character(1)); f.state.toggleCharacter(character(1)); await flush();
  const member = f.state.members.value[0];
  assert.match(member.greetingError, /offline/);
  await f.state.loadGreetings(member);
  assert.equal(member.greetingContent, "fresh");
  old.resolve({ first_mes: "stale", extensions: {} }); await flush();
  assert.equal(member.greetingContent, "fresh"); assert.equal(removed.greetingLoaded, false);
  f.state.setMode(member, "single_snapshot");
  assert.equal(member.mode, "single_snapshot");
  f.setServer("https://b.invalid"); await flush();
  assert.equal(f.state.members.value.length, 0);
  f.scope.stop();
});

test("round pagination preserves failure prefixes and retries the failed page", async () => {
  let fail = true;
  const offsets = [];
  const f = fixture("detail", { getGroupRounds: async (id, limit, offset) => {
    offsets.push(offset);
    if (!offset) return roundPage([round(3)], true);
    if (fail) { fail = false; throw new Error("network failed"); }
    return roundPage([round(3), round(2)], true, offset);
  } });
  f.state.setSessionId(1); f.state.show(); await flush();
  await f.state.loadRounds(true);
  assert.match(f.state.roundsError.value, /network failed/);
  assert.deepEqual(plain(f.state.rounds.value.map(item => item.round_id)), [3]);
  await f.state.retryRounds();
  assert.deepEqual(offsets, [0, 1, 1]);
  assert.deepEqual(plain(f.state.rounds.value.map(item => item.round_id)), [3, 2]);
  await f.state.loadRounds(true);
  assert.equal(offsets.at(-1), 3);
  f.scope.stop();
});

test("failed round refresh retries offset zero while retaining the old view", async () => {
  const offsets = []; let reads = 0;
  const f = fixture("detail", { getGroupRounds: async (_, limit, offset) => {
    offsets.push(offset); if (++reads === 2) throw new Error("refresh failed");
    return roundPage([round(reads)], true);
  } });
  f.state.setSessionId(1); f.state.show(); await flush();
  await f.state.loadRounds();
  assert.equal(f.state.rounds.value[0].round_id, 1);
  await f.state.retryRounds();
  assert.deepEqual(offsets, [0, 0, 0]);
  assert.equal(f.state.rounds.value[0].round_id, 3);
  f.scope.stop();
});

test("detail refresh cannot be displaced by a concurrent round pagination read", async () => {
  const refresh = deferred(); let detailReads = 0;
  const offsets = [];
  const f = fixture("detail", {
    getGroupSession: async id => ++detailReads === 1 ? group(id) : refresh.promise,
    getGroupRounds: async (_, limit, offset) => {
      offsets.push(offset);
      return roundPage([round(offsets.length === 1 ? 1 : 2)], true, offset);
    },
  });
  f.state.setSessionId(1); f.state.show(); await flush();
  const updating = f.state.load();
  await f.state.loadRounds(true);
  assert.deepEqual(offsets, [0]);
  refresh.resolve(group(1)); await updating; await flush();
  assert.deepEqual(offsets, [0, 0]);
  assert.deepEqual(plain(f.state.rounds.value.map(item => item.round_id)), [2]);
  f.scope.stop();
});

for (const change of ["story", "server", "hide"]) {
  test(`late round history cannot refill state after ${change}`, async () => {
    const pending = deferred(); let reads = 0;
    const f = fixture("detail", { getGroupRounds: () => ++reads === 1 ? pending.promise : Promise.resolve(roundPage([round(2)])) });
    f.state.setSessionId(1); f.state.show(); await flush();
    if (change === "story") { f.state.setSessionId(2); await f.state.load(); await flush(); }
    if (change === "server") f.setServer("https://b.invalid");
    if (change === "hide") { f.state.hide(); f.state.show(); await flush(); }
    pending.resolve(roundPage([round(1)])); await flush();
    assert.deepEqual(plain(f.state.rounds.value.map(item => item.round_id)), ["story", "hide"].includes(change) ? [2] : []);
    assert.equal(f.state.loadingRounds.value, false);
    f.scope.stop();
  });
}

test("group pages integrate creation into home menu and flatten group stories into the home feed", () => {
  const routes = JSON.parse(fs.readFileSync(path.join(sourceRoot, "pages.json"), "utf8"));
  assert.equal(routes.pages[0].path, "pages/index/index");
  for (const name of ["index", "create", "detail"]) {
    assert.ok(routes.pages.some(page => page.path === `pages/group/${name}`));
  }
  const home = fs.readFileSync(path.join(sourceRoot, "pages/index/index.vue"), "utf8");
  assert.doesNotMatch(home, /class="group-entry"/);
  assert.match(home, /handleMenuAction\('create_group'\)/);
  assert.match(home, /\/pages\/group\/create/);
  assert.match(home, /getGroupSessions/);
  assert.match(home, /mergeHomeStories/);
  assert.match(home, /\/pages\/group\/detail\?sessionId=/);
  const detail = fs.readFileSync(path.join(sourceRoot, "pages/group/detail.vue"), "utf8");
  assert.doesNotMatch(detail, /sendMessage|chatStore/);
  assert.match(detail, /state.command\('send'\)/);
});

test("home excerpts hide formatting without changing drafts, raw messages or arithmetic", () => {
  const { decorateSingleStory, resolveGroupPreview } = createLoader()("utils/homeStories.ts");
  const content = '<thought>思考</thought><reply>*转身。* **你好**</reply> <status emotion="平静"/>';
  const item = decorateSingleStory({ id: 1, lastMessage: content }, "*草稿*");
  assert.equal(item.preview, "转身。 你好");
  assert.equal(item.draft, "*草稿*");
  assert.equal(item.singleSession.lastMessage, content);
  assert.equal(resolveGroupPreview({ last_message: { content, speaker_name: "甲" } }), "甲: 转身。 你好");
  for (const expression of ["2 * 3 * 4", "2*3*4"]) {
    assert.equal(decorateSingleStory({ id: 1, lastMessage: expression }).preview, expression);
  }
});

test("home layout preserves draft order across sections and uses up to three available group portraits", () => {
  const { layoutHomeStories, mergeHomeStories } = createLoader()("utils/homeStories.ts");
  assert.deepEqual(plain(layoutHomeStories([])), { featured: null, portraits: [], sections: [] });
  const group = {
    session_id: 12, title: "夜航", updated_at: "2026-12-20",
    members: [null, "a.png", "", "b.png", "c.png", "d.png"].map((avatar_path, id) => ({
      character: { name: String(id), avatar_path },
    })),
  };
  const singles = [1, 2, 3, 4, 5].map(id => ({ id, characterName: "夜", characterAvatar: "solo.png" }));
  const stories = mergeHomeStories(singles, [group], { "single:2": "明天" });
  const layout = layoutHomeStories(stories);
  assert.equal(layout.featured.key, "group-12");
  assert.deepEqual(plain(layout.portraits), ["a.png", "b.png", "c.png"]);
  assert.deepEqual(plain(layout.sections.map(section => section.map(item => item.id))), [[5, 4, 3], [2, 1]]);
  assert.equal(layout.sections[1][0].draft, "明天");
  assert.equal(layoutHomeStories(stories.slice(0, 4)).sections.length, 1);
  const single = layoutHomeStories(stories.slice(-1));
  assert.equal(single.sections.length, 0);
  assert.deepEqual(plain(single.portraits), ["solo.png"]);
  assert.deepEqual(plain(layoutHomeStories(mergeHomeStories([{ id: 1 }], [])).portraits), []);
});

test("homeStories merges single and group sessions by latest activity and resolves previews", () => {
  const load = createLoader();
  const { mergeHomeStories, resolveGroupPreview } = load("utils/homeStories.ts");
  const singleOld = {
    id: 1, title: "旧单聊", parent_session_id: null, created_at: "2026-11-01T10:00:00Z", updated_at: "2026-11-02T10:00:00Z",
    characterName: "露娜", characterAvatar: "/a.png", lastMessage: "晚安", lastMessageTime: "2026-11-02T10:00:00Z", unread: false,
  };
  const singleMid = {
    id: 2, title: "", parent_session_id: null, created_at: "2026-11-01T10:00:00Z", updated_at: "2026-11-03T10:00:00Z",
    characterName: "艾琳", characterAvatar: "/b.png", lastMessage: "", lastMessageTime: "2026-11-03T10:00:00Z", unread: false,
  };
  const groupNewest = {
    kind: "group", session_id: 20, title: "酒馆夜谈", user_nickname: "旅人",
    shared_setting: "边境酒馆", created_at: "2026-11-01T10:00:00Z", updated_at: "2026-11-04T10:00:00Z",
    can_generate: true,
    last_message: { role: "assistant", speaker_name: "露娜", content: "  夜色正好  ", created_at: "2026-11-04T12:00:00Z" },
    members: [
      { persona_id: 1, slot: 1, character: { id: 1, name: "露娜", avatar_path: "/a.png" }, greeting_content: "欢迎" },
      { persona_id: 2, slot: 2, character: { id: 2, name: "艾琳", avatar_path: null }, greeting_content: null },
    ],
  };
  const groupFallback = {
    kind: "group", session_id: 19, title: "", user_nickname: "旅人",
    shared_setting: null, created_at: "2026-11-01T10:00:00Z", updated_at: "2026-11-01T12:00:00Z",
    can_generate: false, last_message: null,
    members: [
      { persona_id: 3, slot: 1, character: { id: 3, name: "凯尔", avatar_path: "" }, greeting_content: "  你好，旅人  " },
      { persona_id: 4, slot: 2, character: { id: 4, name: "米娅", avatar_path: "" }, greeting_content: null },
    ],
  };
  const merged = mergeHomeStories([singleOld, singleMid], [groupFallback, groupNewest]);
  assert.deepEqual(plain(merged.map(item => item.key)), ["group-20", "single-2", "single-1", "group-19"]);
  assert.equal(merged[0].kind, "group");
  assert.equal(merged[0].subtitle, "露娜 · 艾琳");
  assert.equal(merged[0].preview, "露娜: 夜色正好");
  assert.equal(merged[1].title, "艾琳的故事");
  assert.equal(merged[3].title, "群聊故事");
  assert.equal(merged[3].preview, "凯尔: 你好，旅人");
  assert.equal(resolveGroupPreview({ ...groupFallback, shared_setting: "  共同起点  " }), "共同起点");
  assert.equal(resolveGroupPreview({
    ...groupFallback,
    last_message: { role: "user", speaker_name: null, content: "大家好", created_at: "2026-11-01T13:00:00Z" },
  }), "旅人: 大家好");
});

for (const platform of ["H5", "APP-PLUS", "MP-WEIXIN"]) {
  test(`${platform}: duplicate submission is blocked and payload is frozen while the request runs`, async () => {
    const pending = deferred(), requests = [];
    const f = fixture("create", { createGroupSession: value => { requests.push(value); return pending.promise; } }, false, platform);
    f.state.show(); await flush(); fill(f); await flush();
    const saving = f.state.submit();
    await f.state.submit();
    f.state.title.value = "changed locally";
    f.state.toggleCharacter(character(3));
    assert.equal(requests.length, 1);
    assert.equal(requests[0].title, "group");
    assert.equal(f.state.members.value.length, 2);
    pending.resolve(group(50)); await saving;
    assert.deepEqual(f.navigations, [50]);
    await f.state.submit(); assert.equal(requests.length, 1);
    f.scope.stop(); assert.equal(f.listeners.size, 0);
  });
}

test("validation retains the draft, caps members and requires an explicit snapshot source", async () => {
  const f = fixture("create"); f.state.show(); await flush();
  await f.state.submit(); assert.equal(f.calls.length, 0);
  fill(f); await flush();
  f.state.toggleCharacter(character(3)); f.state.toggleCharacter(character(4));
  f.state.toggleCharacter(character(5)); f.state.toggleCharacter(character(6));
  assert.equal(f.state.members.value.length, 5);
  const member = f.state.members.value[0];
  f.state.setMode(member, "single_snapshot"); await flush();
  assert.match(f.state.validation.value, /来源单聊/);
  await f.state.submit(); assert.equal(f.calls.length, 0);
  f.scope.stop();
});

test("a removed and re-added member cannot receive an old source list", async () => {
  const pending = deferred();
  const f = fixture("create", { getSessions: () => pending.promise });
  f.state.show(); await flush(); fill(f); await flush();
  const old = f.state.members.value[0]; f.state.setMode(old, "single_snapshot");
  f.state.toggleCharacter(character(1)); f.state.toggleCharacter(character(1));
  pending.resolve(page([{ id: 99, title: "old source" }])); await flush();
  const current = f.state.members.value.find(member => member.character.id === 1);
  assert.equal(current.mode, "card"); assert.equal(current.sources.length, 0);
  f.scope.stop();
});

test("snapshot source pagination is scoped to its member and serializes the selected story", async () => {
  const requests = [];
  const f = fixture("create", { getSessions: async (id, limit, offset, last) => {
    requests.push([id, limit, offset, last]);
    return { ...page([{ id: offset + 10, title: `source ${offset}` }]), has_more: offset === 0 };
  } });
  f.state.show(); await flush(); fill(f); await flush();
  const member = f.state.members.value[0]; f.state.setMode(member, "single_snapshot"); await flush();
  await f.state.loadSources(member, true);
  member.sourceSessionId = member.sources[1].id;
  await f.state.submit();
  assert.deepEqual(requests, [[1, 20, 0, false], [1, 20, 1, false]]);
  assert.deepEqual(plain(f.calls[0].members[0].origin), { mode: "single_snapshot", session_id: 11 });
  f.scope.stop();
});

for (const more of [false, true]) {
  test(`interrupted source ${more ? "pagination" : "initial loading"} resumes without accepting the old reply`, async () => {
    const old = deferred(), resumed = deferred(), offsets = [];
    const f = fixture("create", { getSessions: async (_, limit, offset) => {
      offsets.push(offset);
      if (more && offsets.length === 1) return page([{ id: 10, title: "selected source" }], true);
      return offsets.length === (more ? 2 : 1) ? old.promise : resumed.promise;
    } });
    f.state.show(); await flush(); fill(f); await flush();
    const member = f.state.members.value[0]; f.state.setMode(member, "single_snapshot");
    if (more) {
      await flush(); member.sourceSessionId = 10;
      void f.state.loadSources(member, true);
    }
    f.state.hide(); f.state.hide(); f.state.show();
    assert.deepEqual(offsets, more ? [0, 1, 1] : [0, 0]);
    assert.equal(member.loadingSources, true);
    old.resolve(page([{ id: 99, title: "stale source" }])); await flush();
    assert.equal(member.loadingSources, true);
    assert.deepEqual(plain(member.sources.map(source => source.id)), more ? [10] : []);
    resumed.resolve(page([{ id: 11, title: "resumed source" }], false, more ? 1 : 0)); await flush();
    assert.equal(member.loadingSources, false);
    assert.equal(member.pendingSourcePage, null);
    assert.deepEqual(plain(member.sources.map(source => source.id)), more ? [10, 11] : [11]);
    assert.equal(member.sourceSessionId, more ? 10 : null);
    f.state.hide(); f.state.show(); await flush();
    assert.equal(offsets.length, more ? 3 : 2);
    f.scope.stop();
  });
}

test("confirming an unchanged origin mode preserves pending reads, selection and pagination", async () => {
  const pending = deferred(); let reads = 0;
  const f = fixture("create", { getSessions: () => { reads++; return pending.promise; } });
  f.state.show(); await flush(); fill(f); await flush();
  const member = f.state.members.value[0]; f.state.setMode(member, "single_snapshot");
  f.state.setMode(member, "single_snapshot");
  assert.equal(reads, 1); assert.equal(member.loadingSources, true);
  pending.resolve(page([{ id: 11, title: "selected source" }], true)); await flush();
  member.sourceSessionId = 11;
  f.state.setMode(member, "single_snapshot"); await flush();
  assert.equal(reads, 1); assert.equal(member.sourceSessionId, 11);
  assert.equal(member.sourceOffset, 1); assert.equal(member.hasMoreSources, true);
  assert.deepEqual(plain(member.sources.map(source => source.id)), [11]);
  f.state.setMode(member, "card");
  assert.equal(member.sourceSessionId, null); assert.equal(member.sources.length, 0);
  f.scope.stop();
});

test("known validation failure permits correction while uncertain creation never resends", async () => {
  for (const [failure, uncertain] of [[new Error('[API Error 422] /group-sessions: {"detail":"bad source"}'), false], [new Error("timeout"), true]]) {
    let calls = 0;
    const f = fixture("create", { createGroupSession: async () => { calls++; throw failure; } });
    f.state.show(); await flush(); fill(f); await flush();
    await f.state.submit();
    assert.equal(f.state.uncertain.value, uncertain);
    assert.equal(f.state.title.value, "group");
    if (uncertain) { await f.state.submit(); assert.equal(calls, 1); }
    else assert.match(f.state.error.value, /bad source/);
    f.scope.stop();
  }
});

test("hiding during creation marks the result uncertain and ignores success or failure after return", async () => {
  for (const failed of [false, true]) {
    const pending = deferred();
    const f = fixture("create", { createGroupSession: () => pending.promise });
    f.state.show(); await flush(); fill(f); await flush(); const saving = f.state.submit();
    f.state.hide(); f.state.show();
    if (failed) pending.reject(new Error("late")); else pending.resolve(group(50));
    await saving;
    assert.equal(f.state.uncertain.value, true);
    assert.equal(f.navigations.length, 0);
    assert.equal(f.state.created.value, null);
    f.scope.stop();
  }
});

test("A→B→A clears creation data and old completion cannot navigate or unlock a new submit", async () => {
  const old = deferred(), current = deferred(); let count = 0;
  const f = fixture("create", { createGroupSession: () => (++count === 1 ? old : current).promise });
  f.state.show(); await flush(); fill(f); await flush(); const savingOld = f.state.submit();
  f.setServer("https://b.invalid"); f.setServer("https://a.invalid"); await flush();
  assert.equal(f.state.members.value.length, 0); assert.equal(f.state.title.value, "");
  fill(f); await flush(); const savingCurrent = f.state.submit();
  old.resolve(group(50)); await savingOld;
  assert.equal(f.state.submitting.value, true); assert.equal(f.navigations.length, 0);
  current.resolve(group(51)); await savingCurrent;
  assert.deepEqual(f.navigations, [51]); f.scope.stop();
});

test("character reads are invalidated on server changes and offline mode never offers snapshots", async () => {
  const pending = deferred(); let reads = 0;
  const f = fixture("create", { getCharacters: () => ++reads === 1 ? pending.promise : Promise.resolve({ characters: [character(3)] }) }, true);
  f.state.show(); f.setServer("https://b.invalid"); await flush();
  pending.resolve({ characters: [character(1)] }); await flush();
  assert.deepEqual(plain(f.state.characters.value.map(item => item.id)), [3]);
  assert.equal(f.state.supportsSnapshots, false);
  f.state.toggleCharacter(character(3)); const member = f.state.members.value[0];
  f.state.setMode(member, "single_snapshot"); assert.equal(member.mode, "card");
  f.scope.stop();
});

test("list pagination deduplicates rows but advances by the server page and preserves data on errors", async () => {
  const offsets = [];
  const f = fixture("list", { getGroupSessions: async (_, offset) => {
    offsets.push(offset);
    if (offset === 0) return page([group(1)], true, 0);
    if (offset === 1) return page([group(1), group(2)], true, 1);
    throw new Error("network failed");
  } });
  f.state.show(); await flush(); await f.state.load(true); await f.state.load(true);
  assert.deepEqual(offsets, [0, 1, 3]);
  assert.deepEqual(plain(f.state.groups.value.map(item => item.session_id)), [1, 2]);
  assert.match(f.state.error.value, /network failed/); f.scope.stop();
});

test("list stale replies after A→B→A or hide cannot clear the current request's busy state", async () => {
  const old = deferred(), next = deferred(); let reads = 0;
  const f = fixture("list", { getGroupSessions: () => (++reads === 1 ? old : next).promise });
  f.state.show(); f.setServer("https://b.invalid"); f.setServer("https://a.invalid");
  old.resolve(page([group(1)])); await flush();
  assert.equal(f.state.loading.value, true); assert.equal(f.state.groups.value.length, 0);
  next.resolve(page([group(2)])); await flush();
  assert.deepEqual(plain(f.state.groups.value.map(item => item.session_id)), [2]);
  f.scope.stop(); assert.equal(f.listeners.size, 0);
});

test("details never reuse a same-number story after changing servers", async () => {
  const pending = deferred(); let reads = 0;
  const f = fixture("detail", { getGroupSession: () => { reads++; return pending.promise; } });
  f.state.setSessionId(1); f.state.show(); f.setServer("https://b.invalid"); f.setServer("https://a.invalid");
  pending.resolve(group(1)); await flush();
  assert.equal(f.state.group.value, null); assert.equal(f.state.serverChanged.value, true);
  assert.equal(reads, 1); f.scope.stop();
});

test("invalid detail IDs return to selection without issuing an invalid request", async () => {
  let reads = 0;
  const f = fixture("detail", { getGroupSession: async id => { reads++; return group(id); } });
  f.state.setSessionId(Number.NaN); f.state.show(); await flush();
  assert.equal(reads, 0); assert.equal(f.state.needsSelection.value, true);
  assert.match(f.state.error.value, /编号无效/);
  f.scope.stop();
});

test("a stale delete confirmation cannot send POST and a stale delete completion cannot navigate", async () => {
  const confirmation = deferred(), removal = deferred();
  let deletes = 0;
  const f = fixture("detail", { deleteGroupSession: () => { deletes++; return removal.promise; } });
  f.state.setSessionId(1); f.state.show(); await flush();
  const asking = f.state.remove(() => confirmation.promise);
  f.state.setSessionId(2); await f.state.load();
  confirmation.resolve(true); await asking;
  assert.equal(deletes, 0); assert.equal(f.state.deleting.value, false);
  const deleting = f.state.remove(async () => true); await flush();
  assert.equal(deletes, 1);
  f.state.hide(); f.state.show(); await flush();
  removal.resolve({ deleted_session_id: 2 }); await deleting;
  assert.equal(f.navigations.length, 0); f.scope.stop();
});

test("leaving a scope unsubscribes and prevents pending writes from producing UI effects", async () => {
  const pending = deferred();
  const f = fixture("create", { createGroupSession: () => pending.promise });
  f.state.show(); await flush(); fill(f); await flush(); const saving = f.state.submit();
  f.scope.stop(); pending.resolve(group(50)); await saving;
  assert.equal(f.navigations.length, 0); assert.equal(f.listeners.size, 0);
});

test("detail refresh failure preserves the unsent round draft", async () => {
  let fails = false;
  const f = fixture("detail", { getGroupSession: async id => { if (fails) throw new Error('offline'); return group(id); } });
  f.state.setSessionId(1); f.state.show(); await flush(); f.state.draft.value = 'unfinished draft';
  fails = true; await f.state.load(); assert.equal(f.state.group.value, null);
  assert.equal(f.state.draft.value, 'unfinished draft');
  fails = false; await f.state.load(); await flush(); assert.equal(f.state.draft.value, 'unfinished draft'); f.scope.stop();
});

test("pending round operations block deletion and late POST remains invalid after returning", async () => {
  const post = deferred(); let deletes = 0, queries = 0;
  const f = fixture("detail", {
    getGroupRounds: async () => ({ ...roundPage(), can_generate: true, current: {
      group_revision: 0, latest: null, active_operation: null,
      capabilities: { can_send: true, can_regenerate: false, can_select: false, can_discard: false },
    } }),
    sendGroupRound: () => post.promise,
    getGroupRequest: async () => { queries++; throw new Error('[API Error 404] unknown'); },
    deleteGroupSession: async () => { deletes++; },
  });
  f.state.setSessionId(1); f.state.show(); await flush(); f.state.draft.value = 'hello';
  const saving = f.state.command('send'); await f.state.remove(async () => true); assert.equal(deletes, 0);
  f.state.hide(); f.state.show(); await flush();
  post.resolve({ status: 'queued', accepted: { group_revision: 999 } }); await saving; await flush();
  assert.equal(queries, 1); assert.equal(f.state.pending.value.kind, 'send');
  assert.equal(f.state.current.value.group_revision, 0); assert.equal(f.state.submitting.value, false);
  await f.state.remove(async () => true); assert.equal(deletes, 0); f.scope.stop();
});

test("delete waits for initial history and recovery lookup, including after a failed history read", async () => {
  const pending = deferred(); let deletes = 0, fail = false;
  const f = fixture('detail', { getGroupRounds: () => fail ? Promise.reject(new Error('offline')) : pending.promise,
    deleteGroupSession: async () => { deletes++; } });
  f.state.setSessionId(1); f.state.show(); await flush();
  await f.state.remove(async () => true); assert.equal(deletes, 0);
  pending.reject(new Error('offline')); await flush(); fail = true;
  await f.state.remove(async () => true); assert.equal(deletes, 0); f.scope.stop();
});

test("deleting after history recovery is checked clears saved rounds", async () => {
  const f = fixture('detail', { getGroupRounds: async () => roundPage([round(1)]) });
  f.state.setSessionId(1); f.state.show(); await flush();
  await f.state.remove(async () => true);
  assert.equal(f.state.group.value, null); assert.equal(f.state.rounds.value.length, 0);
  assert.deepEqual(f.navigations, ['deleted']); f.scope.stop();
});

test("group creation moveMember reorders members safely and respects boundaries and locks", async () => {
  const pending = deferred();
  const f = fixture("create", { createGroupSession: () => pending.promise });
  f.state.show(); await flush();
  f.state.title.value = "群聊";
  f.state.toggleCharacter(character(1));
  f.state.toggleCharacter(character(2));
  f.state.toggleCharacter(character(3));
  await flush();
  assert.deepEqual(plain(f.state.members.value.map(item => item.character.id)), [1, 2, 3]);

  f.state.moveMember(0, -1);
  f.state.moveMember(2, 1);
  assert.deepEqual(plain(f.state.members.value.map(item => item.character.id)), [1, 2, 3]);

  f.state.moveMember(2, -1);
  assert.deepEqual(plain(f.state.members.value.map(item => item.character.id)), [1, 3, 2]);
  f.state.moveMember(0, 1);
  assert.deepEqual(plain(f.state.members.value.map(item => item.character.id)), [3, 1, 2]);

  const saving = f.state.submit();
  f.state.moveMember(0, 1);
  assert.deepEqual(plain(f.state.members.value.map(item => item.character.id)), [3, 1, 2]);
  pending.resolve(group(60));
  await saving;
  f.scope.stop();
});

test("useGroupSessionDetail updateMemberRoleState updates pre-round base state and reloads unconfirmed candidate state", async () => {
  const sent = [];
  let roundsLoads = 0;
  let candidateLoads = 0;
  let roundPayload = {
    rounds: [],
    total: 0,
    limit: 20,
    offset: 0,
    has_more: false,
    current: { group_revision: 0, latest: null, capabilities: { can_send: true, can_regenerate: false } },
  };
  const f = fixture("detail", {
    getGroupSession: async id => ({
      ...group(id),
      group_revision: 0,
      members: [{ persona_id: 101, member_slot: 1, character: character(1), state: { role_state: { scene: "旧场景", characters: {} } } }],
    }),
    getGroupRounds: async () => {
      roundsLoads += 1;
      return roundPayload;
    },
    getGroupCandidate: async () => {
      candidateLoads += 1;
      return {
        state_preview: {
          candidate_id: 9,
          members: [{ persona_id: 101, role_state: { scene: "新场景", characters: {} } }],
        },
      };
    },
    updateGroupMemberRoleState: async (sid, pid, body) => {
      sent.push({ sid, pid, body });
      return {
        session_id: sid,
        persona_id: pid,
        state: { scene: body.patch.scene || "已改", characters: {} },
        group_revision: body.expected_group_revision + 1,
        candidate_revision: body.observed_candidate_id ? (body.observed_candidate_revision + 1) : null,
      };
    },
  });

  f.state.setSessionId(7);
  f.state.show();
  await flush();

  const baseState = await f.state.updateMemberRoleState(101, { scene: "酒馆" });
  assert.equal(baseState.scene, "酒馆");
  assert.equal(sent[0].body.observed_candidate_id, null);
  assert.equal(f.state.group.value.group_revision, 1);
  assert.equal(f.state.group.value.members[0].state.role_state.scene, "酒馆");

  // 切换到存在未确认候选的分支，验证传入候选版本并刷新轮次与采用状态
  roundPayload = {
    rounds: [{ round_id: 5, round_index: 1, candidate_id: 9, status: "awaiting_confirmation", confirmed: false, user_content: "hi", utterances: [] }],
    total: 1,
    limit: 20,
    offset: 0,
    has_more: false,
    current: {
      group_revision: 2,
      latest: { round_id: 5, candidate_id: 9, candidate_revision: 3 },
      capabilities: { can_send: false, can_regenerate: true },
    },
  };
  await f.state.loadRounds(false, true);
  await flush();
  const beforeRoundsLoads = roundsLoads;
  const beforeCandidateLoads = candidateLoads;

  await f.state.updateMemberRoleState(101, { scene: "屋顶" });
  assert.equal(sent[1].body.expected_group_revision, 2);
  assert.equal(sent[1].body.observed_round_id, 5);
  assert.equal(sent[1].body.observed_candidate_id, 9);
  assert.equal(sent[1].body.observed_candidate_revision, 3);
  assert.ok(roundsLoads > beforeRoundsLoads);
  assert.ok(candidateLoads > beforeCandidateLoads);
  f.scope.stop();
});

test("useGroupSessionDetail releases memberMutating before refreshing rounds/portraits/state after add/leave/restore", async () => {
  let groupRevision = 1;
  let members = [
    { persona_id: 101, slot: 1, is_muted: false, left_at: null, character: { id: 1, name: "甲", avatar_path: "" }, state: { role_state: {} } },
    { persona_id: 102, slot: 2, is_muted: false, left_at: null, character: { id: 2, name: "乙", avatar_path: "" }, state: { role_state: {} } },
  ];
  let roundsLoads = 0;
  let portraitLoads = 0;
  let candidateLoads = 0;
  const f = fixture("detail", {
    getGroupSession: async id => ({
      kind: "group",
      session_id: id,
      title: "test",
      user_nickname: "旅人",
      shared_setting: null,
      group_revision: groupRevision,
      members,
    }),
    getGroupRounds: async () => {
      roundsLoads++;
      return {
        rounds: [{ round_id: 5, round_index: 1, candidate_id: 9, status: "awaiting_confirmation", confirmed: false, user_content: "hi", utterances: [] }],
        total: 1,
        limit: 20,
        offset: 0,
        has_more: false,
        current: {
          group_revision: groupRevision,
          latest: { round_id: 5, candidate_id: 9, candidate_revision: 1, confirmed: false },
          capabilities: { can_send: true, can_regenerate: true, can_select: false, can_discard: true },
        },
      };
    },
    getGroupPortraits: async id => {
      portraitLoads++;
      return {
        session_id: id,
        current: {
          group_revision: groupRevision,
          latest: { round_id: 5, candidate_id: 9, candidate_revision: 1, confirmed: false },
          capabilities: { can_send: true, can_regenerate: true, can_select: false, can_discard: true },
        },
        can_update: true,
        members: members.map(m => ({ persona_id: m.persona_id, portrait_id: null, image_path: "" })),
      };
    },
    getGroupCandidate: async (id, roundId, candidateId) => {
      candidateLoads++;
      return {
        can_generate: true,
        round: { round_id: roundId, selected_candidate_id: candidateId },
        candidate: { candidate_id: candidateId, revision: 1, status: "awaiting_confirmation" },
        current: {
          group_revision: groupRevision,
          latest: { round_id: roundId, candidate_id: candidateId, candidate_revision: 1, confirmed: false },
          capabilities: { can_send: true, can_regenerate: true, can_select: false, can_discard: true },
        },
        utterances: [],
        state_preview: { candidate_id: candidateId, members: members.map(m => ({ persona_id: m.persona_id, affection_score: 0, current_mood: null, role_state: {} })) },
      };
    },
    addGroupMember: async (id, params) => {
      groupRevision += 1;
      members = [
        ...members,
        { persona_id: 103, slot: 3, is_muted: false, left_at: null, character: { id: params.character_id, name: "丙", avatar_path: "" }, state: { role_state: {} } },
      ];
      return { kind: "group", session_id: id, title: "test", user_nickname: "旅人", shared_setting: null, group_revision: groupRevision, members };
    },
    leaveGroupMember: async (id, pid) => {
      groupRevision += 1;
      members = members.map(m => m.persona_id === pid ? { ...m, left_at: "2026-12-09T12:00:00" } : m);
      return { kind: "group", session_id: id, title: "test", user_nickname: "旅人", shared_setting: null, group_revision: groupRevision, members };
    },
  });

  f.state.setSessionId(7);
  f.state.show();
  await flush();
  assert.equal(f.state.current.value.group_revision, 1);

  const beforeRounds = roundsLoads;
  const beforePortraits = portraitLoads;
  const beforeCandidates = candidateLoads;

  const added = await f.state.addMember({ character_id: 3, origin: { mode: "card" } });
  assert.equal(added.members.length, 3);
  assert.equal(f.state.memberMutating.value, false);
  assert.equal(f.state.current.value.group_revision, 2);
  assert.ok(roundsLoads > beforeRounds);
  assert.ok(portraitLoads > beforePortraits);
  assert.ok(candidateLoads > beforeCandidates);

  await f.state.leaveMember(103);
  assert.equal(f.state.current.value.group_revision, 3);
  assert.equal(f.state.memberMutating.value, false);
  f.scope.stop();
});
