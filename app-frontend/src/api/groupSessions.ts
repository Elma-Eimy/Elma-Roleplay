import { getBaseUrl, getHeaders, request, USE_MOCK } from "./config";
import { receiveGroupStream } from "./chatStream";
import { createCancellation } from "../utils/cancellation";
import type { Cancellation } from "../utils/cancellation";
import type { GroupStreamCallbacks } from "../utils/chatStreamProtocol";
import * as mock from "./mock/groupSessions";
import type {
  CreateGroupSessionParams,
  GroupSessionDetail,
  GetGroupSessionsResponse,
  DeleteGroupSessionResponse,
  GetGroupRoundsResponse,
  GroupRequestResolution,
  SendGroupRoundParams, RegenerateGroupRoundParams, GroupRoundCommand, GroupCandidateCommand,
  GroupAcceptedOperation, GetGroupRequestResponse, GetGroupCandidatesResponse, GetGroupCandidateResponse,
  GroupPortraitsResponse, GroupPortraitChange, UpdateGroupTitleResponse, GroupPacing, UpdateGroupPacingResponse,
  UpdateGroupSharedSettingResponse, UpdateGroupMemberMuteResponse, AddGroupMemberParams,
  GroupRoleStateUpdateParams, GroupRoleStateUpdateResponse, DeleteGroupMemoryResponse,
} from "../types/groupSessions";

export async function createGroupSession(params: CreateGroupSessionParams): Promise<GroupSessionDetail> {
  if (USE_MOCK) return mock.createGroupSession(params);
  return request<GroupSessionDetail>("/group-sessions", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export async function getGroupSessions(limit = 20, offset = 0): Promise<GetGroupSessionsResponse> {
  if (USE_MOCK) return mock.getGroupSessions(limit, offset);
  return request<GetGroupSessionsResponse>(`/group-sessions?limit=${limit}&offset=${offset}`);
}

export async function getGroupSession(sessionId: number): Promise<GroupSessionDetail> {
  if (USE_MOCK) return mock.getGroupSession(sessionId);
  return request<GroupSessionDetail>(`/group-sessions/${sessionId}`);
}

export async function deleteGroupSession(sessionId: number): Promise<DeleteGroupSessionResponse> {
  if (USE_MOCK) return mock.deleteGroupSession(sessionId);
  return request<DeleteGroupSessionResponse>(`/group-sessions/${sessionId}/delete`, { method: "POST" });
}

export async function updateGroupSessionTitle(sessionId: number, title: string): Promise<UpdateGroupTitleResponse> {
  if (USE_MOCK) return mock.updateGroupSessionTitle(sessionId, title);
  return request<UpdateGroupTitleResponse>(`/group-sessions/${sessionId}/title`, {
    method: "PUT",
    body: JSON.stringify({ title }),
  });
}

export async function updateGroupSessionPacing(sessionId: number, pacing: GroupPacing): Promise<UpdateGroupPacingResponse> {
  if (USE_MOCK) return mock.updateGroupSessionPacing(sessionId, pacing);
  return request<UpdateGroupPacingResponse>(`/group-sessions/${sessionId}/pacing`, {
    method: "PUT",
    body: JSON.stringify({ pacing }),
  });
}

export async function updateGroupSharedSetting(
  sessionId: number,
  sharedSetting: string | null
): Promise<UpdateGroupSharedSettingResponse> {
  if (USE_MOCK) return mock.updateGroupSharedSetting(sessionId, sharedSetting);
  return request<UpdateGroupSharedSettingResponse>(`/group-sessions/${sessionId}/shared-setting`, {
    method: "PUT",
    body: JSON.stringify({ shared_setting: sharedSetting }),
  });
}

export async function updateGroupMemberMute(
  sessionId: number,
  personaId: number,
  isMuted: boolean
): Promise<UpdateGroupMemberMuteResponse> {
  if (USE_MOCK) return mock.updateGroupMemberMute(sessionId, personaId, isMuted);
  return request<UpdateGroupMemberMuteResponse>(`/group-sessions/${sessionId}/members/${personaId}/mute`, {
    method: "PUT",
    body: JSON.stringify({ is_muted: isMuted }),
  });
}

export async function addGroupMember(
  sessionId: number,
  params: AddGroupMemberParams
): Promise<GroupSessionDetail> {
  if (USE_MOCK) return mock.addGroupMember(sessionId, params);
  return request<GroupSessionDetail>(`/group-sessions/${sessionId}/members`, {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export async function leaveGroupMember(sessionId: number, personaId: number): Promise<GroupSessionDetail> {
  if (USE_MOCK) return mock.leaveGroupMember(sessionId, personaId);
  return request<GroupSessionDetail>(`/group-sessions/${sessionId}/members/${personaId}/leave`, {
    method: "POST",
  });
}

export async function restoreGroupMember(sessionId: number, personaId: number): Promise<GroupSessionDetail> {
  if (USE_MOCK) return mock.restoreGroupMember(sessionId, personaId);
  return request<GroupSessionDetail>(`/group-sessions/${sessionId}/members/${personaId}/restore`, {
    method: "POST",
  });
}

export async function getGroupRounds(sessionId: number, limit = 20, offset = 0): Promise<GetGroupRoundsResponse> {
  if (USE_MOCK) return mock.getGroupRounds(sessionId, limit, offset);
  return request<GetGroupRoundsResponse>(`/group-sessions/${sessionId}/rounds?limit=${limit}&offset=${offset}`);
}

export async function sendGroupRound(sessionId: number, params: SendGroupRoundParams): Promise<GroupAcceptedOperation> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/rounds`, { method: "POST", body: JSON.stringify(params) });
}

export async function regenerateGroupRound(sessionId: number, roundId: number, params: RegenerateGroupRoundParams): Promise<GroupAcceptedOperation> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/rounds/${roundId}/regenerate`, { method: "POST", body: JSON.stringify(params) });
}

export async function resumeGroupRound(sessionId: number, roundId: number, params: GroupCandidateCommand): Promise<GroupAcceptedOperation> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/rounds/${roundId}/resume`, { method: "POST", body: JSON.stringify(params) });
}

export async function selectGroupCandidate(sessionId: number, roundId: number, params: GroupCandidateCommand): Promise<GroupAcceptedOperation> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/rounds/${roundId}/select-candidate`, { method: "POST", body: JSON.stringify(params) });
}

export async function discardGroupRound(sessionId: number, roundId: number, params: GroupRoundCommand): Promise<GroupAcceptedOperation> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/rounds/${roundId}/discard`, { method: "POST", body: JSON.stringify(params) });
}

export async function getGroupRequest(sessionId: number, requestId: string): Promise<GetGroupRequestResponse> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/requests/${encodeURIComponent(requestId)}`);
}

