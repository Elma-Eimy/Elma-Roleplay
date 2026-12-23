/**
 * 群聊详情页的纯视图判定与动作装配函数。
 * 保持无 Vue/uni 运行时副作用，供页面、轮次列表组件和离线单测复用。
 */

import type {
  GroupCurrentState,
  GroupLiveStage,
  GroupLiveUtterance,
  GroupOperationKind,
  GroupPacing,
  GroupRound,
  GroupSessionMember,
  GroupUtterance,
} from "../types/groupSessions";

export const GROUP_MIN_MEMBERS = 2;
export const GROUP_MAX_MEMBERS = 5;

export function getActiveGroupMembers<T extends Pick<GroupSessionMember, "left_at">>(
  members: ReadonlyArray<T>
): T[] {
  return members.filter((member) => !member.left_at);
}

export function getArchivedGroupMembers<T extends Pick<GroupSessionMember, "left_at">>(
  members: ReadonlyArray<T>
): T[] {
  return members.filter((member) => !!member.left_at);
}

export function areAllActiveGroupMembersMuted(
  members: ReadonlyArray<Pick<GroupSessionMember, "left_at" | "is_muted">>
): boolean {
  const active = getActiveGroupMembers(members);
  return active.length > 0 && active.every((member) => !!member.is_muted);
}

export interface GroupPacingOption {
  value: GroupPacing;
  label: string;
  shortLabel: string;
  description: string;
}

export const GROUP_PACING_OPTIONS: ReadonlyArray<GroupPacingOption> = [
  { value: "concise", label: "简短收口", shortLabel: "简短", description: "成员发言 1–2 条后，通常就轮到你" },
  { value: "balanced", label: "自然节奏", shortLabel: "自然", description: "根据对话进展决定何时轮到你" },
  { value: "lively", label: "爱接茬多聊", shortLabel: "热闹", description: "有话题可接时，成员可以多聊几条，通常为 3–6 条" },
];

export function resolveGroupPacing(pacing?: GroupPacing | string | null): GroupPacing {
  if (pacing === "concise" || pacing === "balanced" || pacing === "lively") return pacing;
  return "balanced";
}

export function resolveGroupPacingLabel(pacing?: GroupPacing | string | null, compact = false): string {
  const normalized = resolveGroupPacing(pacing);
  const found = GROUP_PACING_OPTIONS.find(item => item.value === normalized) || GROUP_PACING_OPTIONS[1];
  return compact ? found.shortLabel : found.label;
}

export function nextGroupPacing(pacing?: GroupPacing | string | null): GroupPacing {
  const current = resolveGroupPacing(pacing);
  const index = GROUP_PACING_OPTIONS.findIndex(item => item.value === current);
  return GROUP_PACING_OPTIONS[(index + 1) % GROUP_PACING_OPTIONS.length].value;
}

export function canObserveGroupRound(input: { canSend: boolean; roundCount: number; hasGreetings: boolean }): boolean {
  return !!input.canSend && (input.roundCount > 0 || !!input.hasGreetings);
}

export function isObserveGroupRound(round: Pick<GroupRound, "user_mode" | "user_content">): boolean {
  return round.user_mode === "observe" || !round.user_content.trim();
}

export function canEditGroupMemberState(input: {
  useMock: boolean;
  operationBusy: boolean;
  loading: boolean;
  deleting: boolean;
  historyStale: boolean;
  hasAdoptedStateView: boolean;
  memberArchived?: boolean;
  current: GroupCurrentState | null;
  rounds: ReadonlyArray<GroupRound>;
}): boolean {
  if (
    input.useMock
    || input.operationBusy
    || input.loading
    || input.deleting
    || input.historyStale
    || !input.hasAdoptedStateView
    || input.memberArchived
  ) {
    return false;
  }
  const latest = input.current?.latest;
  if (!latest || !latest.candidate_id) return true;
  if (latest.confirmed) return false;
  const round = input.rounds.find(
    item => item.round_id === latest.round_id && item.candidate_id === latest.candidate_id
  );
  return round?.status === "awaiting_confirmation";
}

export type GroupRoundTab = "pending" | "adopted";

