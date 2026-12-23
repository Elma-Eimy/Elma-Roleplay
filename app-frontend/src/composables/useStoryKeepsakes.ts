import { computed, ref, shallowRef, watch, onScopeDispose } from "vue";
import type { Ref } from "vue";
import type { ChatMessage } from "@/store/chatStore";
import { getBaseUrl } from "@/api/config";
import { onServerChange } from "@/utils/connectionEvents";

export const STORY_PALETTES = [
  { id: "sage", name: "青松", color: "#527c69", soft: "#e8f1ec", mist: "#b6d2c3" },
  { id: "rose", name: "暮玫瑰", color: "#a4556e", soft: "#f7e9ee", mist: "#e0b8c5" },
  { id: "blue", name: "雾蓝", color: "#496f9d", soft: "#e8eff8", mist: "#b6cbe4" },
  { id: "amber", name: "琥珀", color: "#90652e", soft: "#f6eedf", mist: "#dfc9a4" },
  { id: "lilac", name: "丁香", color: "#7c629c", soft: "#f1ecf7", mist: "#cec0e0" },
  { id: "ink", name: "墨玉", color: "#3f5963", soft: "#e7eef0", mist: "#b2c6cd" },
] as const;
export type StoryPaletteId = typeof STORY_PALETTES[number]["id"];
export interface StoryKeepsake {
  id: string;
  messageId: number;
  title: string;
  content: string;
  speaker: string;
  savedAt: string;
}

const readStorageJson = (key: string): unknown => {
  try {
    const raw = uni.getStorageSync(key);
    return typeof raw === "string" && raw ? JSON.parse(raw) : raw;
  } catch {
    return null;
  }
};

export function readSavedCharacterPaletteId(
  characterId: number | null | undefined,
  server = getBaseUrl()
): StoryPaletteId | null {
  if (!characterId) return null;
  const saved = readStorageJson(`character_palette_v1:${server}:${characterId}`);
  return STORY_PALETTES.find(item => item.id === saved)?.id ?? null;
}

export function buildStoryPaletteStyle(id: StoryPaletteId): Record<string, string> {
  const palette = STORY_PALETTES.find(item => item.id === id) || STORY_PALETTES[0];
  return {
    "--story-accent": palette.color,
    "--story-soft": palette.soft,
    "--story-mist": palette.mist,
  };
}

// 首页和画册只读取当前页用到的角色。返回页面或切换服务器时重新取色。
export function useCoverPalettes() {
  const cache = shallowRef(new Map<number, StoryPaletteId | null>());
  const refreshPalettes = () => { cache.value = new Map(); };
  onScopeDispose(onServerChange(refreshPalettes));
  const paletteFor = (id?: number) => {
    if (!id) return undefined;
    if (!cache.value.has(id)) cache.value.set(id, readSavedCharacterPaletteId(id));
    return cache.value.get(id) ?? undefined;
  };
  const coverStyle = (id?: number) => {
    const palette = paletteFor(id);
    return palette ? buildStoryPaletteStyle(palette) : undefined;
  };
  return { paletteFor, coverStyle, refreshPalettes };
}

export function useCharacterPalette(
  characterId: () => number | undefined,
  options: { registerServerChange?: boolean } = {}
) {
  const savedPaletteId = ref<StoryPaletteId | null>(null);
  let endpoint = getBaseUrl();
  const reload = () => {
    endpoint = getBaseUrl();
    savedPaletteId.value = readSavedCharacterPaletteId(characterId(), endpoint);
  };
  const resetForServer = () => {
    savedPaletteId.value = null;
    endpoint = getBaseUrl();
  };
  const selectPalette = (id: StoryPaletteId) => {
    const cid = characterId();
    if (!cid || endpoint !== getBaseUrl() || !STORY_PALETTES.some(item => item.id === id)) return;
    try {
      uni.setStorageSync(`character_palette_v1:${endpoint}:${cid}`, JSON.stringify(id));
      savedPaletteId.value = id;
    } catch {
      uni.showToast({ title: "配色保存失败，请重试", icon: "none" });
    }
  };
  const clearPalette = () => {
    const cid = characterId();
    if (!cid || endpoint !== getBaseUrl()) return;
    try {
      uni.removeStorageSync(`character_palette_v1:${endpoint}:${cid}`);
      savedPaletteId.value = null;
    } catch {
      uni.showToast({ title: "恢复主题配色失败，请重试", icon: "none" });
    }
  };
  watch(characterId, reload, { immediate: true, flush: "sync" });
  if (options.registerServerChange !== false) {
    const unsubscribe = onServerChange(resetForServer);
    onScopeDispose(unsubscribe);
  }
  const paletteId = computed<StoryPaletteId>(() => savedPaletteId.value ?? "sage");
  const hasCustomPalette = computed(() => savedPaletteId.value !== null);
  const paletteStyle = computed(() => buildStoryPaletteStyle(paletteId.value));
  return { savedPaletteId, paletteId, hasCustomPalette, paletteStyle, reload, resetForServer, selectPalette, clearPalette };
}

