import { getMockDB, setMockDB } from "../config";
import type { MockDatabase } from "../config";
import type {
  AddGroupMemberParams,
  CreateGroupSessionParams,
  DeleteGroupSessionResponse,
  GetGroupRoundsResponse,
  GetGroupSessionsResponse,
  GroupLastMessageSummary,
  GroupPacing,
  GroupSessionDetail,
  UpdateGroupMemberMuteResponse,
  UpdateGroupSharedSettingResponse,
} from "../../types/groupSessions";

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value));

function resolveGroupLastMessage(db: MockDatabase, group: GroupSessionDetail): GroupLastMessageSummary | null {
  const rounds = db.groupRounds?.[group.session_id];
  if (!rounds?.length) return group.last_message ?? null;
  const latest = [...rounds].sort((a, b) => b.round_index - a.round_index)[0];
  if (!latest) return group.last_message ?? null;
  const lastUtterance = latest.utterances?.[latest.utterances.length - 1];
  if (lastUtterance) {
    return {
      role: "assistant",
      speaker_name: lastUtterance.speaker_name,
      content: lastUtterance.content,
      created_at: lastUtterance.created_at ?? null,
    };
  }
  return {
    role: "user",
    speaker_name: null,
    content: latest.user_mode === "observe" && !latest.user_content.trim() ? "（旁观继续聊）" : latest.user_content,
    created_at: latest.created_at ?? null,
  };
}

export async function unsupportedGroupOperation(sessionId: number): Promise<never> {
  requireGroup(getMockDB(), sessionId);
  throw new Error("离线模式暂不支持群聊生成、候选操作或请求恢复，请连接后端");
}

function requireGroup(db: MockDatabase, sessionId: number): GroupSessionDetail {
  if (db.sessions.some(session => session.id === sessionId)) {
    throw new Error("此操作仅支持群聊");
  }
  const group = db.groupSessions?.find(session => session.session_id === sessionId);
  if (!group) throw new Error("群聊不存在");
  return group;
}

export async function createGroupSession(params: CreateGroupSessionParams): Promise<GroupSessionDetail> {
  if (!Array.isArray(params.members) || params.members.length < 2 || params.members.length > 5) {
    throw new Error("群聊需要 2–5 个 AI 成员");
  }
  const title = (params.title ?? "新的群聊").trim();
  const nickname = (params.user_nickname ?? "用户").trim();
  if (!title || title.length > 50 || !nickname || nickname.length > 50) {
    throw new Error("标题和昵称需要 1–50 字");
  }
  if ((params.shared_setting?.length ?? 0) > 20000) throw new Error("共同设定最多 20000 字");
  const ids = params.members.map(member => member.character_id);
  if (ids.some(id => !Number.isInteger(id) || id <= 0) || new Set(ids).size !== ids.length) {
    throw new Error("成员角色 ID 无效或重复");
  }
  for (const member of params.members) {
    if (member.greeting_content != null && (typeof member.greeting_content !== "string" || member.greeting_content.length > 20000)) throw new Error("开场白最多 20000 字");
    if (member.origin?.mode === "single_snapshot") {
      throw new Error("离线模式暂不支持导入单聊状态与记忆快照");
    }
    if (member.origin?.mode !== "card" || member.origin.session_id != null) {
      throw new Error("原卡起步不能指定来源故事");
    }
  }
  const db = getMockDB();
  const characters = params.members.map(member => {
    const character = db.characters.find(item => item.id === member.character_id);
    if (!character) throw new Error("成员角色不存在");
    return character;
  });
  const groups = db.groupSessions ?? [];
  const sessionId = Math.max(Date.now(), ...db.sessions.map(session => session.id), ...groups.map(group => group.session_id)) + 1;
  const personaId = Math.max(Date.now(), ...db.sessions.map(session => session.persona?.id ?? 0),
    ...groups.flatMap(group => group.members.map(member => member.persona_id))) + 1;
  const now = new Date().toISOString();
  const group: GroupSessionDetail = {
    kind: "group", session_id: sessionId, title, user_nickname: nickname,
    shared_setting: params.shared_setting?.trim() || null,
    pacing: params.pacing ?? "balanced",
    created_at: now, updated_at: now, can_generate: false, group_revision: 0, last_message: null,
    members: characters.map((character, index) => ({
      greeting_content: (() => {
        const member = params.members[index];
        const alternates = character.extensions?.alternate_greetings;
        if (member.greeting_index != null && (!Number.isInteger(member.greeting_index) || member.greeting_index < 0 || !Array.isArray(alternates) || typeof alternates[member.greeting_index] !== "string")) throw new Error("备用开场不存在，请重新选择");
        const raw = member.greeting_content ?? (member.greeting_index != null && Array.isArray(alternates) ? String(alternates[member.greeting_index]) : character.first_mes || "");
        const replace = (_: string, key: string) => key.toLowerCase() === "user" ? nickname : character.name;
        const content = raw.replace(/\{\{\s*(char|user)\s*\}\}/gi, replace)
          .replace(/<\s*(char|character|user)\s*>/gi, replace).replace(/\{\s*\$\s*(char|character|user)\s*\}/gi, replace).trim();
        if (content.length > 20000) throw new Error("开场白最多 20000 字");
        return content || null;
      })(),
      persona_id: personaId + index, slot: index + 1, is_muted: false, left_at: null,
      character: { id: character.id, name: character.name, avatar_path: character.avatar_path ?? null },
      state: { affection_score: 50, current_mood: null, cognition_state: null,
        current_scenario_override: null, role_state: {}, portrait_base: 0 },
      origin: { mode: "card", snapshot_version: 1, captured_at: now,
        source_session_id: null, source_persona_id: null, inherited_memory_count: 0 },
    })),
  };
  setMockDB({ ...db, groupSessions: [...groups, group] });
  return clone(group);
}

