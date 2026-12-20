import { defineStore } from "pinia";
import { ref, computed, onScopeDispose } from "vue";
import { getBaseUrl } from "@/api/config";
import { onServerChange } from "@/utils/connectionEvents";
import { getCharacters, getCharacter, deleteCharacter } from "@/api/characters";
import type { CharacterDetail, CharacterSummary } from "@/api/characters";
import { getSession } from "@/api/sessions";
import type { PersonaDetail, SessionDetail } from "@/api/sessions";

export const CHARACTER_PAGE_SIZE = 24;

export const usePersonaStore = defineStore("persona", () => {
  let detailVersion = 0;
  let characterVersion = 0;

  function cancelSessionLoad() {
    detailVersion++;
    isLoadingPersona.value = false;
  }
  // ===== 状态变量 =====

  /** 当前选中的角色完整设定详情 */
  const activeCharacter = ref<CharacterDetail | null>(null);

  /** 所有可用的角色简要列表 */
  const characterList = ref<CharacterSummary[]>([]);

  /** 角色列表是否还有下一页、是否已完成首屏加载、是否被修改待刷新 */
  const characterListHasMore = ref(true);
  const characterListLoaded = ref(false);
  const characterListDirty = ref(false);

  /** 当前会话的角色人格状态数据（情绪、好感度、微观认知） */
  const currentPersona = ref<PersonaDetail | null>(null);

  /** 是否正在从后端加载角色列表 */
  const isLoadingCharacters = ref(false);

  /** 是否正在加载人设状态详情 */
  const isLoadingPersona = ref(false);

  /** 按角色保存的玩家名字。没单独设置过的角色使用「用户」。 */
  const NICKNAME_STORAGE_KEY = "user_nicknames_by_character";
  const DEFAULT_NICKNAME = "用户";

  function readNicknameMap(): Record<string, string> {
    const raw = uni.getStorageSync(NICKNAME_STORAGE_KEY);
    if (!raw) return {};
    if (typeof raw === "object") return { ...raw };
    try {
      const parsed = JSON.parse(String(raw));
      return parsed && typeof parsed === "object" ? parsed : {};
    } catch {
      return {};
    }
  }

  const nicknamesByCharacter = ref<Record<string, string>>(readNicknameMap());

  function nicknameFor(characterId: number | null | undefined): string {
    if (characterId == null) return DEFAULT_NICKNAME;
    const saved = nicknamesByCharacter.value[String(characterId)];
    return saved?.trim() || DEFAULT_NICKNAME;
  }

  /** 当前角色对应的玩家名字 */
  const userNickname = computed(() => nicknameFor(activeCharacter.value?.id));

  // ===== 计算属性 (Getters) =====

  const hasActiveCharacter = computed(() => activeCharacter.value !== null);

  const characterName = computed(
    () => activeCharacter.value?.name ?? "Unknown"
  );

  const affectionScore = computed(
    () => currentPersona.value?.affection_score ?? 0
  );

  const currentMood = computed(
    () => currentPersona.value?.current_mood ?? "平静"
  );

  const cognitionState = computed(
    () => currentPersona.value?.cognition_state ?? ""
  );

  /** 返回限制在 0-100 之间的好感度百分比，用于 UI 进度条的长度渲染 */
  const affectionPercent = computed(() =>
    Math.min(100, Math.max(0, affectionScore.value))
  );

  const getCharacterById = computed(() => (id: number) => {
    return characterList.value.find((c) => c.id === id) || null;
  });

  // ===== 操作方法 (Actions) =====

  /** 从后端 API 异步加载角色设定列表 (支持分页与追加模式) */
  async function loadCharacters(limit?: number, offset?: number, append = false) {
    const version = characterVersion;
    const endpoint = getBaseUrl();
    const current = () => version === characterVersion && endpoint === getBaseUrl();
    isLoadingCharacters.value = true;
    try {
      const res = await getCharacters(limit, offset);
      if (!current()) return 0;
      if (!res || !Array.isArray(res.characters)) {
        throw new Error("角色列表响应格式异常");
      }
      const characters = res.characters;
      if (append) {
        const seen = new Set(characterList.value.map((item) => item.id));
        const incoming = characters.filter((item) => !seen.has(item.id));
        characterList.value = [...characterList.value, ...incoming];
        characterListHasMore.value = limit !== undefined ? characters.length >= limit : false;
      } else {
        characterList.value = characters;
        characterListLoaded.value = true;
        characterListDirty.value = false;
        characterListHasMore.value = limit !== undefined ? characters.length >= limit : false;
      }
      return characters.length;
    } catch (e) {
      console.error("Failed to load characters", e);
      return 0;
    } finally {
      if (current()) isLoadingCharacters.value = false;
    }
  }

  /** 标记角色列表需在下次进入时刷新（用于新建或复杂导入后） */
  function markCharacterListDirty() {
    characterListDirty.value = true;
  }

  /** 原地更新列表中指定角色的摘要字段，避免重拉打断分页与滚动位置 */
  function patchCharacterInList(characterId: number, patch: Partial<CharacterSummary>) {
    const idx = characterList.value.findIndex((c) => c.id === characterId);
    if (idx === -1) {
      characterListDirty.value = true;
      return;
    }
    const next = [...characterList.value];
    next[idx] = { ...next[idx], ...patch };
    characterList.value = next;
  }

  /** 按需保证角色列表已加载；未标脏且已有数据时跳过重拉，保留已翻页内容 */
  async function ensureCharactersLoaded(pageSize = CHARACTER_PAGE_SIZE) {
    if (isLoadingCharacters.value) return characterList.value.length;
    if (characterListLoaded.value && !characterListDirty.value && characterList.value.length > 0) {
      return characterList.value.length;
    }
    return loadCharacters(pageSize, 0, false);
  }

  /** 加载下一页角色列表 */
  async function loadMoreCharacters(pageSize = CHARACTER_PAGE_SIZE) {
    if (isLoadingCharacters.value || !characterListHasMore.value) return 0;
    return loadCharacters(pageSize, characterList.value.length, true);
  }

  /** 根据会话 ID 异步加载会话详情与关联的角色设定信息 */
  async function loadSessionDetail(sessionId: number) {
    const version = ++detailVersion;
    const endpoint = getBaseUrl();
    const current = () => version === detailVersion && endpoint === getBaseUrl();
    isLoadingPersona.value = true;
    try {
      const session = await getSession(sessionId);
      if (!current()) return;
      
      // Load full character details to populate activeCharacter
      const fullChar = await getCharacter(session.character.id);
      if (!current()) return;
      currentPersona.value = session.persona;
      activeCharacter.value = fullChar;
    } catch (e) {
      console.error(`Failed to load session ${sessionId} detail`, e);
    } finally {
      if (current()) isLoadingPersona.value = false;
    }
  }

  /** 从完整的详情对象中直接设置活跃角色设定 */
  function setActiveCharacter(character: CharacterDetail) {
    cancelSessionLoad();
    activeCharacter.value = character;
  }

  /** 从 API 直接设置更新本地的角色简要列表 */
  function setCharacterList(list: CharacterSummary[]) {
    characterList.value = list;
  }

  /** 从会话详情的响应中加载设置角色人格状态数据 */
  function setPersonaFromSession(session: SessionDetail) {
    cancelSessionLoad();
    currentPersona.value = session.persona;
  }

  /** 直接更新人设状态数据（例如在聊天收到好感度变化或情绪变动时） */
  function updatePersona(patch: Partial<PersonaDetail>) {
    if (currentPersona.value) {
      currentPersona.value = { ...currentPersona.value, ...patch };
    }
  }

  /**
   * 应用从聊天接口响应中收到的好感度增量与情绪变动。
   * 将好感度最终得分限制在 0 至 100 之间。
   */
  function applyAffectionChange(
    delta: number,
    newScore: number,
    newMood?: string
  ) {
    if (currentPersona.value) {
      currentPersona.value.affection_score = Math.min(100, Math.max(0, newScore));
      if (newMood) {
        currentPersona.value.current_mood = newMood;
      }
    }
  }

  /** 清除当前的活跃角色和人设状态数据（例如在登出或切换角色时） */
  function clearActiveCharacter() {
    cancelSessionLoad();
    activeCharacter.value = null;
    currentPersona.value = null;
  }

  /** 在列表中添加或更新角色简要条目 */
  function upsertCharacterInList(character: CharacterSummary) {
    const idx = characterList.value.findIndex((c) => c.id === character.id);
    if (idx !== -1) {
      characterList.value[idx] = character;
    } else {
      characterList.value.push(character);
    }
  }

  /** 通过 API 删除指定角色设定并从本地同步移除 */
  async function removeCharacterFromList(characterId: number) {
    try {
      await deleteCharacter(characterId);
      characterList.value = characterList.value.filter(
        (c) => c.id !== characterId
      );
      if (activeCharacter.value?.id === characterId) {
        clearActiveCharacter();
      }
    } catch (e) {
      console.error("Failed to delete character", e);
    }
  }

  /** 更新并持久化某个角色眼中的玩家名字 */
  function updateUserNickname(newName: string, characterId?: number | null) {
    const id = characterId ?? activeCharacter.value?.id;
    const trimmed = newName.trim();
    if (id == null || !trimmed) return;
    nicknamesByCharacter.value = {
      ...nicknamesByCharacter.value,
      [String(id)]: trimmed,
    };
    uni.setStorageSync(NICKNAME_STORAGE_KEY, nicknamesByCharacter.value);
  }

  /** 重置整个 Store 的状态变量 */
  function $reset() {
    characterVersion++;
    cancelSessionLoad();
    activeCharacter.value = null;
    characterList.value = [];
    characterListHasMore.value = true;
    characterListLoaded.value = false;
    characterListDirty.value = false;
    currentPersona.value = null;
    isLoadingCharacters.value = false;
    isLoadingPersona.value = false;
  }

  onScopeDispose(onServerChange($reset));

  return {
    // State
    activeCharacter,
    characterList,
    characterListHasMore,
    characterListLoaded,
    characterListDirty,
    currentPersona,
    isLoadingCharacters,
    isLoadingPersona,
    userNickname,
    nicknamesByCharacter,
    nicknameFor,
    // Getters
    hasActiveCharacter,
    characterName,
    affectionScore,
    currentMood,
    cognitionState,
    affectionPercent,
    getCharacterById,
    // Actions
    loadCharacters,
    markCharacterListDirty,
    patchCharacterInList,
    ensureCharactersLoaded,
    loadMoreCharacters,
    loadSessionDetail,
    cancelSessionLoad,
    setActiveCharacter,
    setCharacterList,
    setPersonaFromSession,
    updatePersona,
    applyAffectionChange,
    clearActiveCharacter,
    upsertCharacterInList,
    removeCharacterFromList,
    updateUserNickname,
    $reset,
  };
});
