const test = require("node:test");
const assert = require("node:assert/strict");
const { createPinia, setActivePinia } = require("pinia");
const { createLoader, deferred } = require("./helpers/load-ts.cjs");

test("getAvatarUrl resolves original, card and sm variants safely", () => {
  const load = createLoader({
    mocks: {
      "./config": {
        request: async () => ({}),
        getBaseUrl: () => "https://example.invalid",
        DEFAULT_HEADERS: {},
        USE_MOCK: false,
        getMockDB: () => ({}),
        setMockDB: () => {},
        getHeaders: () => ({}),
      },
      "../utils/lorebookDisplay": { resolveCharacterLorebookRefs: () => [] },
      "../utils/characterCard": { getCardMetadata: () => ({ creator: "" }) },
    },
  });
  const api = load("api/characters.ts");

  assert.equal(api.getAvatarUrl(""), api.DEFAULT_AVATAR_URL);
  assert.equal(
    api.getAvatarUrl("assets/avatars/card_abc.png"),
    "https://example.invalid/assets/avatars/card_abc.png",
  );
  assert.equal(
    api.getAvatarUrl("assets/avatars/card_abc.png", "card"),
    "https://example.invalid/assets/avatar-thumbs/card/card_abc.png",
  );
  assert.equal(
    api.getAvatarUrl("assets/avatars/portrait 1.png", "sm"),
    "https://example.invalid/assets/avatar-thumbs/sm/portrait%201.png",
  );
  assert.equal(
    api.getAvatarUrl("blob:https://example.invalid/123", "card"),
    "blob:https://example.invalid/123",
  );
  assert.equal(
    api.getAvatarUrl("data:image/png;base64,AAAA", "sm"),
    "data:image/png;base64,AAAA",
  );
});

test("avatarImage fallback chain and loaded URL cache handle fallbacks and eviction", () => {
  const load = createLoader();
  const helper = load("utils/avatarImage.ts");
  helper.clearLoadedAvatars();

  assert.equal(
    helper.deriveOriginalAvatarFallback("https://host/assets/avatar-thumbs/card/abc.png"),
    "https://host/assets/avatars/abc.png",
  );
  assert.equal(helper.deriveOriginalAvatarFallback("https://host/assets/avatars/abc.png"), null);

  assert.deepEqual(
    [...helper.resolveAvatarFallbackChain("https://host/assets/avatar-thumbs/sm/abc.png")],
    [
      "https://host/assets/avatar-thumbs/sm/abc.png",
      "https://host/assets/avatars/abc.png",
      "/static/logo.png",
    ],
  );
  assert.deepEqual(
    [...helper.resolveAvatarFallbackChain("https://host/assets/avatars/abc.png")],
    ["https://host/assets/avatars/abc.png", "/static/logo.png"],
  );
  assert.deepEqual([...helper.resolveAvatarFallbackChain("")], ["/static/logo.png"]);

  for (let i = 0; i < 1005; i++) {
    helper.markAvatarLoaded(`https://host/assets/avatar-thumbs/sm/${i}.png`);
  }
  assert.equal(helper.hasLoadedAvatar("https://host/assets/avatar-thumbs/sm/0.png"), false);
  assert.equal(helper.hasLoadedAvatar("https://host/assets/avatar-thumbs/sm/1004.png"), true);
});

test("personaStore preserves paginated list across visits, deduplicates appends and respects dirty/patch", async (t) => {
  setActivePinia(createPinia());
  const storage = new Map();
  let serverUrl = "https://server-a.invalid";
  let listeners = [];
  const fetchCalls = [];
  const responses = [];

  const load = createLoader({
    mocks: {
      "@/api/config": { getBaseUrl: () => serverUrl },
      "@/utils/connectionEvents": {
        onServerChange(fn) {
          listeners.push(fn);
          return () => {
            listeners = listeners.filter((item) => item !== fn);
          };
        },
      },
      "@/api/characters": {
        getCharacters: async (limit, offset) => {
          fetchCalls.push({ limit, offset });
          return responses.shift() || { characters: [] };
        },
        getCharacter: async () => ({}),
        deleteCharacter: async () => ({}),
      },
      "@/api/sessions": { getSession: async () => ({}) },
    },
    globals: {
      uni: {
        getStorageSync: (k) => storage.get(k),
        setStorageSync: (k, v) => storage.set(k, v),
      },
    },
  });

  const storeModule = load("store/personaStore.ts");
  const persona = storeModule.usePersonaStore();
  t.after(() => persona.$dispose());

  // 首次 ensure 加载第一页；二次 ensure 不重复请求也不重置。
  responses.push({
    characters: [
      { id: 1, name: "A", avatar_path: "a.png", description: "d1" },
      { id: 2, name: "B", avatar_path: "b.png", description: "d2" },
    ],
  });
  await persona.ensureCharactersLoaded(2);
  assert.equal(fetchCalls.length, 1);
  assert.equal(persona.characterListHasMore, true);

  await persona.ensureCharactersLoaded(2);
  assert.equal(fetchCalls.length, 1);
  assert.equal(persona.characterList.length, 2);

  // 追加下一页并去重 id=2，不满 pageSize 后停止继续翻页。
  responses.push({
    characters: [
      { id: 2, name: "B-dup", avatar_path: "b.png", description: "d2" },
      { id: 3, name: "C", avatar_path: "c.png", description: "d3" },
    ],
  });
  // 注：3 条结果中只有 2 条，因 responses 返回 2 条 (=pageSize) 暂保持 hasMore=true，再请求一次返回 1 条即终止。
  await persona.loadMoreCharacters(2);
  assert.deepEqual(
    [...persona.characterList.map((c) => c.id)],
    [1, 2, 3],
  );
  responses.push({ characters: [] });
  await persona.loadMoreCharacters(2);
  assert.equal(persona.characterListHasMore, false);
  await persona.loadMoreCharacters(2);
  assert.equal(fetchCalls.length, 3);

  // 原地 patch 保留分页与顺序，不标脏；修改不存在 ID 时才标脏。
  persona.patchCharacterInList(2, { avatar_path: "b_new.png", name: "B2" });
  assert.equal(persona.characterList[1].avatar_path, "b_new.png");
  assert.equal(persona.characterListDirty, false);
  await persona.ensureCharactersLoaded(2);
  assert.equal(fetchCalls.length, 3);

  // 显式标脏后下次 ensure 才会重拉第一页。
  persona.markCharacterListDirty();
  const pending = deferred();
  responses.push({ characters: [{ id: 10, name: "New", avatar_path: "", description: "" }] });
  void pending;
  await persona.ensureCharactersLoaded(2);
  assert.equal(fetchCalls.length, 4);
  assert.deepEqual(
    [...persona.characterList.map((c) => c.id)],
    [10],
  );
  assert.equal(persona.characterListHasMore, false);

  // 切服回调重置所有分页缓存标记。
  serverUrl = "https://server-b.invalid";
  listeners.forEach((fn) => fn());
  assert.equal(persona.characterList.length, 0);
  assert.equal(persona.characterListLoaded, false);
  assert.equal(persona.characterListHasMore, true);
});