export interface GroupRoundActionItem {
  key: string;
  label: string;
  icon?: string;
  isMore?: boolean;
  waveform?: boolean;
  active?: boolean;
  disabled?: boolean;
  danger?: boolean;
}

export interface GroupRoundViewContext {
  current: GroupCurrentState | null;
  chronologicalRounds: GroupRound[];
  operationBusy: boolean;
  operationError: string;
  activeOperationKind: GroupOperationKind | null;
  hasPersistedNewSendRound: boolean;
  activeSpeakerName: string | null;
  memberNames: string;
  callCount: number;
  submitting: boolean;
  deleting: boolean;
  loading: boolean;
  locked: boolean;
  canGenerate: boolean;
  loadingCandidates: boolean;
  canRegenerate: boolean;
  canDiscard: boolean;
}

export interface GroupComposerFeedbackContext {
  operationError: string;
  current: GroupCurrentState | null;
  canGenerate: boolean;
  pendingKind: GroupOperationKind | null;
  members: GroupSessionMember[];
  historyStale: boolean;
  operationBusy: boolean;
  notice: string;
  canSend: boolean;
  rounds: GroupRound[];
}

export interface GroupSpeakerAccent {
  light: string;
  dark: string;
  soft: string;
}

export const GROUP_SPEAKER_PALETTES: ReadonlyArray<GroupSpeakerAccent> = [
  { light: "#3f7e6d", dark: "#9ad1bf", soft: "rgba(112, 174, 155, 0.16)" },
  { light: "#4a6f9c", dark: "#9bc2ee", soft: "rgba(104, 148, 200, 0.16)" },
  { light: "#9b6b3b", dark: "#e2b583", soft: "rgba(186, 134, 78, 0.16)" },
  { light: "#7e5787", dark: "#cfa8d8", soft: "rgba(155, 114, 166, 0.16)" },
  { light: "#a85c52", dark: "#e8a59c", soft: "rgba(198, 114, 102, 0.16)" },
];

export function resolveGroupSpeakerAccent(
  personaId: number,
  members: ReadonlyArray<{ persona_id: number; slot?: number }>
): GroupSpeakerAccent {
  const index = members.findIndex((member) => member.persona_id === personaId);
  const slot = index >= 0 ? (members[index]?.slot ?? index + 1) : 1;
  const paletteIndex = Math.abs(slot > 0 ? slot - 1 : 0) % GROUP_SPEAKER_PALETTES.length;
  return GROUP_SPEAKER_PALETTES[paletteIndex];
}

export interface GroupHeaderAvatarItem {
  name: string;
  avatarUrl: string;
}

export function buildGroupHeaderAvatars(
  members: ReadonlyArray<Pick<GroupSessionMember, "character" | "left_at">>,
  resolveUrl: (avatarPath: string) => string
): GroupHeaderAvatarItem[] {
  return getActiveGroupMembers(members).slice(0, 3).map((member) => ({
    name: member.character?.name || "角",
    avatarUrl: member.character?.avatar_path ? resolveUrl(member.character.avatar_path) : "",
  }));
}

export interface GroupStageMember {
  personaId: number;
  slot: number;
  name: string;
  imageUrl: string;
  mood: string;
  accent: GroupSpeakerAccent;
  isActive: boolean;
  isSpeaking: boolean;
  isPinned: boolean;
}

export interface BuildGroupStageMembersInput {
  members: ReadonlyArray<GroupSessionMember>;
  portraitLayers: ReadonlyArray<ReadonlyArray<{ persona_id: number; image_path?: string | null }> | undefined>;
  adoptedStates?: ReadonlyArray<{ persona_id: number; current_mood?: string | null }> | null;
  focusedPersonaId: number | null;
  activeSpeakerPersonaId: number | null;
  lastSpeakerPersonaId: number | null;
  failedUrls: ReadonlyArray<string>;
  resolveUrl: (path: string) => string;
}

/**
 * 解析群聊宽屏多立绘同台展示列表（最多 3 名成员）。
 * 主焦点优先级：手动锁定 > 当前正在发言 > 最近发言 > 首位成员。
 */
