const test = require("node:test");
const assert = require("node:assert/strict");
const { ref, effectScope } = require("vue");
const { createLoader } = require("./helpers/load-ts.cjs");

function fixture(t) {
  const storage = new Map();
  let endpoint = "https://one.test";
  let listener;
  let failWrites = false;
  const notices = [];
  const session = ref(1), character = ref(4);
  const load = createLoader({
    mocks: {
      "@/api/config": { getBaseUrl: () => endpoint },
      "@/utils/connectionEvents": { onServerChange: callback => { listener = callback; return () => { listener = null; }; } },
    },
    globals: { uni: {
      getStorageSync: key => storage.get(key),
      setStorageSync: (key, value) => { if (failWrites) throw new Error("full"); storage.set(key, value); },
      showToast: notice => notices.push(notice),
    } },
  });
  const scope = effectScope();
  const book = scope.run(() => load("composables/useStoryKeepsakes.ts").useStoryKeepsakes(session, () => character.value));
  t.after(() => scope.stop());
  return { book, session, character, notices, storage, scope,
    switchServer(value) { endpoint = value; listener(); },
    failStorage() { failWrites = true; },
  };
}
const message = (content = "那就约好，下次一起看海。") => ({ id: 12, role: "assistant", content, status: "done" });

test("keepsakes snapshot completed messages, deduplicate exact candidates and survive edits", t => {
  const { book, session } = fixture(t);
  book.save({ ...message(), id: -1 }, "林间");
  book.save({ ...message(), status: "streaming" }, "林间");
  assert.equal(book.cards.value.length, 0);
  const original = message();
  book.save(original, "林间");
  book.save(original, "林间");
  assert.equal(book.cards.value.length, 1);
  assert.equal(book.isOpen.value, true);
  original.content = "已经改过的回复";
  assert.equal(book.cards.value[0].content, message().content);
  book.save(original, "林间");
  assert.equal(book.cards.value.length, 2);
  assert.notEqual(book.cards.value[0].id, book.cards.value[1].id);
  book.rename(book.cards.value[0].id, " 海边的约定 ");
  session.value = 2;
  assert.equal(book.cards.value.length, 0, "parallel stories never inherit snapshots");
  session.value = 1;
  assert.equal(book.cards.value[0].title, "海边的约定");
  book.remove(book.cards.value[0].id);
  assert.equal(book.cards.value.length, 1);
});

test("palettes follow character identity while collections follow server and story", t => {
  const { book, session, character, switchServer, scope } = fixture(t);
  book.selectPalette("rose");
  book.save(message(), "林间");
  session.value = 2;
  assert.equal(book.paletteId.value, "rose");
  character.value = 5;
  assert.equal(book.paletteId.value, "sage");
  character.value = 4;
  assert.equal(book.paletteId.value, "rose");
  book.isOpen.value = true;
  switchServer("https://two.test");
  assert.equal(book.isOpen.value, false);
  assert.equal(book.cards.value.length, 0);
  assert.equal(book.paletteId.value, "sage");
  session.value = null;
  session.value = 1;
  book.save(message("另一台服务器的片段"), "林间");
  switchServer("https://one.test");
  session.value = null;
  session.value = 1;
  assert.equal(book.cards.value[0].content, message().content);
  assert.equal(book.paletteId.value, "rose");
  scope.stop();
});

test("failed storage writes preserve the previous collection and report failure", t => {
  const { book, failStorage, notices, session, storage } = fixture(t);
  book.save(message(), "林间");
  failStorage();
  book.remove(book.cards.value[0].id);
  book.selectPalette("blue");
  assert.equal(book.cards.value.length, 1);
  assert.equal(book.paletteId.value, "sage");
  assert.equal(notices.at(-1).icon, "none");
  storage.set("story_keepsakes_v1:https://one.test:3", '{broken');
  session.value = 3;
  assert.equal(book.cards.value.length, 0);
  session.value = 1;
  assert.equal(book.cards.value.length, 1);
});

