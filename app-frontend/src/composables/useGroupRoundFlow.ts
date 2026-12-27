import { computed, ref, watch } from "vue";
import { getBaseUrl, getSavedApiKey, USE_MOCK } from "@/api/config";
import { getGroupRounds, getGroupRequest, resolveGroupRequest, cancelGroupOperation, getGroupCandidates, getGroupCandidate,
  sendGroupRound, regenerateGroupRound, resumeGroupRound, selectGroupCandidate, discardGroupRound,
  buildGroupRequestStreamPath, subscribeGroupRequestStream } from "@/api/groupSessions";
import { createCancellation } from "@/utils/cancellation";
import type { Cancellation } from "@/utils/cancellation";
import { createChatStreamBuffer } from "@/utils/chatStreamBuffer";
import type { ActiveStreamRequest, StreamBridgeEvent } from "@/types/chatStream";
import type { GroupRound, GroupCurrentState, GroupCandidateSummary, GetGroupCandidateResponse,
  GroupOperationKind, GroupObservedCommand, GroupRoundCommand, GroupAcceptedOperation, GetGroupRoundsResponse,
  GroupGenerationOptions, GroupRoundUserMode, GroupLiveStage, GroupLiveUtterance, GroupStreamEvent,
  GroupUtterance } from "@/types/groupSessions";

interface Context {
  id: () => number | null;
  active: () => boolean;
  capture: () => () => boolean;
  blocked: () => boolean;
  generation?: (id: number) => Promise<GroupGenerationOptions>;
  appStreamBridge?: boolean;
}
interface PendingRequest { request_id: string; kind: GroupOperationKind; rejected?: boolean; expected_group_revision?: number }

function historyStamp(state: GroupCurrentState | undefined | null): string {
  const latest = state?.latest;
  return JSON.stringify([state?.group_revision, latest?.round_id, latest?.candidate_id,
    latest?.candidate_revision, latest?.confirmed]);
}

function roundSyncStamp(state: GroupCurrentState | undefined | null): string {
  const latest = state?.latest;
  const active = state?.active_operation;
  return JSON.stringify([
    state?.group_revision ?? null,
    latest?.round_id ?? null,
    latest?.candidate_id ?? null,
    latest?.candidate_revision ?? null,
    latest?.confirmed ?? null,
    active?.operation_id ?? null,
    active?.revision ?? null,
    active?.status ?? null,
  ]);
}

function errorMessage(cause: unknown): string {
  const raw = cause instanceof Error ? cause.message : String(cause);
  const body = raw.match(/\{.*\}$/s);
  if (body) {
    try {
      const detail = JSON.parse(body[0]).detail;
      if (typeof detail === "string") return detail;
      if (Array.isArray(detail)) return "输入内容不符合要求，请检查长度并刷新后重试。";
    } catch {}
  }
  return raw;
}

// 请求 ID 仅用于幂等定位；三个目标平台均可使用，不依赖浏览器 crypto。
function requestId(): string {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, letter => {
    const digit = Math.floor(Math.random() * 16);
    return (letter === "x" ? digit : (digit & 3) | 8).toString(16);
  });
}