export function buildGroupStageMembers(input: BuildGroupStageMembersInput): GroupStageMember[] {
  const activeMembers = getActiveGroupMembers(input.members);
  if (!activeMembers.length) return [];

  const hasMember = (personaId: number | null | undefined): personaId is number =>
    typeof personaId === "number" && activeMembers.some((member) => member.persona_id === personaId);

  const activeId =
    (hasMember(input.focusedPersonaId) && input.focusedPersonaId) ||
    (hasMember(input.activeSpeakerPersonaId) && input.activeSpeakerPersonaId) ||
    (hasMember(input.lastSpeakerPersonaId) && input.lastSpeakerPersonaId) ||
    activeMembers[0].persona_id;

  let visibleMembers: ReadonlyArray<GroupSessionMember>;
  if (activeMembers.length <= 3) {
    visibleMembers = activeMembers;
  } else {
    const firstThree = activeMembers.slice(0, 3);
    if (firstThree.some((member) => member.persona_id === activeId)) {
      visibleMembers = firstThree;
    } else {
      const activeMember = activeMembers.find((member) => member.persona_id === activeId);
      visibleMembers = activeMember ? [...activeMembers.slice(0, 2), activeMember] : firstThree;
    }
  }

  return visibleMembers.map((member, index) => {
    const layerMatch = input.portraitLayers
      .map((rows) => rows?.find((row) => row.persona_id === member.persona_id))
      .find((row) => row !== undefined);
    const rawCandidates = [layerMatch?.image_path, member.character?.avatar_path].filter(
      (path): path is string => typeof path === "string" && path.trim().length > 0
    );
    const seenUrls = new Set<string>();
    let imageUrl = "";
    for (const rawPath of rawCandidates) {
      const url = input.resolveUrl(rawPath);
      if (!url || seenUrls.has(url)) continue;
      seenUrls.add(url);
      if (!input.failedUrls.includes(url)) {
        imageUrl = url;
        break;
      }
    }

    const adoptedMood = input.adoptedStates?.find((row) => row.persona_id === member.persona_id)?.current_mood;
    const mood = (adoptedMood ?? member.state?.current_mood ?? "").trim();

    return {
      personaId: member.persona_id,
      slot: member.slot ?? index + 1,
      name: member.character?.name || "角色",
      imageUrl,
      mood,
      accent: resolveGroupSpeakerAccent(member.persona_id, input.members),
      isActive: member.persona_id === activeId,
      isSpeaking: input.activeSpeakerPersonaId !== null && member.persona_id === input.activeSpeakerPersonaId,
      isPinned: input.focusedPersonaId !== null && member.persona_id === input.focusedPersonaId,
    };
  });
}

export function isLatestGroupRound(
  round: GroupRound,
  current: GroupCurrentState | null,
  chronologicalRounds: ReadonlyArray<GroupRound>
): boolean {
  const latestId = current?.latest?.round_id;
  if (latestId !== undefined && latestId !== null) return round.round_id === latestId;
  return round.round_id === chronologicalRounds[chronologicalRounds.length - 1]?.round_id;
}

export function isGroupRoundRegenerating(
  round: GroupRound,
  ctx: Pick<GroupRoundViewContext, "current" | "chronologicalRounds" | "operationBusy" | "operationError" | "activeOperationKind">
): boolean {
  return (
    round.pending_candidate?.status === "generating"
    || (
      isLatestGroupRound(round, ctx.current, ctx.chronologicalRounds)
      && !!ctx.operationBusy
      && !ctx.operationError
      && (ctx.activeOperationKind === "regenerate" || (ctx.activeOperationKind === "resume" && !!round.pending_candidate))
    )
  );
}

export function isGroupRoundGenerating(
  round: GroupRound,
  ctx: Pick<
    GroupRoundViewContext,
    "current" | "chronologicalRounds" | "operationBusy" | "operationError" | "activeOperationKind" | "hasPersistedNewSendRound"
  >
): boolean {
  return (
    round.status === "generating"
    || isGroupRoundRegenerating(round, ctx)
    || (
      isLatestGroupRound(round, ctx.current, ctx.chronologicalRounds)
      && !!ctx.operationBusy
      && !ctx.operationError
      && (ctx.activeOperationKind === "resume" || (ctx.activeOperationKind === "send" && ctx.hasPersistedNewSendRound))
    )
  );
}