/** 阅读视图只接收当前故事的收藏快照，不查询历史消息。 */
export function useKeepsakeReader(cards: () => StoryKeepsake[]) {
  const query = ref("");
  const selectedId = ref<string | null>(null);
  const entries = computed(() => {
    const keyword = query.value.trim().toLowerCase();
    const source = cards();
    return source.map((card, index) => ({ card, number: source.length - index }))
      .filter(({ card }) => !keyword || [card.title, card.speaker, card.content]
        .some(text => text.toLowerCase().includes(keyword)));
  });
  const position = computed(() => entries.value.findIndex(({ card }) => card.id === selectedId.value));
  const current = computed(() => entries.value[position.value]?.card);
  const move = (step: -1 | 1) => {
    if (!current.value) return;
    const target = entries.value[position.value + step];
    if (target) selectedId.value = target.card.id;
  };
  const shuffle = () => {
    const count = entries.value.length;
    if (!count) return;
    const index = position.value;
    const next = index < 0 ? Math.floor(Math.random() * count)
      : (index + 1 + Math.floor(Math.random() * (count - 1))) % count;
    selectedId.value = entries.value[next].card.id;
  };
  return { query, selectedId, entries, position, current, move, shuffle };
}

export function useStoryKeepsakes(sessionId: Ref<number | null>, characterId: () => number | undefined) {
  const cards = ref<StoryKeepsake[]>([]);
  const isOpen = ref(false);
  let endpoint = getBaseUrl();
  const cardKey = () => `story_keepsakes_v1:${endpoint}:${sessionId.value}`;
  const paletteState = useCharacterPalette(characterId, { registerServerChange: false });
  const reload = () => {
    endpoint = getBaseUrl();
    const raw = sessionId.value === null ? null : readStorageJson(cardKey());
    cards.value = Array.isArray(raw) ? raw.filter((card): card is StoryKeepsake =>
      card && typeof card.id === "string" && Number.isInteger(card.messageId) && card.messageId > 0 &&
      typeof card.title === "string" && typeof card.content === "string" &&
      typeof card.speaker === "string" && typeof card.savedAt === "string") : [];
    paletteState.reload();
  };
  const persistCards = (next: StoryKeepsake[]) => {
    if (sessionId.value === null || endpoint !== getBaseUrl()) return false;
    try {
      uni.setStorageSync(cardKey(), JSON.stringify(next));
      cards.value = next;
      return true;
    } catch {
      uni.showToast({ title: "保存失败，请检查本机存储空间", icon: "none" });
      return false;
    }
  };
  const save = (message: ChatMessage, speaker: string) => {
    if (message.id <= 0 || !message.content.trim() ||
        (message.status && message.status !== "done")) return;
    // 以消息 ID 和原文区分收藏，后续编辑不改动已经保存的片段。
    if (cards.value.some(card => card.messageId === message.id && card.content === message.content)) {
      isOpen.value = true;
      return;
    }
    const savedAt = new Date().toISOString();
    const card: StoryKeepsake = {
      id: `${message.id}:${savedAt}:${Math.random().toString(36).slice(2)}`,
      messageId: message.id,
      title: "值得记住的这一刻",
      content: message.content,
      speaker,
      savedAt,
    };
    if (persistCards([card, ...cards.value])) {
      uni.showToast({ title: "已收藏到故事回忆册", icon: "none" });
    }
  };
  const rename = (id: string, title: string) => persistCards(cards.value.map(card =>
    card.id === id ? { ...card, title: title.trim().slice(0, 40) || "值得记住的这一刻" } : card));
  const remove = (id: string) => persistCards(cards.value.filter(card => card.id !== id));
  watch([sessionId, characterId], () => { isOpen.value = false; reload(); }, { immediate: true, flush: "sync" });
  const unsubscribe = onServerChange(() => {
    isOpen.value = false;
    cards.value = [];
    endpoint = getBaseUrl();
    paletteState.resetForServer();
  });
  onScopeDispose(unsubscribe);
  return {
    cards,
    paletteId: paletteState.paletteId,
    hasCustomPalette: paletteState.hasCustomPalette,
    paletteStyle: paletteState.paletteStyle,
    isOpen,
    save,
    rename,
    remove,
    selectPalette: paletteState.selectPalette,
    clearPalette: paletteState.clearPalette,
  };
}