export async function resolveGroupRequest(
  sessionId: number, requestId: string, expectedRevision: number
): Promise<GroupRequestResolution> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/requests/${encodeURIComponent(requestId)}/resolve`, {
    method: "POST", body: JSON.stringify({ expected_group_revision: expectedRevision }),
  });
}

export function buildGroupRequestStreamPath(sessionId: number, requestId: string): string {
  return `/group-sessions/${sessionId}/requests/${encodeURIComponent(requestId)}/stream`;
}

export async function subscribeGroupRequestStream(
  sessionId: number,
  requestId: string,
  callbacks: GroupStreamCallbacks,
  cancellation: Cancellation = createCancellation()
): Promise<void> {
  if (cancellation.cancelled) return;
  if (USE_MOCK) {
    callbacks.event({ event: "fallback", reason: "mock" });
    return;
  }
  const baseUrl = typeof getBaseUrl === "function" ? getBaseUrl().replace(/\/$/, "") : "";
  const headers = typeof getHeaders === "function"
    ? getHeaders({ Accept: "text/event-stream" })
    : { Accept: "text/event-stream" };
  await receiveGroupStream(
    `${baseUrl}${buildGroupRequestStreamPath(sessionId, requestId)}`,
    headers,
    callbacks,
    cancellation
  );
}

export async function cancelGroupOperation(sessionId: number, operationId: number): Promise<GetGroupRequestResponse> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/operations/${operationId}/cancel`, { method: "POST" });
}

export async function getGroupCandidates(sessionId: number, roundId: number, limit = 20, offset = 0): Promise<GetGroupCandidatesResponse> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/rounds/${roundId}/candidates?limit=${limit}&offset=${offset}`);
}

export async function getGroupCandidate(sessionId: number, roundId: number, candidateId: number): Promise<GetGroupCandidateResponse> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/rounds/${roundId}/candidates/${candidateId}`);
}

export async function getGroupPortraits(sessionId: number): Promise<GroupPortraitsResponse> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/portraits`);
}

export async function setGroupPortrait(sessionId: number, personaId: number, body: GroupPortraitChange) {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request(`/group-sessions/${sessionId}/members/${personaId}/portrait`, { method: "PUT", body: JSON.stringify(body) });
}

export async function compileGroupMemberPrompt(sessionId: number, personaId: number): Promise<import("@/types/groupSessions").GroupPromptPreview> {
  if (USE_MOCK) throw new Error("演示模式不生成提示词预览");
  return request(`/group-sessions/${sessionId}/members/${personaId}/compile_prompt`);
}


export async function getGroupMemberMemories(sessionId: number, personaId: number,
  options: import("@/types/memories").GetSessionMemoriesParams = {}): Promise<import("@/types/memories").GetSessionMemoriesResponse> {
  if (USE_MOCK) throw new Error("演示模式没有群聊成员记忆");
  const query = [`q=${encodeURIComponent(options.q || '')}`, `scope=${options.scope || 'all'}`,
    `status=${options.status || 'active'}`, `limit=${options.limit ?? 20}`, `offset=${options.offset ?? 0}`];
  return request(`/group-sessions/${sessionId}/members/${personaId}/memories?${query.join('&')}`);
}

export async function updateGroupMemberRoleState(
  sessionId: number,
  personaId: number,
  body: GroupRoleStateUpdateParams
): Promise<GroupRoleStateUpdateResponse> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request<GroupRoleStateUpdateResponse>(`/group-sessions/${sessionId}/members/${personaId}/role-state`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

export async function updateGroupMemberMemory(
  sessionId: number,
  personaId: number,
  cardId: number,
  content: string
): Promise<import("@/types/memories").MemoryUpdateResponse> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request<import("@/types/memories").MemoryUpdateResponse>(
    `/group-sessions/${sessionId}/members/${personaId}/memories/${cardId}`,
    {
      method: "PUT",
      body: JSON.stringify({ content }),
    }
  );
}

export async function deleteGroupMemberMemory(
  sessionId: number,
  personaId: number,
  cardId: number
): Promise<DeleteGroupMemoryResponse> {
  if (USE_MOCK) return mock.unsupportedGroupOperation(sessionId);
  return request<DeleteGroupMemoryResponse>(
    `/group-sessions/${sessionId}/members/${personaId}/memories/${cardId}/delete`,
    { method: "POST" }
  );
}