export function hasPausedOrFailedPending(
  round: GroupRound,
  ctx: Pick<GroupRoundViewContext, "current" | "chronologicalRounds" | "operationBusy" | "operationError" | "activeOperationKind">
): boolean {
  return !!round.pending_candidate && !isGroupRoundRegenerating(round, ctx);
}

export function resolveActiveRoundTab(
  round: GroupRound,
  pendingRoundTab: Readonly<Record<number, GroupRoundTab>>,
  ctx: Pick<GroupRoundViewContext, "current" | "chronologicalRounds" | "operationBusy" | "operationError" | "activeOperationKind">
): GroupRoundTab {
  if (isGroupRoundRegenerating(round, ctx)) return "pending";
  if (hasPausedOrFailedPending(round, ctx)) return pendingRoundTab[round.round_id] ?? "pending";
  return "adopted";
}

export function resolveDisplayedUtterances(round: GroupRound, tab: GroupRoundTab): GroupUtterance[] {
  return tab === "pending" ? (round.pending_candidate?.utterances ?? []) : round.utterances;
}

export function mergeGroupRoundUtterances(
  persisted: ReadonlyArray<GroupUtterance>,
  streamed?: ReadonlyArray<GroupUtterance> | null
): GroupUtterance[] {
  if (!streamed || !streamed.length) return [...persisted];
  const bySequence = new Map<number, GroupUtterance>();
  for (const item of persisted) {
    bySequence.set(item.sequence, item);
  }
  for (const item of streamed) {
    const existing = bySequence.get(item.sequence);
    if (!existing) {
      bySequence.set(item.sequence, item);
    }
  }
  return Array.from(bySequence.values()).sort((a, b) => a.sequence - b.sequence);
}

export function resolveTargetRoundCandidateId(
  round: Pick<GroupRound, "candidate_id" | "pending_candidate">,
  tab: GroupRoundTab,
  activeCandidateId?: number | null
): number | null {
  if (tab === "pending") {
    if (activeCandidateId && activeCandidateId !== round.candidate_id) {
      return activeCandidateId;
    }
    return round.pending_candidate?.candidate_id ?? null;
  }
  return round.candidate_id ?? activeCandidateId ?? null;
}

export function resolveRoundLiveUtterance(
  round: GroupRound,
  tab: GroupRoundTab,
  live: GroupLiveUtterance | null | undefined,
  mergedUtterances: ReadonlyArray<GroupUtterance>,
  activeCandidateId?: number | null
): GroupLiveUtterance | null {
  if (!live || live.round_id !== round.round_id) return null;
  const targetCandidateId = resolveTargetRoundCandidateId(round, tab, activeCandidateId);
  if (!targetCandidateId || live.candidate_id !== targetCandidateId) return null;
  if (mergedUtterances.some(item => item.sequence === live.sequence)) return null;
  return live;
}

export function buildGroupRelayCopy(
  displayedCount: number,
  activeSpeakerName: string | null,
  liveStage?: GroupLiveStage | null
): string {
  if (activeSpeakerName) return `${activeSpeakerName} 正在接话…`;
  if (liveStage === "finishing") return "本轮对话即将收尾…";
  if (liveStage === "director") {
    return displayedCount > 0 ? "正在倾听下文，准备下一位回应…" : "导演正在调度角色登场…";
  }
  return buildGroupContinuationCopy(displayedCount, activeSpeakerName);
}

export function buildGroupWaitingTitle(
  round: GroupRound | undefined,
  ctx: Pick<
    GroupRoundViewContext,
    "current" | "chronologicalRounds" | "operationBusy" | "operationError" | "activeOperationKind" | "memberNames"
  >
): string {
  if (round && isGroupRoundRegenerating(round, ctx)) return "正在重新生成整轮回应";
  if (ctx.activeOperationKind === "resume") return "正在继续本轮回应";
  return `${ctx.memberNames || "群聊成员"} · 正在构思回应`;
}