test("useCharacterPalette reads saved palettes, shares state with keepsakes, supports clearPalette and clears on server change", t => {
  const storage = new Map();
  let endpoint = "https://one.test";
  let listener = null;
  let failRemoves = false;
  const notices = [];
  const character = ref(7);
  const load = createLoader({
    mocks: {
      "@/api/config": { getBaseUrl: () => endpoint },
      "@/utils/connectionEvents": { onServerChange: callback => { listener = callback; return () => { listener = null; }; } },
    },
    globals: { uni: {
      getStorageSync: key => storage.get(key),
      setStorageSync: (key, value) => storage.set(key, value),
      removeStorageSync: key => { if (failRemoves) throw new Error("locked"); storage.delete(key); },
      showToast: notice => notices.push(notice),
    } },
  });
  const mod = load("composables/useStoryKeepsakes.ts");
  assert.equal(mod.STORY_PALETTES.length, 6);
  assert.deepEqual(
    [...mod.STORY_PALETTES.map(item => item.id)],
    ["sage", "rose", "blue", "amber", "lilac", "ink"]
  );
  assert.equal(mod.readSavedCharacterPaletteId(7, endpoint), null);

  const scope = effectScope();
  const palette = scope.run(() => mod.useCharacterPalette(() => character.value));
  t.after(() => scope.stop());

  assert.equal(palette.hasCustomPalette.value, false);
  assert.equal(palette.paletteId.value, "sage");
  palette.selectPalette("blue");
  assert.equal(palette.hasCustomPalette.value, true);
  assert.equal(palette.paletteId.value, "blue");
  assert.equal(mod.readSavedCharacterPaletteId(7, endpoint), "blue");
  assert.equal(palette.paletteStyle.value["--story-accent"], "#496f9d");

  palette.selectPalette("lilac");
  assert.equal(palette.paletteId.value, "lilac");
  assert.equal(palette.paletteStyle.value["--story-accent"], "#7c629c");

  failRemoves = true;
  palette.clearPalette();
  assert.equal(palette.hasCustomPalette.value, true);
  assert.equal(palette.paletteId.value, "lilac");
  assert.equal(notices.at(-1).icon, "none");

  failRemoves = false;
  palette.clearPalette();
  assert.equal(palette.hasCustomPalette.value, false);
  assert.equal(palette.paletteId.value, "sage");
  assert.equal(mod.readSavedCharacterPaletteId(7, endpoint), null);

  palette.selectPalette("ink");
  assert.equal(palette.hasCustomPalette.value, true);
  character.value = 8;
  assert.equal(palette.hasCustomPalette.value, false);
  assert.equal(palette.paletteId.value, "sage");
  character.value = 7;
  assert.equal(palette.hasCustomPalette.value, true);
  assert.equal(palette.paletteId.value, "ink");

  endpoint = "https://two.test";
  listener();
  assert.equal(palette.hasCustomPalette.value, false);
  assert.equal(palette.paletteId.value, "sage");
});

test("reader searches only supplied snapshots, preserves order and skips the current card when shuffling", () => {
  const load = createLoader({ mocks: {
    "@/api/config": { getBaseUrl: () => "local" },
    "@/utils/connectionEvents": {},
  } });
  const cards = ref([
    { id: "a", title: "夜航", speaker: "甲", content: "Wind" },
    { id: "b", title: "雨", speaker: "乙", content: "你好" },
    { id: "c", title: "风", speaker: "夜航", content: "午后" },
  ]);
  const reader = load("composables/useStoryKeepsakes.ts").useKeepsakeReader(() => cards.value);
  reader.query.value = " wind ";
  reader.shuffle();
  assert.equal(reader.current.value.id, "a");
  reader.query.value = "夜航";
  assert.equal(reader.entries.value[1].number, 1);
  reader.move(-1);
  assert.equal(reader.current.value.id, "a");
  reader.move(1);
  assert.equal(reader.current.value.id, "c");
  reader.shuffle();
  assert.equal(reader.current.value.id, "a");
  cards.value = [];
  reader.shuffle();
  assert.equal(reader.current.value, undefined);
  assert.equal(reader.entries.value.length, 0);
});

test("cover palettes are cached per page and reloaded after a palette or connection change", t => {
  let endpoint = "one", invalidate, reads = 0;
  const storage = new Map([["character_palette_v1:one:7", '"amber"']]);
  const load = createLoader({
    mocks: {
      "@/api/config": { getBaseUrl: () => endpoint },
      "@/utils/connectionEvents": { onServerChange(fn) { invalidate = fn; return () => { invalidate = null; }; } },
    },
    globals: { uni: { getStorageSync(key) { reads++; return storage.get(key); } } },
  });
  const scope = effectScope();
  t.after(() => scope.stop());
  const covers = scope.run(() => load("composables/useStoryKeepsakes.ts").useCoverPalettes());
  assert.equal(covers.paletteFor(7), "amber");
  assert.equal(covers.coverStyle(7)["--story-accent"], "#90652e");
  assert.equal(reads, 1);
  storage.set("character_palette_v1:one:7", '"rose"');
  covers.refreshPalettes();
  assert.equal(covers.paletteFor(7), "rose");
  endpoint = "two";
  invalidate();
  assert.equal(covers.paletteFor(7), undefined);
  assert.equal(covers.coverStyle(undefined), undefined);
});

test("keepsake reading preserves paragraphs and arithmetic while hiding message markup", () => {
  const { storyReadingText } = createLoader()("utils/chatBubbleContent.ts");
  const text = "<thought>思考\n内容</thought><reply>*他转身。*\n\n“**早安**，2*3*4。”</reply>";
  assert.equal(storyReadingText(text), "他转身。\n\n“早安，2*3*4。”");
  assert.equal(storyReadingText("你好<thought>未完成"), "你好");
});