export function useGroupRoundFlow(context: Context) {
  const rounds = ref<GroupRound[]>([]);
  const loadingRounds = ref(false), roundsError = ref(""), hasMoreRounds = ref(false);
  const current = ref<GroupCurrentState | null>(null);
  const canGenerate = ref(false), draft = ref("");
  const storageReady = ref(true);
  const visibleHistoryStamp = ref<string | null>(null);
  const lastSyncedRoundStamp = ref<string | null>(null);
  const submitting = ref(false), recovering = ref(false), cancelling = ref(false), operationError = ref(""), notice = ref("");
  const pending = ref<PendingRequest | null>(null);
  const missingRequestId = ref<string | null>(null);
  const canResolveMissing = computed(() => !!current.value && !!pending.value && !pending.value.rejected
    && missingRequestId.value === pending.value.request_id && !USE_MOCK);
  const candidates = ref<GroupCandidateSummary[]>([]);
  const candidateRoundId = ref<number | null>(null), loadingCandidates = ref(false), candidatesError = ref("");
  const hasMoreCandidates = ref(false), preview = ref<GetGroupCandidateResponse | null>(null);
  const loadingPreview = ref(false), previewError = ref("");
  const adoptedState = ref<GetGroupCandidateResponse | null>(null);
  const loadingAdoptedState = ref(false), adoptedStateError = ref("");
  let adoptedStateVersion = 0;
  let epoch = 0, historyVersion = 0, candidateVersion = 0, previewVersion = 0;
  let roundOffset = 0, candidateOffset = 0, retryMore = false, readingRounds = false;
  const submittingKind = ref<GroupOperationKind | null>(null);
  const submittedMode = ref<GroupRoundUserMode | null>(null);
  const submittedContent = ref<string | null>(null);
  const submittedBaseRoundId = ref<number | null>(null);
  const liveStage = ref<GroupLiveStage | null>(null);
  const liveUtterance = ref<GroupLiveUtterance | null>(null);
  const liveSavedUtterances = ref<Record<string, GroupUtterance[]>>({});
  const liveSpeakerEmotions = ref<Record<number, string>>({});
  const streamConnected = ref(false);
  const appStreamRequest = ref<ActiveStreamRequest | null>(null);
  let timer: ReturnType<typeof setTimeout> | null = null;
  let streamCancellation: Cancellation | null = null;
  let streamRequestId: string | null = null;
  let pendingRecoverAfterDone = false;
  let streamFallbackRequestId: string | null = null;
  let streamFailureState: { requestId: string; count: number } | null = null;
  const streamBuffer = createChatStreamBuffer(
    (streamKey, chunk) => {
      const target = liveUtterance.value;
      if (!target) return;
      if (`${target.round_id}:${target.candidate_id}:${target.sequence}` === streamKey) {
        target.content += chunk;
      }
    },
    (streamKey, chunk) => {
      const target = liveUtterance.value;
      if (!target) return;
      if (`${target.round_id}:${target.candidate_id}:${target.sequence}` === streamKey) {
        target.reasoning += chunk;
      }
    }
  );
  const operationBusy = computed(() => submitting.value || recovering.value || !!pending.value || !!current.value?.active_operation);
  const historyStale = computed(() => !!current.value && visibleHistoryStamp.value !== historyStamp(current.value));
  const canDelete = computed(() => !operationBusy.value && !context.blocked() && !loadingRounds.value && !roundsError.value
    && visibleHistoryStamp.value !== null && storageReady.value && !historyStale.value);
  const locked = computed(() => operationBusy.value || context.blocked() || loadingRounds.value || !!roundsError.value || !current.value || !storageReady.value || historyStale.value);
  const canSend = computed(() => !locked.value && canGenerate.value && !!current.value?.capabilities.can_send);
  const canRegenerate = computed(() => !locked.value && canGenerate.value && !!current.value?.capabilities.can_regenerate);
  const canDiscard = computed(() => !locked.value && !!current.value?.capabilities.can_discard);
  const canCancel = computed(() => {
    const active = current.value?.active_operation;
    return !USE_MOCK && !cancelling.value && !context.blocked() && !!active
      && (active.status === "queued" || active.status === "running");
  });

  function invalidateAdoptedState() {
    adoptedStateVersion++; adoptedState.value = null;
    loadingAdoptedState.value = false; adoptedStateError.value = "";
  }
  watch([() => historyStamp(current.value), () => operationBusy.value], invalidateAdoptedState, { flush: "sync" });

  async function loadAdoptedState() {
    const latest = current.value?.latest;
    if (!context.active() || !context.id() || context.blocked() || operationBusy.value
      || historyStale.value || !latest?.candidate_id || loadingAdoptedState.value) return;
    const stamp = historyStamp(current.value), validContext = ticket(), version = ++adoptedStateVersion;
    const valid = () => validContext() && version === adoptedStateVersion && stamp === historyStamp(current.value);
    adoptedState.value = null; loadingAdoptedState.value = true; adoptedStateError.value = "";
    try {
      const result = await getGroupCandidate(context.id()!, latest.round_id, latest.candidate_id);
      if (!valid()) return;
      if (stamp !== historyStamp(result.current) || result.candidate.candidate_id !== latest.candidate_id
        || result.candidate.revision !== latest.candidate_revision || result.round.round_id !== latest.round_id
        || result.round.selected_candidate_id !== latest.candidate_id
        || result.state_preview.candidate_id !== latest.candidate_id) {
        adoptedStateError.value = "剧情已有更新，请刷新发言后重新读取成员状态。";
        return;
      }
      adoptedState.value = result;
    } catch (cause) { if (valid()) adoptedStateError.value = errorMessage(cause); }
    finally { if (valid()) loadingAdoptedState.value = false; }
  }

  function clearTimer() { if (timer !== null) clearTimeout(timer); timer = null; }
  function stopLiveStream() {
    streamBuffer.clear();
    streamCancellation?.cancel();
    streamCancellation = null;
    appStreamRequest.value = null;
    streamConnected.value = false;
    streamRequestId = null;
  }
  function clearLivePreviewState() {
    streamBuffer.clear();
    pendingRecoverAfterDone = false;
    streamFallbackRequestId = null;
    streamFailureState = null;
    liveStage.value = null;
    liveUtterance.value = null;
    liveSavedUtterances.value = {};
    liveSpeakerEmotions.value = {};
  }
  function recordStreamFailure(reqId: string, immediate: boolean) {
    if (immediate) {
      streamFallbackRequestId = reqId;
      streamFailureState = null;
      return;
    }
    const nextCount = streamFailureState?.requestId === reqId ? streamFailureState.count + 1 : 1;
    streamFailureState = { requestId: reqId, count: nextCount };
    if (nextCount >= 2) {
      streamFallbackRequestId = reqId;
    }
  }
  function candidateStreamKey(roundId: number, candidateId: number): string {
    return `${roundId}:${candidateId}`;
  }
  function appendSavedUtterance(roundId: number, candidateId: number, utterance: GroupUtterance) {
    const key = candidateStreamKey(roundId, candidateId);
    const existing = liveSavedUtterances.value[key] || [];
    const filtered = existing.filter(
      item => item.item_id !== utterance.item_id && item.sequence !== utterance.sequence
    );
    const next = [...filtered, utterance].sort((a, b) => a.sequence - b.sequence);
    liveSavedUtterances.value = { ...liveSavedUtterances.value, [key]: next };
  }
  function updateActiveOperationView(patch: { speaking_persona_id?: number | null; call_count?: number }) {
    if (!current.value?.active_operation) return;
    current.value = {
      ...current.value,
      active_operation: {
        ...current.value.active_operation,
        ...patch,
      },
    };
  }
  function ticket() {
    const generation = epoch, id = context.id(), valid = context.capture();
    return () => context.active() && generation === epoch && id === context.id() && valid();
  }
  function storageKey() { return `group_request:${encodeURIComponent(getBaseUrl())}:${context.id()}`; }
  function storedRequest(): PendingRequest | null {
    const saved = uni.getStorageSync(storageKey());
    return saved && typeof saved.request_id === "string" && /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(saved.request_id)
      && ["send", "regenerate", "resume", "select", "discard"].includes(saved.kind) ? saved : null;
  }
  function resetSubmission() {
    submittedMode.value = null;
    submittedContent.value = null;
    submittedBaseRoundId.value = null;
  }
  // 同一群聊的其他页面可能已写入新请求。旧回调只能清理自己的记录。
  function adoptOtherRequest(requestId: string, saved = storedRequest()) {
    if (!saved || saved.request_id === requestId) return false;
    stopLiveStream();
    clearLivePreviewState();
    resetSubmission();
    missingRequestId.value = null;
    notice.value = "";
    pending.value = saved;
    return true;
  }
  function clearRequest(requestId: string) {
    const saved = storedRequest();
    if (adoptOtherRequest(requestId, saved)) return false;
    if (saved) uni.removeStorageSync(storageKey());
    pending.value = null;
    resetSubmission();
    return true;
  }
  function restore() {
    if (pending.value || USE_MOCK) return;
    try {
      pending.value = storedRequest();
      storageReady.value = true;
    } catch { storageReady.value = false; operationError.value = "无法读取本机请求记录，请恢复本机存储后重新进入。"; }
  }
  function observe(state: GroupCurrentState | undefined, available?: boolean) {
    if (state && current.value && state.group_revision < current.value.group_revision) return false;
    if (state && current.value && state.group_revision === current.value.group_revision) {
      const previous = current.value;
      if (state.latest?.candidate_id === previous.latest?.candidate_id
        && (state.latest?.candidate_revision ?? 0) < (previous.latest?.candidate_revision ?? 0)) return false;
      if (state.active_operation?.operation_id === previous.active_operation?.operation_id
        && (state.active_operation?.revision ?? 0) < (previous.active_operation?.revision ?? 0)) return false;
    }
    current.value = state ?? null;
    canGenerate.value = !USE_MOCK && available === true;
    return true;
  }
  function pause() {
    missingRequestId.value = null;
    invalidateAdoptedState();
    epoch++; historyVersion++; candidateVersion++; previewVersion++; clearTimer();
    stopLiveStream();
    clearLivePreviewState();
    readingRounds = false;
    loadingRounds.value = loadingCandidates.value = loadingPreview.value = false;
    submitting.value = recovering.value = cancelling.value = false;
    submittingKind.value = null;
    if (!pending.value) resetSubmission();
    current.value = null; canGenerate.value = false;
    visibleHistoryStamp.value = null;
    lastSyncedRoundStamp.value = null;
    candidateRoundId.value = null; candidates.value = []; candidateOffset = 0; hasMoreCandidates.value = false;
    preview.value = null; candidatesError.value = previewError.value = "";
  }
  function reset() {
    pause(); rounds.value = []; roundOffset = 0; hasMoreRounds.value = false; roundsError.value = "";
    candidates.value = []; candidateRoundId.value = null; candidateOffset = 0; hasMoreCandidates.value = false;
    preview.value = null; candidatesError.value = previewError.value = "";
    draft.value = ""; submittingKind.value = null; resetSubmission();
    storageReady.value = true; pending.value = null; cancelling.value = false; operationError.value = notice.value = "";
  }
  function schedule() {
    clearTimer();
    if (context.active() && pending.value) timer = setTimeout(() => { void recover(); }, 1500);
  }
  function handleGroupStreamEvent(expectedRequestId: string, event: GroupStreamEvent, valid: () => boolean) {
    if (!valid() || pending.value?.request_id !== expectedRequestId) return;
    if (event.event !== "fallback") {
      streamFailureState = null;
    }
    if (event.event === "snapshot") {
      streamConnected.value = true;
      liveStage.value = event.stage;
      const key = candidateStreamKey(event.round_id, event.candidate_id);
      const nextSaved = [...event.saved_utterances].sort((a, b) => a.sequence - b.sequence);
      liveSavedUtterances.value = { ...liveSavedUtterances.value, [key]: nextSaved };
      if (event.live_utterance) {
        liveUtterance.value = { ...event.live_utterance };
        updateActiveOperationView({
          speaking_persona_id: event.live_utterance.speaker_persona_id,
          call_count: event.call_count,
        });
      } else {
        liveUtterance.value = null;
        updateActiveOperationView({ speaking_persona_id: null, call_count: event.call_count });
      }
      if (!rounds.value.some(row => row.round_id === event.round_id)) {
        void loadRounds(false, true);
      }
      return;
    }
    if (event.event === "stage") {
      streamConnected.value = true;
      liveStage.value = event.stage;
      const patch: { speaking_persona_id?: number | null; call_count?: number } = {};
      if (event.stage !== "speaking") patch.speaking_persona_id = null;
      if (event.call_count !== undefined) patch.call_count = event.call_count;
      updateActiveOperationView(patch);
      return;
    }
    if (event.event === "speaker_start") {
      streamConnected.value = true;
      streamBuffer.flush();
      liveStage.value = "speaking";
      liveUtterance.value = {
        round_id: event.round_id,
        candidate_id: event.candidate_id,
        sequence: event.sequence,
        speaker_persona_id: event.speaker_persona_id,
        speaker_name: event.speaker_name,
        content: "",
        reasoning: "",
      };
      updateActiveOperationView({ speaking_persona_id: event.speaker_persona_id });
      if (!rounds.value.some(row => row.round_id === event.round_id)) {
        void loadRounds(false, true);
      }
      return;
    }
    if (event.event === "chunk") {
      const target = liveUtterance.value;
      if (!target || target.round_id !== event.round_id || target.candidate_id !== event.candidate_id
        || target.sequence !== event.sequence) return;
      streamBuffer.appendText(`${event.round_id}:${event.candidate_id}:${event.sequence}`, event.chunk);
      return;
    }
    if (event.event === "reasoning_chunk") {
      const target = liveUtterance.value;
      if (!target || target.round_id !== event.round_id || target.candidate_id !== event.candidate_id
        || target.sequence !== event.sequence) return;
      streamBuffer.appendReasoning(`${event.round_id}:${event.candidate_id}:${event.sequence}`, event.reasoning_chunk);
      return;
    }
    if (event.event === "utterance_saved") {
      streamBuffer.flush();
      const target = liveUtterance.value;
      if (target && target.round_id === event.round_id && target.candidate_id === event.candidate_id
        && target.sequence === event.utterance.sequence) {
        liveUtterance.value = null;
      }
      liveStage.value = "director";
      updateActiveOperationView({ speaking_persona_id: null });
      appendSavedUtterance(event.round_id, event.candidate_id, event.utterance);
      if (event.emotion_tag) {
        liveSpeakerEmotions.value = {
          ...liveSpeakerEmotions.value,
          [event.utterance.speaker_persona_id]: event.emotion_tag,
        };
      }
      if (!rounds.value.some(row => row.round_id === event.round_id)) {
        void loadRounds(false, true);
      }
      return;
    }
    if (event.event === "utterance_aborted") {
      streamBuffer.clear();
      const target = liveUtterance.value;
      if (target && target.round_id === event.round_id && target.candidate_id === event.candidate_id
        && target.sequence === event.sequence) {
        liveUtterance.value = null;
      }
      updateActiveOperationView({ speaking_persona_id: null });
      return;
    }
    if (event.event === "done") {
      streamBuffer.flush();
      stopLiveStream();
      liveUtterance.value = null;
      liveStage.value = "done";
      updateActiveOperationView({ speaking_persona_id: null });
      if (recovering.value) {
        pendingRecoverAfterDone = true;
      } else {
        void recover();
      }
      return;
    }
    if (event.event === "fallback") {
      const immediate = ["stream_unavailable", "mock", "shutdown", "slow_consumer"].includes(event.reason || "")
        || /SSE connection failed: (404|405|501)\b/.test(event.reason || "");
      recordStreamFailure(expectedRequestId, immediate);
      stopLiveStream();
      liveUtterance.value = null;
      liveStage.value = null;
      schedule();
    }
  }
  function startLiveStream(request: PendingRequest): boolean {
    if (!context.active() || !context.id() || USE_MOCK) return false;
    if (request.kind !== "send" && request.kind !== "regenerate" && request.kind !== "resume") return false;
    if (streamFallbackRequestId === request.request_id) return false;
    const useBridge = !!context.appStreamBridge;
    if (useBridge && typeof buildGroupRequestStreamPath !== "function") return false;
    if (!useBridge && typeof subscribeGroupRequestStream !== "function") return false;
    if (streamRequestId === request.request_id) return true;
    stopLiveStream();
    clearTimer();
    const valid = ticket();
    const sessionId = context.id()!;
    streamRequestId = request.request_id;
    if (useBridge) {
      const baseUrl = typeof getBaseUrl === "function" ? getBaseUrl() : "";
      const apiKey = typeof getSavedApiKey === "function" ? getSavedApiKey() : "";
      appStreamRequest.value = {
        requestId: request.request_id,
        mode: "group",
        method: "GET",
        path: buildGroupRequestStreamPath(sessionId, request.request_id),
        baseUrl,
        apiKey,
        timestamp: Date.now(),
      };
      return true;
    }
    const cancellation = createCancellation();
    streamCancellation = cancellation;
    void subscribeGroupRequestStream(
      sessionId,
      request.request_id,
      {
        event: ev => handleGroupStreamEvent(request.request_id, ev, valid),
        error: (err) => {
          if (!valid() || streamRequestId !== request.request_id || cancellation.cancelled) return;
          const immediate = /SSE connection failed: (404|405|501)\b/.test(err?.message || "");
          recordStreamFailure(request.request_id, immediate);
          stopLiveStream();
          liveUtterance.value = null;
          liveStage.value = null;
          schedule();
        },
      },
      cancellation
    );
    return true;
  }
  function onAppStreamMessage(event: StreamBridgeEvent) {
    const payload = event.detail;
    if (!payload || payload.type !== "group_event") return;
    if (!streamRequestId || payload.requestId !== streamRequestId) return;
    handleGroupStreamEvent(payload.requestId, payload.event, ticket());
  }
  async function loadRounds(more = false, fromRecovery = false): Promise<boolean> {
    if (!context.active() || !context.id() || context.blocked() || readingRounds || loadingRounds.value || submitting.value
      || (recovering.value && !fromRecovery) || (more && !hasMoreRounds.value)) return false;
    const validContext = ticket(), version = ++historyVersion;
    const valid = () => validContext() && version === historyVersion;
    readingRounds = true;
    if (!fromRecovery || rounds.value.length === 0) loadingRounds.value = true;
    roundsError.value = ""; retryMore = more;
    try {
      const page: GetGroupRoundsResponse = await getGroupRounds(context.id()!, 20, more ? roundOffset : 0);
      if (!valid()) return false;
      if (!observe(page.current, page.can_generate)) { roundsError.value = "读取到较早状态，请重新查询。"; return false; }
      const rows = more ? [...rounds.value, ...page.rounds] : page.rounds;
      rounds.value = rows.filter((row, index) => rows.findIndex(item => item.round_id === row.round_id) === index);
      if (!more) {
        visibleHistoryStamp.value = historyStamp(page.current);
        lastSyncedRoundStamp.value = roundSyncStamp(page.current);
        if (!page.current?.active_operation && !pending.value) {
          clearLivePreviewState();
        }
      }
      roundOffset = page.offset + page.rounds.length; hasMoreRounds.value = page.has_more && page.rounds.length > 0;
      if (!fromRecovery) {
        restore();
        if (!pending.value && page.current?.active_operation) {
          const active = page.current.active_operation;
          pending.value = { request_id: active.request_id, kind: active.kind };
        }
      }
      return true;
    } catch (cause) { if (valid()) roundsError.value = errorMessage(cause); return false; }
    finally {
      if (valid()) {
        readingRounds = false;
        loadingRounds.value = false;
        if (!fromRecovery && pending.value) void recover();
      }
    }
  }
  async function loadCandidates(roundId: number, more = false) {
    if (!context.active() || !context.id() || submitting.value || (more && (loadingCandidates.value || !hasMoreCandidates.value))) return;
    if (candidateRoundId.value !== roundId) {
      candidates.value = []; candidateOffset = 0; hasMoreCandidates.value = false;
      previewVersion++; preview.value = null; loadingPreview.value = false; previewError.value = "";
    }
    candidateRoundId.value = roundId;
    const validContext = ticket(), version = ++candidateVersion;
    const valid = () => validContext() && version === candidateVersion && candidateRoundId.value === roundId;
    loadingCandidates.value = true; candidatesError.value = "";
    try {
      const page = await getGroupCandidates(context.id()!, roundId, 20, more ? candidateOffset : 0);
      if (!valid() || !observe(page.current, page.can_generate)) return;
      const rows = more ? [...candidates.value, ...page.candidates] : page.candidates;
      candidates.value = rows.filter((row, index) => rows.findIndex(item => item.candidate_id === row.candidate_id) === index);
      candidateOffset = page.offset + page.candidates.length; hasMoreCandidates.value = page.has_more && page.candidates.length > 0;
    } catch (cause) { if (valid()) candidatesError.value = errorMessage(cause); }
    finally { if (valid()) loadingCandidates.value = false; }
  }
  async function viewCandidate(roundId: number, candidateId: number) {
    if (!context.active() || !context.id() || submitting.value || candidateRoundId.value !== roundId) return;
    const validContext = ticket(), version = ++previewVersion;
    const valid = () => validContext() && version === previewVersion && candidateRoundId.value === roundId;
    preview.value = null; loadingPreview.value = true; previewError.value = "";
    try {
      const result = await getGroupCandidate(context.id()!, roundId, candidateId);
      if (valid() && observe(result.current, result.can_generate)) preview.value = result;
    } catch (cause) { if (valid()) previewError.value = errorMessage(cause); }
    finally { if (valid()) loadingPreview.value = false; }
  }
  async function refreshViews(valid: () => boolean) {
    if (!await loadRounds(false, true) || !valid()) return false;
    const rid = candidateRoundId.value, cid = preview.value?.candidate.candidate_id;
    const viewVersion = previewVersion;
    if (rid && rounds.value.some(row => row.round_id === rid)) {
      await loadCandidates(rid);
      if (!valid()) return false;
      if (cid && previewVersion === viewVersion) await viewCandidate(rid, cid);
    } else if (rid) {
      candidateVersion++; previewVersion++; candidateRoundId.value = null;
      candidates.value = []; preview.value = null;
    }
    return valid();
  }
  async function resolveMissing(confirm: () => Promise<boolean>) {
    if (!canResolveMissing.value || !context.active() || !context.id() || recovering.value
      || submitting.value || context.blocked() || readingRounds) return;
    const valid = ticket(), request = pending.value!, id = context.id()!;
    // 旧版本机记录没有原版本，使用进入页面后读到的版本一并保护迟到提交。
    const revision = request.expected_group_revision ?? current.value!.group_revision;
    let resolved = false;
    recovering.value = true;
    try {
      if (!await confirm() || !valid() || pending.value?.request_id !== request.request_id) return;
      if (adoptOtherRequest(request.request_id)) return;
      const result = await resolveGroupRequest(id, request.request_id, revision);
      if (!valid() || pending.value?.request_id !== request.request_id) return;
      if (result.accepted === false && Number.isSafeInteger(result.group_revision) && result.group_revision > revision) {
        if (!await refreshViews(valid) || !valid()) return;
        if (!current.value || current.value.group_revision < result.group_revision) {
          operationError.value = "群聊状态尚未同步，请重新查询。";
          return;
        }
        if (!clearRequest(request.request_id)) return;
        stopLiveStream();
        clearLivePreviewState();
        operationError.value = "";
        notice.value = "原请求未被受理，已解除等待。草稿已保留。";
      } else if (result.accepted !== true) {
        operationError.value = "无法确认原请求状态，请重新查询。";
        return;
      }
      missingRequestId.value = null;
      resolved = true;
    } catch (cause) {
      if (valid()) operationError.value = `核对未完成，请重新查询。${errorMessage(cause)}`;
      return;
    } finally {
      if (valid()) {
        recovering.value = false;
        if ((resolved || pending.value?.request_id !== request.request_id)
          && (pending.value || current.value?.active_operation)) await recover();
      }
    }
  }
  async function recover() {
    if (!context.active() || !context.id() || recovering.value || submitting.value || context.blocked()) return;
    if (!pending.value && current.value?.active_operation) {
      const active = current.value.active_operation;
      pending.value = { request_id: active.request_id, kind: active.kind };
    }
    if (!pending.value) return;
    clearTimer();
    const valid = ticket(), request = pending.value;
    missingRequestId.value = null;
    recovering.value = true; operationError.value = "";
    try {
      if (request.rejected) {
        if (!await refreshViews(valid)) return;
        if (!clearRequest(request.request_id)) { pendingRecoverAfterDone = true; return; }
        operationError.value = "上次请求未被接受，本机记录已清理，可以修正后重新操作。";
        return;
      }
      const result = await getGroupRequest(context.id()!, request.request_id).catch((cause) => {
        if (valid() && /\[API Error 404\]/.test(cause instanceof Error ? cause.message : String(cause))) {
          missingRequestId.value = request.request_id;
        }
        throw cause;
      });
      if (!valid() || pending.value?.request_id !== request.request_id) return;
      observe(result.current, result.can_generate);
      if (request.kind === "send" && submittedMode.value !== "observe"
        && submittedContent.value !== null && draft.value === submittedContent.value) {
        draft.value = "";
      }
      const terminal = result.status === "succeeded" || result.status === "failed";
      if (terminal) {
        stopLiveStream();
      }
      const nextStamp = roundSyncStamp(result.current);
      const needsRefresh = terminal || visibleHistoryStamp.value === null || lastSyncedRoundStamp.value !== nextStamp;
      if (needsRefresh && !await refreshViews(valid)) return;
      if (terminal) {
        clearLivePreviewState();
        if (!clearRequest(request.request_id)) { pendingRecoverAfterDone = true; return; }
        notice.value = result.error_code === 'resource_paused' ? '本次执行已暂停，已保存的回复可继续。'
          : result.error_code === 'cancelled' ? '已停止生成，已保存的角色回复仍保留，可继续、重生成或撤回。'
          : result.status === "failed" ? "本次执行未完成，已保存前缀可查看。可显式继续、重新生成或撤回。"
          : request.kind === "discard" ? "这轮已撤回，不再进入后续剧情。" : "操作已完成，当前采用内容以最新轮次为准。";
        const active = current.value?.active_operation;
        if (active) pending.value = { request_id: active.request_id, kind: active.kind };
      }
      if (pending.value) {
        if (!startLiveStream(pending.value)) schedule();
      }
    } catch (cause) {
      if (valid()) operationError.value = canResolveMissing.value
        ? "结果待确认，尚未查到请求。可稍后查询或核对并解锁。"
        : request.rejected
        ? "上次请求未被接受，但本机存储清理失败，请恢复存储后重新查询。"
        : `结果待确认，请重新查询，勿重复发送。${errorMessage(cause)}`;
    } finally {
      if (valid()) {
        recovering.value = false;
        if (pendingRecoverAfterDone && pending.value) {
          pendingRecoverAfterDone = false;
          void recover();
        }
      }
    }
  }
  async function cancelActiveOperation() {
    if (!context.active() || !context.id() || USE_MOCK || cancelling.value || !canCancel.value) return;
    const active = current.value?.active_operation;
    if (!active) return;
    const valid = ticket(), id = context.id()!, targetRequestId = active.request_id;
    cancelling.value = true; operationError.value = ""; notice.value = "";
    try {
      await cancelGroupOperation(id, active.operation_id);
      if (!valid()) return;
      if (pending.value?.request_id === targetRequestId) {
        notice.value = "已请求停止，正在结束当前生成步骤…";
        await recover();
      }
    } catch (cause) {
      if (valid()) operationError.value = `停止生成失败：${errorMessage(cause)}`;
    } finally {
      if (valid()) cancelling.value = false;
    }
  }
  async function resumeRound(round: GroupRound, confirm?: () => Promise<boolean>) {
    if (operationBusy.value || loadingCandidates.value || context.blocked()) return;
    const valid = ticket(), targetId = round.pending_candidate?.error_code === 'resource_paused'
      ? round.pending_candidate.candidate_id : round.candidate_id;
    await loadCandidates(round.round_id);
    if (!valid() || current.value?.latest?.round_id !== round.round_id) return;
    if (candidatesError.value) { operationError.value = candidatesError.value; return; }
    const candidate = candidates.value.find(row => row.candidate_id === targetId);
    if (candidate?.can_resume) await command('resume', candidate, confirm);
    else operationError.value = '当前进度已变化，请刷新消息后再继续。';
  }
  async function command(
    kind: GroupOperationKind,
    candidate?: GroupCandidateSummary,
    confirm?: () => Promise<boolean>,
    options?: { mode?: GroupRoundUserMode }
  ) {
    if (!context.active() || !context.id() || locked.value || USE_MOCK) return;
    const sendMode: GroupRoundUserMode = options?.mode === "observe" ? "observe" : "message";
    if (kind === "send" && (!canSend.value || (sendMode === "message" && (!draft.value.trim() || [...draft.value].length > 20000)))) return;
    if (kind === "regenerate" && !canRegenerate.value || kind === "discard" && !canDiscard.value) return;
    const state = current.value!, latest = state.latest;
    if (kind !== "send" && (!latest || latest.confirmed)) return;
    if (kind === "select" || kind === "resume") {
      if (candidateRoundId.value !== latest?.round_id || !candidate || loadingCandidates.value || candidatesError.value) return;
      if (kind === "select" && (!candidate.can_select || candidate.candidate_id === latest?.candidate_id || !state.capabilities.can_select)) return;
      if (kind === "resume" && (!candidate.can_resume || !canGenerate.value)) return;
    }
    const valid = ticket(), id = context.id()!;
    submitting.value = true; submittingKind.value = kind; operationError.value = ""; notice.value = ""; clearTimer();
    const content = sendMode === "observe" ? "" : draft.value;
    if (kind === "send") {
      submittedMode.value = sendMode;
      submittedContent.value = content;
      submittedBaseRoundId.value = latest?.round_id ?? null;
    }
    const targetId = candidate?.candidate_id, targetRevision = candidate?.revision;
    const body: GroupObservedCommand = { client_request_id: requestId(), expected_group_revision: state.group_revision,
      observed_round_id: latest?.round_id ?? null, observed_candidate_id: latest?.candidate_id ?? null,
      observed_candidate_revision: latest?.candidate_revision ?? null };
    let sent = false, rejected = false;
    try {
      if (confirm && (!await confirm() || !valid())) return;
      if (!valid()) return;
      let generation: GroupGenerationOptions = {};
      if ((kind === 'send' || kind === 'regenerate') && context.generation) {
        try { generation = { ...await context.generation(id) }; }
        catch {
          if (valid()) operationError.value = '模型配置尚未加载，请检查连接后重试。';
          return;
        }
        if (!valid()) return;
      }
      if (adoptOtherRequest(body.client_request_id)) return;
      const record = { request_id: body.client_request_id, kind, expected_group_revision: body.expected_group_revision };
      uni.setStorageSync(storageKey(), record);
      pending.value = record;
      // 后续恢复仅使用 GET。接受回执的旧版本不回写到当前选择。
      sent = true;
      let receipt: GroupAcceptedOperation;
      if (kind === "send") {
        receipt = await sendGroupRound(id, {
          ...body,
          ...generation,
          ...(sendMode === "observe" ? { mode: "observe" } : {}),
          user_content: content,
        });
      }
      else if (kind === "regenerate") receipt = await regenerateGroupRound(id, latest!.round_id, { ...body, ...generation } as GroupRoundCommand);
      else if (kind === "discard") receipt = await discardGroupRound(id, latest!.round_id, body as GroupRoundCommand);
      else {
        const target = { ...body as GroupRoundCommand, target_candidate_id: targetId!, target_candidate_revision: targetRevision! };
        receipt = kind === "resume" ? await resumeGroupRound(id, latest!.round_id, target) : await selectGroupCandidate(id, latest!.round_id, target);
      }
      if (!valid()) return;
      if (kind === "send" && sendMode !== "observe" && draft.value === content) draft.value = "";
      notice.value = `请求已接受，正在查询${receipt.status === "queued" ? "后台进展" : "当前结果"}。`;
    } catch (cause) {
      if (!valid()) return;
      rejected = /\[API Error (400|403|404|409|422)\]/.test(cause instanceof Error ? cause.message : String(cause));
      if (sent && rejected) {
        try { clearRequest(body.client_request_id); }
        catch {
          const record = { request_id: body.client_request_id, kind, rejected: true };
          pending.value = record;
          try {
            if (storedRequest()?.request_id === body.client_request_id) uni.setStorageSync(storageKey(), record);
          } catch {}
          operationError.value = "请求已被拒绝，但本机记录未能清理，请恢复本机存储后重新查询。";
          return;
        }
      }
      operationError.value = !sent ? "无法保存本机请求记录，本次未发送。请恢复本机存储后重试。"
        : rejected ? errorMessage(cause) : "提交结果待确认，请查询结果，勿重复发送。";
    } finally {
      if (valid()) {
        submitting.value = false;
        submittingKind.value = null;
        if (sent && !rejected) void recover();
        else {
          resetSubmission();
          if (sent) { current.value = null; void loadRounds(); }
          else if (pending.value) void recover();
        }
      }
    }
  }
  const observeRound = () => command("send", undefined, undefined, { mode: "observe" });
  return { rounds, loadingRounds, roundsError, hasMoreRounds, loadRounds, retryRounds: () => loadRounds(retryMore),
    canResolveMissing, resolveMissing,
    current, canGenerate, draft, submitting, submittingKind, submittedMode, submittedContent, submittedBaseRoundId, recovering, cancelling, operationError, notice, pending, operationBusy, locked, historyStale, canDelete,
    canSend, canRegenerate, canDiscard, canCancel, recover, cancelActiveOperation, command, observeRound, resumeRound, candidates, candidateRoundId, loadingCandidates, candidatesError,
    hasMoreCandidates, loadCandidates, preview, loadingPreview, previewError, viewCandidate,
    adoptedState, loadingAdoptedState, adoptedStateError, loadAdoptedState,
    liveStage, liveUtterance, liveSavedUtterances, liveSpeakerEmotions, streamConnected, appStreamRequest, onAppStreamMessage,
    pause, reset };
}