export function buildGroupWaitingSubtitle(
  round: GroupRound | undefined,
  ctx: Pick<
    GroupRoundViewContext,
    "current" | "chronologicalRounds" | "operationBusy" | "operationError" | "activeOperationKind" | "activeSpeakerName" | "callCount"
  >
): string {
  if (ctx.activeSpeakerName) return `${ctx.activeSpeakerName} 正在接话…`;
  const steps = ctx.callCount;
  if (round && isGroupRoundRegenerating(round, ctx)) {
    return steps > 0
      ? `已暂隐原采用回复，正在生成新候选（已推进 ${steps} 步）…`
      : "已暂隐原采用回复，新候选完成后将直接替换…";
  }
  return steps > 0
    ? `导演正在调度角色互动（已推进 ${steps} 步）…`
    : "导演正在安排角色登场，请稍候…";
}

export function buildGroupContinuationCopy(displayedCount: number, activeSpeakerName: string | null): string {
  return activeSpeakerName
    ? `${activeSpeakerName} 正在接话…`
    : `已有 ${displayedCount} 条角色发言，下一位角色正在回应…`;
}

export function buildGroupRoundActions(
  round: GroupRound,
  ctx: Pick<
    GroupRoundViewContext,
    | "current"
    | "operationBusy"
    | "submitting"
    | "deleting"
    | "loading"
    | "locked"
    | "canGenerate"
    | "loadingCandidates"
    | "canRegenerate"
    | "canDiscard"
  >
): GroupRoundActionItem[] {
  const items: GroupRoundActionItem[] = [];
  if (ctx.current) {
    items.push({
      key: "candidates",
      label: "整轮候选",
      icon: "/static/icons/char_list.svg",
      disabled: ctx.submitting || ctx.deleting || ctx.loading,
    });
  }
  if (round.round_id === ctx.current?.latest?.round_id && !ctx.operationBusy) {
    if (round.error_code === "resource_paused" || round.pending_candidate?.error_code === "resource_paused") {
      items.push({
        key: "resume",
        label: "继续对话",
        icon: "/static/icons/chat_sparkle.svg",
        disabled: ctx.locked || !ctx.canGenerate || ctx.loadingCandidates,
      });
    }
    items.push(
      {
        key: "regenerate",
        label: "重新生成",
        icon: "/static/icons/drawer_sync.svg",
        disabled: !ctx.canRegenerate,
      },
      {
        key: "discard",
        label: "撤回",
        icon: "/static/icons/drawer_trash.svg",
        danger: true,
        disabled: !ctx.canDiscard,
      }
    );
  }
  return items;
}

export function resolveGroupComposerFeedback(ctx: GroupComposerFeedbackContext): string {
  if (ctx.operationError) return ctx.operationError;
  if (!ctx.current) return "正在同步群聊，已有消息仍可阅读。";
  if (!ctx.canGenerate) return "生成服务暂不可用，已有消息仍可阅读。";
  const active = ctx.current.active_operation;
  const kind = active?.kind ?? ctx.pendingKind;
  if (kind === "send" || kind === "regenerate" || kind === "resume") {
    const speakerId = active?.speaking_persona_id;
    const speaker = ctx.members.find((member) => member.persona_id === speakerId);
    return speaker ? `${speaker.character.name} 正在接话…` : "正在等角色回复…";
  }
  if (ctx.historyStale) return "剧情已有更新，刷新后继续。";
  if (!ctx.operationBusy && areAllActiveGroupMembersMuted(ctx.members)) {
    return "当前所有在场成员均已暂离，请在群聊抽屉恢复至少一位成员后再继续。";
  }
  if (!ctx.operationBusy && ctx.notice && !ctx.notice.startsWith("操作已完成")
    && !ctx.notice.startsWith("请求已接受")) {
    return ctx.notice;
  }
  const latest = ctx.current.latest;
  const round = latest && ctx.rounds.find((row) => row.round_id === latest.round_id && row.candidate_id === latest.candidate_id);
  if (
    !ctx.operationBusy
    && ctx.canSend
    && round?.status === "awaiting_confirmation"
    && round.finish_reason === "wait_user"
    && !round.confirmed
    && !round.pending_candidate
  ) {
    return "轮到你了";
  }
  return "";
}
