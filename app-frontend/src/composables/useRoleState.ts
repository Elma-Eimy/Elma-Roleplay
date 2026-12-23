import { ref, watch, onScopeDispose } from "vue";
import { getBaseUrl } from "@/api/config";
import { getRoleState, updateRoleState } from "@/api/roleStates";
import type { RoleStateSnapshot, RoleStatePatch, ActorState, RoleState } from "@/types/roleState";

const actorFields = ["posture", "clothing", "location", "activity", "holding", "relationship", "feelings", "attitude", "intent", "plans"] as const;

function actorDraft(name: string, state: ActorState = {}) {
  return { name, ...Object.fromEntries(actorFields.map(key => [key, state[key] ?? ""])) as Required<ActorState> };
}

export interface UseRoleStateExternalOptions {
  externalState?: () => RoleState | undefined;
  stateKey?: () => string | number | undefined;
  onSave?: (patch: RoleStatePatch) => Promise<RoleState | null>;
}

export function useRoleState(
  sessionId: () => number | null,
  generating: () => boolean,
  external?: UseRoleStateExternalOptions
) {
  const snapshot = ref<RoleStateSnapshot | null>(null);
  const busy = ref(false);
  const error = ref("");
  const editing = ref(false);
  const scene = ref("");
  const storyTime = ref("");
  const actors = ref<Array<ReturnType<typeof actorDraft>>>([]);
  const newName = ref("");
  let version = 0;
  let disposed = false;
  let stateServer = getBaseUrl();

  const hasExternal = () => external?.externalState?.() !== undefined;
  const currentState = (): RoleState | null => {
    const ext = external?.externalState?.();
    if (ext) return ext;
    return snapshot.value?.state ?? null;
  };

  function reset() {
    version++;
    snapshot.value = null;
    busy.value = false;
    editing.value = false;
    error.value = "";
    scene.value = "";
    storyTime.value = "";
    actors.value = [];
    newName.value = "";
  }
  function message(cause: unknown) {
    const raw = cause instanceof Error ? cause.message : "状态请求失败，请重试";
    return raw.match(/"detail"\s*:\s*"([^"]+)"/)?.[1] || raw;
  }
  async function load() {
    if (hasExternal() || disposed || sessionId() === null || editing.value) return;
    if (stateServer !== getBaseUrl()) { stateServer = getBaseUrl(); reset(); }
    const token = ++version;
    const id = sessionId()!;
    const server = getBaseUrl();
    const valid = () => !disposed && token === version && id === sessionId() && server === getBaseUrl();
    busy.value = true;
    error.value = "";
    try {
      const result = await getRoleState(id);
      if (valid()) snapshot.value = result;
    } catch (cause) {
      if (valid()) error.value = message(cause);
    } finally {
      if (valid()) busy.value = false;
    }
  }
  function beginEdit() {
    const before = currentState();
    if (!before || busy.value || generating()) return;
    if (sessionId() !== null && stateServer !== getBaseUrl()) { void load(); return; }
    scene.value = before.scene || "";
    storyTime.value = before.time || "";
    actors.value = Object.entries(before.characters || {}).map(([name, state]) => actorDraft(name, state));
    newName.value = "";
    error.value = "";
    editing.value = true;
  }
  function addActor() {
    const name = newName.value.trim();
    if (!name || name.length > 50 || actors.value.some(actor => actor.name === name)) {
      error.value = "请填写不重复的角色名称（最多 50 字）。";
      return;
    }
    if (actors.value.length >= 8) { error.value = "最多维护 8 名角色。"; return; }
    actors.value.push(actorDraft(name));
    newName.value = "";
    error.value = "";
  }
  async function cancel() {
    if (busy.value) return;
    editing.value = false;
    error.value = "";
    await load();
  }
  async function save() {
    const before = currentState();
    if (!before || busy.value || !editing.value || generating()) return;
    if (sessionId() !== null && stateServer !== getBaseUrl()) { stateServer = getBaseUrl(); reset(); await load(); return; }
    if (newName.value.trim()) { error.value = "请先添加已填写的人物，或清空角色名称。"; return; }
    const patch: RoleStatePatch = {};
    const nextScene = scene.value.trim();
    if (nextScene !== (before.scene || "")) patch.scene = nextScene || null;
    if (storyTime.value.trim() !== (before.time || "")) patch.time = storyTime.value.trim() || null;
    const updated = Object.fromEntries(actors.value.map(actor => [actor.name, actor]));
    for (const name of new Set([...Object.keys(before.characters || {}), ...Object.keys(updated)])) {
      const fields: { [K in keyof ActorState]?: string | null } = {};
      for (const key of actorFields) {
        const value = updated[name]?.[key].trim() || "";
        if (value !== (before.characters?.[name]?.[key] || "")) fields[key] = value || null;
      }
      if (Object.keys(fields).length) (patch.characters ||= Object.create(null))[name] = fields;
    }
    const token = ++version;
    const id = sessionId();
    const activeKey = external?.stateKey?.();
    const server = getBaseUrl();
    const valid = () => !disposed && token === version && id === sessionId() && activeKey === external?.stateKey?.() && server === getBaseUrl();
    busy.value = true;
    error.value = "";
    try {
      if (hasExternal() && external?.onSave) {
        const nextState = await external.onSave(patch);
        if (valid() && nextState !== null) editing.value = false;
      } else if (snapshot.value && id !== null) {
        const result = await updateRoleState(id, snapshot.value.revision, patch);
        if (valid()) { snapshot.value = result; editing.value = false; }
      }
    } catch (cause) {
      if (valid()) error.value = message(cause) + "；草稿已保留，可取消并重新加载。";
    } finally {
      if (valid()) busy.value = false;
    }
  }
  watch(() => [sessionId(), getBaseUrl()], () => { stateServer = getBaseUrl(); reset(); void load(); }, { immediate: true });
  watch(() => external?.stateKey?.(), () => {
    version++;
    busy.value = false;
    editing.value = false;
    error.value = "";
    scene.value = "";
    storyTime.value = "";
    actors.value = [];
    newName.value = "";
  });
  onScopeDispose(() => { disposed = true; reset(); });
  return { snapshot, busy, error, editing, scene, storyTime, actors, newName, load, beginEdit, addActor, cancel, save };
}