export async function getGroupSessions(limit = 20, offset = 0): Promise<GetGroupSessionsResponse> {
  if (!Number.isInteger(limit) || limit < 1 || limit > 100 || !Number.isInteger(offset) || offset < 0) {
    throw new Error("分页参数无效");
  }
  const db = getMockDB();
  const groups = [...(db.groupSessions ?? [])]
    .map(group => ({ ...group, last_message: resolveGroupLastMessage(db, group) }))
    .sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime() || b.session_id - a.session_id);
  const sessions = groups.slice(offset, offset + limit);
  return clone({ sessions, total: groups.length, limit, offset, has_more: offset + sessions.length < groups.length });
}

export async function getGroupSession(sessionId: number): Promise<GroupSessionDetail> {
  const db = getMockDB();
  const group = requireGroup(db, sessionId);
  return clone({ ...group, last_message: resolveGroupLastMessage(db, group) });
}

export async function deleteGroupSession(sessionId: number): Promise<DeleteGroupSessionResponse> {
  const db = getMockDB();
  const group = requireGroup(db, sessionId);
  const groupRounds = { ...db.groupRounds };
  delete groupRounds[sessionId];
  setMockDB({ ...db, groupRounds, groupSessions: db.groupSessions!.filter(session => session.session_id !== sessionId) });
  return { deleted_session_id: sessionId, members_deleted: group.members.length, local_memories_deleted: 0 };
}

export async function updateGroupSessionTitle(sessionId: number, title: string): Promise<{ session_id: number; title: string; updated_at: string }> {
  const cleanTitle = title.trim();
  if (!cleanTitle || cleanTitle.length > 50) {
    throw new Error("标题需要 1–50 字");
  }
  const db = getMockDB();
  const group = requireGroup(db, sessionId);
  const updatedAt = new Date().toISOString();
  const next = (db.groupSessions ?? []).map(item =>
    item.session_id === sessionId ? { ...item, title: cleanTitle, updated_at: updatedAt } : item
  );
  setMockDB({ ...db, groupSessions: next });
  return { session_id: group.session_id, title: cleanTitle, updated_at: updatedAt };
}

