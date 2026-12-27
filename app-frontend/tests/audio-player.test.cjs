const test = require("node:test");
const assert = require("node:assert/strict");
const { createPinia, setActivePinia } = require("pinia");
const { createLoader, deferred } = require("./helpers/load-ts.cjs");

function fixture(t, platform = "H5") {
  setActivePinia(createPinia());
  const syntheses = [], downloads = [], played = [], toasts = [];
  let loading = 0;
  const audio = {
    onPlay() {}, onEnded() {}, onStop() {}, onError() {}, stop() {},
    play() { played.push(this.src); },
  };
  const load = createLoader({ platform, mocks: {
    "@/api/chat": { generateTTS() {
      const pending = deferred();
      syntheses.push(pending);
      return pending.promise;
    } },
    "@/api/config": { getBaseUrl: () => "https://a.invalid", getHeaders: () => ({}) },
    "@/api/sessions": { updateMessage: async () => ({}), switchCandidate: async () => ({}) },
    "./chatSettingsStore": { useChatSettingsStore: () => ({ activateSession() {}, $reset() {} }) },
    "./personaStore": { usePersonaStore: () => ({}) },
  }, globals: { uni: {
    createInnerAudioContext: () => audio,
    showLoading() { loading++; }, hideLoading() { loading--; },
    showToast(value) { toasts.push(value); },
    downloadFile(options) {
      const task = { ...options, abort() { this.aborted = true; } };
      downloads.push(task);
      return task;
    },
  } } });
  const store = load("store/chatStore.ts").useChatStore();
  store.setActiveSession(1);
  store.setHistory([{ id: 10, role: "assistant", content: "old", candidates: [
    { id: 10, content: "old" }, { id: 11, content: "other", audio_path: "/audio/other.mp3" },
  ] }]);
  t.after(() => store.$dispose());
  return { store, message: store.messages[0], player: load("composables/useAudioPlayer.ts").useAudioPlayer(),
    downloads, syntheses, played, toasts, get loading() { return loading; } };
}

for (const platform of ["H5", "MP-WEIXIN", "APP-PLUS"]) {
  test(`${platform} ignores old synthesis when an edited message is read again`, async t => {
    const f = fixture(t, platform);
    const first = f.player.playMessageTTS(f.message);
    await f.store.editMessage(10, "new");
    const second = f.player.playMessageTTS(f.message);
    f.syntheses[0].resolve({ audio_url: "/audio/old.mp3" });
    await first;
    assert.equal(f.loading, 1);
    assert.equal(f.downloads.length, 0);
    assert.equal(f.message.audio_path, null);
    f.syntheses[1].resolve({ audio_url: "/audio/new.mp3" });
    await second;
    assert.equal(f.loading, 0);
    assert.equal(f.message.audio_path, "/audio/new.mp3");
    f.downloads[0].success({ statusCode: 200, tempFilePath: "new" });
    assert.deepEqual(f.played, ["new"]);
    await f.store.switchActiveCandidate(10, 11);
    assert.equal(f.message.audio_path, "/audio/other.mp3");
    await f.store.switchActiveCandidate(11, 10);
    assert.equal(f.message.content, "new");
    assert.equal(f.message.audio_path, "/audio/new.mp3");
  });
}

test("editing cancels old audio downloads and clears the matching candidate snapshot", async t => {
  const f = fixture(t);
  f.message.audio_path = f.message.candidates[0].audio_path = "/audio/old.mp3";
  await f.player.playMessageTTS(f.message);
  await f.store.editMessage(10, "edited");
  assert.equal(f.message.audio_path, null);
  assert.equal(f.message.candidates[0].audio_path, null);
  assert.equal(f.downloads[0].aborted, true);
  const next = f.player.playMessageTTS(f.message);
  f.syntheses[0].resolve({ audio_url: "/audio/latest.mp3" });
  await next;
  f.downloads[0].success({ statusCode: 200, tempFilePath: "stale" });
  assert.deepEqual(f.played, []);
  f.player.stopMessageTTS();
  assert.equal(f.downloads[1].aborted, true);
});

test("late synthesis conflicts do not dismiss the new request or show stale errors", async t => {
  const f = fixture(t);
  const stale = f.player.playMessageTTS(f.message);
  await f.store.editMessage(10, "edited");
  const latest = f.player.playMessageTTS(f.message);
  f.syntheses[0].reject(new Error("[API Error 409] stale"));
  await stale;
  assert.equal(f.loading, 1);
  assert.deepEqual(f.toasts, []);
  f.syntheses[1].reject(new Error("[API Error 409] current"));
  await latest;
  assert.equal(f.loading, 0);
  assert.equal(f.toasts[0].title, "[API Error 409] current");
  assert.equal(f.downloads.length, 0);
});

for (const change of ["candidate", "session", "stop"]) {
  test(`pending synthesis cannot write or play after ${change}`, async t => {
    const f = fixture(t);
    const pending = f.player.playMessageTTS(f.message);
    if (change === "candidate") await f.store.switchActiveCandidate(10, 11);
    else if (change === "session") f.store.setActiveSession(2);
    else f.player.stopMessageTTS();
    assert.equal(f.loading, 0);
    f.syntheses[0].resolve({ audio_url: "/audio/stale.mp3" });
    await pending;
    assert.equal(f.loading, 0);
    assert.equal(f.downloads.length, 0);
    assert.equal(f.message.audio_path, change === "candidate" ? "/audio/other.mp3" : undefined);
    assert.deepEqual(f.toasts, []);
  });
}