export async function updateGroupSessionPacing(
  sessionId: number,
  pacing: GroupPacing
): Promise<{ session_id: number; pacing: GroupPacing; updated_at: string }> {
  if (!["concise", "balanced", "lively"].includes(pacing)) {
    throw new Error("聊天节奏档位无效");
  }
  const db = getMockDB();
  const group = requireGroup(db, sessionId);
  const updatedAt = new Date().toISOString();
  const next = (db.groupSessions ?? []).map(item =>
    item.session_id === sessionId ? { ...item, pacing, updated_at: updatedAt } : item
  );
  setMockDB({ ...db, groupSessions: next });
  return { session_id: group.session_id, pacing, updated_at: updatedAt };
}

export async function updateGroupSharedSetting(
  sessionId: number,
  sharedSetting: string | null
): Promise<UpdateGroupSharedSettingResponse> {
  if (sharedSetting != null && (typeof sharedSetting !== "string" || sharedSetting.length > 20000)) {
    throw new Error("共同设定最多 20000 字");
  }
  const db = getMockDB();
  const group = requireGroup(db, sessionId);
  const clean = sharedSetting != null ? (sharedSetting.trim() || null) : null;
  const updatedAt = new Date().toISOString();
  const next = (db.groupSessions ?? []).map(item =>
    item.session_id === sessionId ? { ...item, shared_setting: clean, updated_at: updatedAt } : item
  );
  setMockDB({ ...db, groupSessions: next });
  return { session_id: group.session_id, shared_setting: clean, updated_at: updatedAt };
}

export async function updateGroupMemberMute(
  sessionId: number,
  personaId: number,
  isMuted: boolean
): Promise<UpdateGroupMemberMuteResponse> {
  if (typeof isMuted !== "boolean") {
    throw new Error("暂离开关必须是布尔值");
  }
  const db = getMockDB();
  const group = requireGroup(db, sessionId);
  const target = group.members.find(member => member.persona_id === personaId);
  if (!target) throw new Error("成员不属于本群或不存在");
  if (target.left_at) throw new Error("已退场成员不能设置暂离状态");
  const updatedAt = new Date().toISOString();
  const next = (db.groupSessions ?? []).map(item =>
    item.session_id === sessionId
      ? {
          ...item,
          updated_at: updatedAt,
          members: item.members.map(member =>
            member.persona_id === personaId ? { ...member, is_muted: isMuted } : member
          ),
        }
      : item
  );
  setMockDB({ ...db, groupSessions: next });
  return { session_id: group.session_id, persona_id: personaId, is_muted: isMuted, updated_at: updatedAt };
}

export async function addGroupMember(
  sessionId: number,
  params: AddGroupMemberParams
): Promise<GroupSessionDetail> {
  if (!Number.isInteger(params.character_id) || params.character_id <= 0) {
    throw new Error("成员角色 ID 必须是正整数");
  }
  if (params.origin?.mode === "single_snapshot") {
    throw new Error("离线模式暂不支持导入单聊状态与记忆快照");
  }
  if (params.origin?.mode !== "card" || params.origin.session_id != null) {
    throw new Error("原卡起步不能指定来源故事");
  }
  const db = getMockDB();
  const group = requireGroup(db, sessionId);
  const activeCount = group.members.filter(member => !member.left_at).length;
  if (activeCount >= 5) {
    throw new Error("群聊最多容纳 5 名当前成员");
  }
  const existing = group.members.find(member => member.character.id === params.character_id);
  if (existing) {
    throw new Error(existing.left_at ? "该角色此前已退场，请从已退场成员中恢复归队" : "该角色已在群聊中");
  }
  const character = db.characters.find(item => item.id === params.character_id);
  if (!character) throw new Error("成员角色不存在");
  const groups = db.groupSessions ?? [];
  const nextPersonaId = Math.max(
    Date.now(),
    ...db.sessions.map(session => session.persona?.id ?? 0),
    ...groups.flatMap(item => item.members.map(member => member.persona_id))
  ) + 1;
  const nextSlot = Math.max(0, ...group.members.map(member => member.slot)) + 1;
  const now = new Date().toISOString();
  const addedMember = {
    persona_id: nextPersonaId,
    slot: nextSlot,
    is_muted: false,
    left_at: null,
    greeting_content: null,
    character: { id: character.id, name: character.name, avatar_path: character.avatar_path ?? null },
    state: {
      affection_score: 50,
      current_mood: null,
      cognition_state: null,
      current_scenario_override: null,
      role_state: {},
      portrait_base: 0,
    },
    origin: {
      mode: "card" as const,
      snapshot_version: 1,
      captured_at: now,
      source_session_id: null,
      source_persona_id: null,
      inherited_memory_count: 0,
    },
  };
  const updatedGroup: GroupSessionDetail = {
    ...group,
    updated_at: now,
    group_revision: (group.group_revision ?? 0) + 1,
    members: [...group.members, addedMember],
  };
  setMockDB({
    ...db,
    groupSessions: groups.map(item => (item.session_id === sessionId ? updatedGroup : item)),
  });
  return clone({ ...updatedGroup, last_message: resolveGroupLastMessage(db, updatedGroup) });
}

export async function leaveGroupMember(sessionId: number, personaId: number): Promise<GroupSessionDetail> {
  const db = getMockDB();
  const group = requireGroup(db, sessionId);
  const target = group.members.find(member => member.persona_id === personaId);
  if (!target) throw new Error("成员不属于本群或不存在");
  if (target.left_at) throw new Error("该成员已退场");
  const activeCount = group.members.filter(member => !member.left_at).length;
  if (activeCount <= 2) throw new Error("群聊至少需要保留 2 名当前成员");
  const now = new Date().toISOString();
  const updatedGroup: GroupSessionDetail = {
    ...group,
    updated_at: now,
    group_revision: (group.group_revision ?? 0) + 1,
    members: group.members.map(member =>
      member.persona_id === personaId ? { ...member, left_at: now, is_muted: false } : member
    ),
  };
  setMockDB({
    ...db,
    groupSessions: (db.groupSessions ?? []).map(item => (item.session_id === sessionId ? updatedGroup : item)),
  });
  return clone({ ...updatedGroup, last_message: resolveGroupLastMessage(db, updatedGroup) });
}

export async function restoreGroupMember(sessionId: number, personaId: number): Promise<GroupSessionDetail> {
  const db = getMockDB();
  const group = requireGroup(db, sessionId);
  const target = group.members.find(member => member.persona_id === personaId);
  if (!target) throw new Error("成员不属于本群或不存在");
  if (!target.left_at) throw new Error("该成员仍在群聊中");
  const activeCount = group.members.filter(member => !member.left_at).length;
  if (activeCount >= 5) throw new Error("群聊最多容纳 5 名当前成员");
  const now = new Date().toISOString();
  const updatedGroup: GroupSessionDetail = {
    ...group,
    updated_at: now,
    group_revision: (group.group_revision ?? 0) + 1,
    members: group.members.map(member =>
      member.persona_id === personaId ? { ...member, left_at: null, is_muted: false } : member
    ),
  };
  setMockDB({
    ...db,
    groupSessions: (db.groupSessions ?? []).map(item => (item.session_id === sessionId ? updatedGroup : item)),
  });
  return clone({ ...updatedGroup, last_message: resolveGroupLastMessage(db, updatedGroup) });
}

export async function getGroupRounds(sessionId: number, limit = 20, offset = 0): Promise<GetGroupRoundsResponse> {
  const db = getMockDB();
  requireGroup(db, sessionId);
  if (!Number.isInteger(limit) || limit < 1 || limit > 100 || !Number.isInteger(offset) || offset < 0) {
    throw new Error("分页参数无效");
  }
  const rounds = [...(db.groupRounds?.[sessionId] ?? [])].sort((a, b) => b.round_index - a.round_index);
  return clone({ rounds: rounds.slice(offset, offset + limit), total: rounds.length, limit, offset,
    has_more: offset + limit < rounds.length });
}
