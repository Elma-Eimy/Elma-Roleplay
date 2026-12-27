<template>
  <view class="page-container group-chat-page"
    :style="paletteStyle"
    :class="[`font-${chatSettingsStore.readingPrefs.fontScale}`, `family-${chatSettingsStore.readingPrefs.fontFamily || 'sans'}`, `spacing-${chatSettingsStore.readingPrefs.lineSpacing}`,
      `style-${chatSettingsStore.readingPrefs.bubbleStyle}`, `theme-${chatSettingsStore.readingPrefs.colorTheme}`, `app-theme-${chatSettingsStore.readingPrefs.colorTheme}`,
      { 'is-immersive': isImmersive && !isSplitStage, 'is-split-stage': isSplitStage, 'is-android': isAndroid, 'is-portrait-only': isImmersive && isPortraitOnly }]">
    <SeasonScene v-if="!isImmersive" quiet />
    <ChatSceneBackground :src="backgroundUrl" :immersive="isImmersive && !isSplitStage" :wide="isWideScreen" @unavailable="onBackgroundUnavailable" />
    <!-- #ifdef APP-PLUS -->
    <ChatStreamBridge :request="appStreamRequest" @message="onAppStreamMessage" />
    <!-- #endif -->
    <ChatPortraitStage
      v-if="isSplitStage"
      :src="backgroundUrl"
      :title="backgroundMember?.character.name || group?.title || '群聊故事'"
      :subtitle="group?.title || ''"
      :members="stageMembers"
      :pinned-persona-id="focusedPersona"
      can-expand
      @unavailable="onBackgroundUnavailable"
      @expand="isPortraitOnly = true"
      @select-member="toggleStageFocus"
      @reset-focus="focusedPersona = null"
    />
    <view v-if="isImmersive && isPortraitOnly" class="portrait-only-overlay" @tap="isPortraitOnly = false">
      <view class="portrait-exit-pill"><text class="portrait-exit-text">返回对话</text></view>
    </view>
    <view class="chat-stage-right">
      <ChatHeader
        :character-name="group?.title || '群聊故事'" :current-mood="memberNames || '群聊'"
        :avatar-url="activeMembers[0] ? getAvatarUrl(activeMembers[0].character.avatar_path || '', 'sm') : ''"
        :group-avatars="headerGroupAvatars"
        :is-android="isAndroid" :show-portrait-toggle="isImmersive && !isSplitStage" @back="backToList" @open-status="openDetails"
        @toggle-portrait-view="isPortraitOnly = true"
      />
      <view class="chat-workspace">
      <view class="chat-conversation">
        <GroupRoundList
          ref="roundListRef"
          :group="group"
          :error="error"
          :needs-selection="needsSelection"
          :chronological-rounds="chronologicalRounds"
          :loading="loading"
          :loading-rounds="loadingRounds"
          :rounds-error="roundsError"
          :has-more-rounds="hasMoreRounds"
          :deleting="deleting"
          :operation-busy="operationBusy"
          :optimistic-user-content="optimisticUserContent"
          :optimistic-observe="optimisticObserve"
          :waiting-members="waitingMembers"
          :immersive="isImmersive && !isSplitStage"
          :pending-round-tab="pendingRoundTab"
          :view-context="roundViewContext"
          :live-utterance="liveUtterance"
          :live-saved-utterances="liveSavedUtterances || {}"
          :live-stage="liveStage"
          :active-candidate-id="current?.active_operation?.candidate_id ?? null"
          :scroll-top="scrollTop"
          :scroll-into-view-id="scrollIntoViewId"
          :scroll-with-animation="scrollWithAnimation"
          :show-jump-button="hasUnreadBelow || (!isPinnedToBottom && (chronologicalRounds.length > 0 || !!optimisticUserContent || optimisticObserve))"
          :has-unread="hasUnreadBelow"
          :is-empty="!!group && !rounds.length && !optimisticUserContent && !optimisticObserve && !roundsError && !hasGreetings && !loadingRounds"
          empty-title="故事从这里开始"
          empty-description="写下你的行动或台词，让角色回应你。"
          @reach-top="onReachTop"
          @scroll-metrics="updateScrollMetrics"
          @jump-to-bottom="onJumpToBottom"
          @retry="retry"
          @load-more="moreRounds"
          @retry-rounds="retryRounds"
          @select-round-tab="setRoundTab"
          @round-action="onRoundAction"
        />
        <view v-if="group" class="group-composer">
          <view v-if="showFeedbackBanner" class="composer-feedback" :class="{ 'is-error': !!operationError }" role="status">
            <text class="feedback-copy">{{ composerFeedback }}</text>
            <button v-if="historyStale && !operationBusy" class="feedback-action" :disabled="loading || loadingRounds" @tap="refreshRounds">刷新</button>
            <view v-else-if="operationError && (pending || current?.active_operation)" class="feedback-actions">
              <button class="feedback-action" :disabled="recovering || submitting || loading" @tap="state.recover">{{ recovering ? '查询中' : '查询结果' }}</button>
              <button v-if="canResolveMissing" class="feedback-action" :disabled="recovering || submitting || loading" @tap="resolveMissingRequest">核对并解锁</button>
            </view>
          </view>
          <ChatComposer
            :model-value="optimisticUserContent ? '' : draft"
            :use-reasoning="chatSettingsStore.useReasoning"
            :model-summary="chatSettingsStore.modelSummary"
            :is-focused="isFocused"
            :is-android="isAndroid"
            :keyboard-height="keyboardHeight"
            :wrapper-style="inputWrapperStyle"
            :is-generating="operationBusy"
            :can-stop="canCancel"
            :stopping="cancelling"
            :disabled="composerDisabled"
            :send-disabled="!canSendEffective"
            :character-name="group.title || '群聊成员'"
            :placeholder="composerPlaceholder"
            :maxlength="20000"
            @update:model-value="draft = $event"
            @open-model-settings="openModelSettings"
            @focus-change="onFocusChange"
            @line-change="followNewContent"
            @send="send"
            @stop="stopGeneration"
          >
            <template #toolbar-extra>
              <view
                class="composer-meta-pill is-pacing"
                :class="{
                  'is-disabled': pacingControlDisabled,
                  'is-immersive': isImmersive && !isSplitStage,
                }"
                role="button"
                :aria-label="`切换聊天节奏，当前：${pacingCompactLabel}`"
                :aria-disabled="pacingControlDisabled"
                tabindex="0"
                @tap="!pacingControlDisabled && cyclePacing()"
                @keydown.enter.prevent="!pacingControlDisabled && cyclePacing()"
                @keydown.space.prevent="!pacingControlDisabled && cyclePacing()"
              >
                <text class="composer-meta-key">节奏</text>
                <text class="composer-meta-sep">·</text>
                <text class="composer-meta-value">{{ pacingCompactLabel }}</text>
              </view>
            </template>
            <template #toolbar-right>
              <view
                class="composer-meta-pill is-observe"
                :class="{
                  'is-disabled': !canObserve,
                  'is-subdued': canObserve && hasDraftContent,
                  'is-immersive': isImmersive && !isSplitStage,
                }"
                role="button"
                aria-label="先不插话，让角色继续聊"
                :aria-disabled="!canObserve"
                tabindex="0"
                @tap="canObserve && observe()"
                @keydown.enter.prevent="canObserve && observe()"
                @keydown.space.prevent="canObserve && observe()"
              >
                <text class="composer-meta-label">继续聊</text>
                <text class="composer-meta-arrow">›</text>
              </view>
            </template>
          </ChatComposer>
        </view>
      </view>
    </view>
    </view>
    <PromptPreviewModal :is-open="promptPreview !== null" :messages="promptPreview?.messages || []" :token-estimate="promptPreview?.token_estimate" @close="promptPreview = null" />
    <GenerationSettingsSheet :is-open="isModelSettingsOpen" @close="isModelSettingsOpen = false" />
    <GroupChatDrawer
      v-if="group && drawerMember && drawerMemberState"
      :is-open="showDetails"
      :group="group"
      :member="drawerMember"
      :member-state="drawerMemberState"
      :has-adopted-state-view="!current?.latest?.candidate_id || !!adoptedState"
      :background-mode="backgroundMode"
      :hide-delete="!canDelete"
      :operation-busy="operationBusy"
      :loading-adopted-state="loadingAdoptedState"
      :adopted-state-error="adoptedStateError"
      :portrait-data="portraitData"
      :portrait-options="portraitOptions"
      :loading-portraits="loadingPortraits"
      :portrait-writing="portraitWriting"
      :portrait-error="portraitError"
      :can-choose-portrait="canChoosePortrait"
      :loading-group="loading"
      :deleting="deleting"
      :group-error="error"
      :focused-persona-id="focusedPersona"
      :pacing="currentPacing"
      :pacing-saving="pacingSaving"
      :can-edit-state="canEditMemberState"
      :adopted-candidate-id="adoptedState?.state_preview.candidate_id ?? null"
      :save-member-state="state.updateMemberRoleState"
      :save-shared-setting="saveSharedSetting"
      :shared-setting-saving="sharedSettingSaving"
      :member-mutating="memberMutating"
      :prompt-error="promptError"
      :renaming="renaming"
      @close="showDetails = false"
      @update:background-mode="setBackgroundMode"
      @update:focused-persona-id="focusedPersona = $event"
      @update:pacing="changePacing"
      @rename-group="openRenameModal"
      @delete-session="remove"
      @select-member="drawerPersonaId = $event"
      @toggle-member-mute="toggleMemberMute"
      @open-invite-member="openInviteModal"
      @leave-member="confirmLeaveMember"
      @restore-member="restoreMemberToGroup"
      @open-prompt-preview="openMemberPrompt"
      @open-memory-view="openMemberMemories"
      @refresh-state="state.loadAdoptedState"
      @refresh-group="state.load"
      @choose-portrait="state.choosePortrait"
      @load-portrait-options="state.loadPortraitOptions"
      @refresh-portraits="state.refreshPortraits"
    />
    <MemoryManagerModal v-if="group && memoryPersonaId" :key="`${group.session_id}:${memoryPersonaId}`" :is-open="true" :session-id="group.session_id" :group-persona-id="memoryPersonaId" :read-only="memoryModalReadOnly" :context-title="`${group.title} · ${group.members.find(member => member.persona_id === memoryPersonaId)?.character.name || ''}`" local-label="群内记忆" @close="memoryPersonaId = null" />
    <GroupCandidateModal
      :is-open="showCandidates"
      :group="group"
      :current="current"
      :candidate-round-id="candidateRoundId"
      :candidates="candidates"
      :loading-candidates="loadingCandidates"
      :candidates-error="candidatesError"
      :has-more-candidates="hasMoreCandidates"
      :preview="preview"
      :loading-preview="loadingPreview"
      :preview-error="previewError"
      :submitting="submitting"
      :deleting="deleting"
      :locked="locked"
      :can-generate="canGenerate"
      :is-android="isAndroid"
      @close="showCandidates = false"
      @refresh="state.loadCandidates($event)"
      @load-more="state.loadCandidates($event, true)"
      @view="(roundId, candidateId) => state.viewCandidate(roundId, candidateId)"
      @select="selectCandidate"
      @resume="resumeCandidate"
    />
    <RenameSessionModal
      :is-open="isRenameOpen"
      :title="renameInput"
      heading="重命名群聊"
      placeholder="请输入新的群聊标题…"
      :saving="renaming"
      @close="cancelRename"
      @save="submitRename"
    />
    <GroupMemberInviteModal
      v-if="group"
      :is-open="isInviteOpen"
      :members="group.members"
      :active-count="activeMembers.length"
      :saving="memberMutating"
      :is-android="isAndroid"
      :error-message="inviteError"
      @close="isInviteOpen = false"
      @confirm="submitInviteMember"
    />
    <AppConfirmModal
      :is-open="confirmState.isOpen"
      :title="confirmState.title"
      :content="confirmState.content"
      :confirm-text="confirmState.confirmText"
      :cancel-text="confirmState.cancelText"
      :show-cancel="confirmState.showCancel"
      :tone="confirmState.tone"
      :is-android="isAndroid"
      @confirm="handleConfirm"
      @cancel="handleCancel"
    />
  </view>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";
import { onLoad, onShow, onHide, onUnload, onResize } from "@dcloudio/uni-app";
import SeasonScene from "@/components/common/SeasonScene.vue";
import ChatSceneBackground from "@/components/chat/ChatSceneBackground.vue";
import ChatPortraitStage from "@/components/chat/ChatPortraitStage.vue";
import ChatStreamBridge from "@/components/chat/ChatStreamBridge.vue";
import GroupChatDrawer from "@/components/chat/GroupChatDrawer.vue";
import GroupCandidateModal from "@/components/chat/GroupCandidateModal.vue";
import GroupMemberInviteModal from "@/components/chat/GroupMemberInviteModal.vue";
import MemoryManagerModal from "@/components/chat/MemoryManagerModal.vue";
import PromptPreviewModal from "@/components/chat/PromptPreviewModal.vue";
import RenameSessionModal from "@/components/common/RenameSessionModal.vue";
import AppConfirmModal from "@/components/common/AppConfirmModal.vue";
import { compileGroupMemberPrompt } from "@/api/groupSessions";
import type { AddGroupMemberParams, GroupCandidateSummary, GroupPacing, GroupPromptPreview } from "@/types/groupSessions";
import GenerationSettingsSheet from "@/components/chat/GenerationSettingsSheet.vue";
import { useChatSettingsStore } from "@/store/chatSettingsStore";
import { getBaseUrl, USE_MOCK } from "@/api/config";
import { STORY_PALETTES } from "@/composables/useStoryKeepsakes";
import ChatHeader from "@/components/chat/ChatHeader.vue";
import ChatComposer from "@/components/chat/ChatComposer.vue";
import { useChatScroll } from "@/composables/useChatScroll";
import GroupRoundList from "@/components/chat/GroupRoundList.vue";
import { getAvatarUrl } from "@/api/characters";
import { useGroupSessionDetail } from "@/composables/useGroupSessions";
import {
  areAllActiveGroupMembersMuted,
  buildGroupContinuationCopy,
  buildGroupHeaderAvatars,
  buildGroupStageMembers,
  buildGroupWaitingSubtitle,
  canEditGroupMemberState,
  canObserveGroupRound,
  getActiveGroupMembers,
  hasPausedOrFailedPending,
  isGroupRoundGenerating,
  isGroupRoundRegenerating,
  nextGroupPacing,
  resolveActiveRoundTab,
  resolveDisplayedUtterances,
  resolveGroupComposerFeedback,
  resolveGroupPacing,
  resolveGroupPacingLabel,
  type GroupRoundTab,
  type GroupRoundViewContext,
} from "@/utils/groupDetailView";
import { loadChatDraft, saveChatDraft, clearChatDraft } from "@/utils/chatDrafts";

const promptPreview = ref<GroupPromptPreview | null>(null);
const promptLoading = ref(false), promptError = ref("");
let promptVersion = 0;
async function openMemberPrompt(personaId: number) {
  if (!group.value || promptLoading.value) return;
  const version = ++promptVersion, sessionId = group.value.session_id, server = getBaseUrl();
  const valid = () => version === promptVersion && group.value?.session_id === sessionId && getBaseUrl() === server;
  promptLoading.value = true; promptError.value = "";
  try {
    const result = await compileGroupMemberPrompt(sessionId, personaId);
    if (valid()) { showDetails.value = false; promptPreview.value = result; }
  } catch (cause) {
    if (valid()) {
      const msg = cause instanceof Error ? cause.message : String(cause);
      promptError.value = msg;
      uni.showToast({ title: msg || "暂无法预览提示词", icon: "none", duration: 2600 });
    }
  }
  finally { if (valid()) promptLoading.value = false; }
}

let activeDraftSessionId: number | null = null;
let activeDraftServer = "";
let hydratingDraft = false;
let deletingDraftTarget: { id: number; server: string } | null = null;
const backToList = () => uni.navigateBack({ fail: () => uni.switchTab({ url: "/pages/index/index" }) });
const onGroupDeleted = () => {
  if (deletingDraftTarget) {
    clearChatDraft("group", deletingDraftTarget.id, deletingDraftTarget.server);
    deletingDraftTarget = null;
  }
  backToList();
};
const chatSettingsStore = useChatSettingsStore();
let useAppStreamBridge = false;
// #ifdef APP-PLUS
useAppStreamBridge = true;
// #endif
const state = useGroupSessionDetail(
  onGroupDeleted,
  id => chatSettingsStore.requestGeneration(id, { ...chatSettingsStore.selection }),
  { appStreamBridge: useAppStreamBridge }
);
const { group, loading, deleting, pacingSaving, sharedSettingSaving, memberMutating, error, needsSelection, rounds, loadingRounds, roundsError, hasMoreRounds,
  current, canGenerate, draft, submitting, submittingKind, submittedMode, submittedContent, submittedBaseRoundId, recovering, cancelling, operationError, notice, pending, operationBusy, locked, historyStale, canDelete, canResolveMissing,
  canSend, canRegenerate, canDiscard, canCancel, candidates, candidateRoundId, loadingCandidates, candidatesError,
  hasMoreCandidates, preview, loadingPreview, previewError, adoptedState, loadingAdoptedState, adoptedStateError,
  portraitData, loadingPortraits, portraitWriting, portraitError, portraitOptions, canChoosePortrait,
  liveStage, liveUtterance, liveSavedUtterances, liveSpeakerEmotions, appStreamRequest, onAppStreamMessage } = state;
watch(
  () => group.value?.session_id,
  (nextId) => {
    if (!nextId) {
      activeDraftSessionId = null;
      activeDraftServer = "";
      return;
    }
    const server = getBaseUrl();
    if (nextId !== activeDraftSessionId || server !== activeDraftServer) {
      activeDraftSessionId = nextId;
      activeDraftServer = server;
      const saved = loadChatDraft("group", nextId, server);
      if (saved || typeof draft.value !== "string" || !draft.value) {
        hydratingDraft = true;
        draft.value = saved;
        hydratingDraft = false;
      }
    }
  },
  { flush: "sync", immediate: true }
);
watch(
  draft,
  (value) => {
    if (hydratingDraft || activeDraftSessionId === null || activeDraftServer !== getBaseUrl()) return;
    saveChatDraft("group", activeDraftSessionId, typeof value === "string" ? value : "", activeDraftServer);
  },
  { flush: "sync" }
);
const composerFeedback = computed(() => resolveGroupComposerFeedback({
  operationError: operationError.value,
  current: current.value,
  canGenerate: canGenerate.value,
  pendingKind: pending.value?.kind ?? null,
  members: group.value?.members || [],
  historyStale: historyStale.value,
  operationBusy: operationBusy.value,
  notice: notice.value,
  canSend: canSend.value,
  rounds: rounds.value,
}));
const isSoftTurnFeedback = computed(() =>
  !operationError.value
  && !historyStale.value
  && !operationBusy.value
  && composerFeedback.value === "轮到你了"
);
const showFeedbackBanner = computed(() => !!composerFeedback.value && !isSoftTurnFeedback.value);
const composerPlaceholder = computed(() => (isSoftTurnFeedback.value ? "轮到你了，写下接下来的故事…" : ""));
const palette = STORY_PALETTES[0];
const paletteStyle = { '--story-accent': palette.color, '--story-soft': palette.soft, '--story-mist': palette.mist };
const hasGreetings = computed(() => !!group.value?.members.some(member => member.greeting_content?.trim()));
const backgroundMode = ref<'clean' | 'character'>('character');
const focusedPersona = ref<number | null>(null);
const isPortraitOnly = ref(false);
const isWideScreen = ref(uni.getSystemInfoSync().windowWidth >= 900);
const drawerPersonaId = ref<number | null>(null);
const memoryPersonaId = ref<number | null>(null);
const activeMembers = computed(() => getActiveGroupMembers(group.value?.members || []));
const allActiveMembersMuted = computed(() => areAllActiveGroupMembersMuted(group.value?.members || []));
const drawerMember = computed(() =>
  group.value?.members.find(member => member.persona_id === drawerPersonaId.value)
  || activeMembers.value[0]
  || group.value?.members[0]
);
const drawerMemberState = computed(() => {
  const member = drawerMember.value;
  if (!member) return null;
  return adoptedState.value?.state_preview.members.find(row => row.persona_id === member.persona_id)
    || { persona_id: member.persona_id, ...member.state, insights: [] };
});
const openMemberMemories = (personaId?: number) => {
  const target = personaId ?? drawerMember.value?.persona_id;
  if (target) {
    memoryPersonaId.value = target;
    showDetails.value = false;
  }
};
const memoryModalReadOnly = computed(() => {
  if (USE_MOCK || operationBusy.value || deleting.value) return true;
  if (!memoryPersonaId.value || !group.value) return true;
  const target = group.value.members.find(member => member.persona_id === memoryPersonaId.value);
  return !!target?.left_at;
});

const lastSpokenRound = computed(() => rounds.value.find(round => round.utterances.length > 0));
const lastStreamedSavedSpeakerId = computed(() => {
  const active = current.value?.active_operation;
  if (!active) return null;
  const rows = (liveSavedUtterances.value || {})[`${active.round_id}:${active.candidate_id}`];
  return rows && rows.length ? rows[rows.length - 1].speaker_persona_id : null;
});
const activeSpeaker = computed(() => {
  const id = liveUtterance.value?.speaker_persona_id ?? current.value?.active_operation?.speaking_persona_id;
  return id ? group.value?.members.find(member => member.persona_id === id) || null : null;
});
const backgroundMember = computed(() => {
  const latest = lastSpokenRound.value;
  const lastSpeaker = latest?.utterances[latest.utterances.length - 1]?.speaker_persona_id;
  const preferredId = focusedPersona.value ?? activeSpeaker.value?.persona_id ?? lastStreamedSavedSpeakerId.value ?? lastSpeaker;
  return activeMembers.value.find(member => member.persona_id === preferredId)
    || activeMembers.value[0]
    || group.value?.members[0];
});
const backgroundPath = computed(() => {
  const member = backgroundMember.value;
  if (!member) return '';
  const selection = [portraitData.value?.members, rounds.value[0]?.portraits, lastSpokenRound.value?.portraits]
    .map(rows => rows?.find(row => row.persona_id === member.persona_id)).find(row => row !== undefined);
  return selection?.image_path || member.character.avatar_path || '';
});
const failedBackgrounds = ref<string[]>([]);
const backgroundUrl = computed(() => [backgroundPath.value, backgroundMember.value?.character.avatar_path]
  .filter((path): path is string => !!path).map(path => getAvatarUrl(path)).find(url => !failedBackgrounds.value.includes(url)) || '');
const isImmersive = computed(() => backgroundMode.value === 'character' && !!backgroundUrl.value);
const isSplitStage = computed(() => isImmersive.value && isWideScreen.value && !isPortraitOnly.value);
const onBackgroundUnavailable = (event: Event) => {
  const target = event.currentTarget as unknown as { dataset?: { source?: string } };
  const source = target?.dataset?.source;
  if (!source || failedBackgrounds.value.includes(source)) return;
  const knownUrls = new Set([backgroundUrl.value, ...stageMembers.value.map(item => item.imageUrl)].filter(Boolean));
  if (knownUrls.has(source)) failedBackgrounds.value = [...failedBackgrounds.value, source];
};
const toggleStageFocus = (personaId: number) => {
  focusedPersona.value = focusedPersona.value === personaId ? null : personaId;
};
const backgroundKey = () => `group_background_mode:${getBaseUrl()}:${group.value?.session_id}`;
const setBackgroundMode = (mode: 'clean' | 'character') => {
  backgroundMode.value = mode;
  try { uni.setStorageSync(backgroundKey(), mode); } catch { /* The current view still uses the selected mode. */ }
};
watch([current, loading, loadingRounds, operationBusy], () => {
  if (group.value && current.value && !loading.value && !loadingRounds.value && !operationBusy.value) {
    void state.loadPortraits();
    if (showDetails.value) void state.loadAdoptedState();
  }
});
const roundListRef = ref<InstanceType<typeof GroupRoundList> | null>(null);
onResize(({ size }) => {
  if (size) isWideScreen.value = size.windowWidth >= 900;
  roundListRef.value?.measureViewport();
});
const openDetails = () => {
  showDetails.value = true;
  void state.loadAdoptedState();
  void state.loadPortraits();
};
const showDetails = ref(false), showCandidates = ref(false), isFocused = ref(false);
const isModelSettingsOpen = ref(false);
const openModelSettings = () => {
  if (!group.value) return;
  chatSettingsStore.activateSession(group.value.session_id);
  showDetails.value = false;
  isModelSettingsOpen.value = true;
};
let pageViewVersion = 0;
watch(() => group.value?.session_id, () => { pageViewVersion++; }, { flush: 'sync' });
const { scrollTop, scrollIntoViewId, scrollWithAnimation, keyboardHeight, isAndroid, isPinnedToBottom,
  followNewContent, pinToBottom, updateScrollMetrics, maintainScrollPosition, hasUnreadBelow, resetPinState, triggerPhasedScroll } = useChatScroll();
const inputWrapperStyle = computed(() => keyboardHeight.value > 0 ? { paddingBottom: '14rpx' } : {});
const onFocusChange = (focused: boolean) => {
  isFocused.value = focused;
  if (focused) triggerPhasedScroll();
};
const chronologicalRounds = computed(() => [...rounds.value].sort((a, b) => a.round_index - b.round_index));
type GroupRoundItem = (typeof chronologicalRounds.value)[number];
const pendingRoundTab = ref<Record<number, GroupRoundTab>>({});
const activeOperationKind = computed(() => submittingKind.value || pending.value?.kind || current.value?.active_operation?.kind || null);
const stageAdoptedStates = computed(() => {
  const base = adoptedState.value?.state_preview.members || [];
  const liveEmotions = liveSpeakerEmotions.value || {};
  const emotionKeys = Object.keys(liveEmotions);
  if (!emotionKeys.length) return base.length ? base : null;
  const map = new Map<number, { persona_id: number; current_mood?: string | null }>();
  for (const row of base) map.set(row.persona_id, { ...row });
  for (const [pidText, mood] of Object.entries(liveEmotions)) {
    const pid = Number(pidText);
    if (Number.isFinite(pid)) map.set(pid, { persona_id: pid, current_mood: mood });
  }
  return Array.from(map.values());
});
const stageMembers = computed(() => {
  const latest = lastSpokenRound.value;
  const lastSpeakerId = lastStreamedSavedSpeakerId.value ?? latest?.utterances[latest.utterances.length - 1]?.speaker_persona_id ?? null;
  return buildGroupStageMembers({
    members: group.value?.members || [],
    portraitLayers: [portraitData.value?.members, rounds.value[0]?.portraits, latest?.portraits],
    adoptedStates: stageAdoptedStates.value,
    focusedPersonaId: focusedPersona.value,
    activeSpeakerPersonaId: activeSpeaker.value?.persona_id ?? null,
    lastSpeakerPersonaId: lastSpeakerId,
    failedUrls: failedBackgrounds.value,
    resolveUrl: (path) => getAvatarUrl(path),
  });
});
const hasPersistedNewSendRound = computed(() => {
  if (submittedBaseRoundId.value === null) return chronologicalRounds.value.length > 0;
  return chronologicalRounds.value.some(round => round.round_id > submittedBaseRoundId.value!);
});
const optimisticUserContent = computed(() => (
  !operationError.value && activeOperationKind.value === "send" && operationBusy.value && !hasPersistedNewSendRound.value
    && submittedMode.value !== "observe"
    ? (submittedContent.value || "")
    : ""
));
const optimisticObserve = computed(() => (
  !operationError.value && activeOperationKind.value === "send" && operationBusy.value && !hasPersistedNewSendRound.value
    && submittedMode.value === "observe"
));
const composerDisabled = computed(() => !!optimisticUserContent.value || optimisticObserve.value);
const hasDraftContent = computed(() => !optimisticUserContent.value && draft.value.trim().length > 0);
const canSendEffective = computed(() => canSend.value && !allActiveMembersMuted.value && !memberMutating.value);
const canGenerateEffective = computed(() => canGenerate.value && !allActiveMembersMuted.value && !memberMutating.value);
const canRegenerateEffective = computed(() => canRegenerate.value && !allActiveMembersMuted.value && !memberMutating.value);
const canObserve = computed(() =>
  !allActiveMembersMuted.value
  && !memberMutating.value
  && canObserveGroupRound({
    canSend: canSend.value,
    roundCount: rounds.value.length,
    hasGreetings: hasGreetings.value,
  })
);
const canEditMemberState = computed(() => canEditGroupMemberState({
  useMock: USE_MOCK,
  operationBusy: operationBusy.value,
  loading: loading.value,
  deleting: deleting.value,
  historyStale: historyStale.value,
  hasAdoptedStateView: !current.value?.latest?.candidate_id || !!adoptedState.value,
  memberArchived: !!drawerMember.value?.left_at,
  current: current.value,
  rounds: rounds.value,
}));
const currentPacing = computed(() => resolveGroupPacing(group.value?.pacing));
const pacingCompactLabel = computed(() => resolveGroupPacingLabel(currentPacing.value, true));
const pacingControlDisabled = computed(() => operationBusy.value || deleting.value || pacingSaving.value || loading.value || !group.value);
const changePacing = async (next: GroupPacing) => {
  const ok = await state.updatePacing(next);
  if (ok) {
    uni.showToast({ title: `节奏已切为「${resolveGroupPacingLabel(next)}」`, icon: "none", duration: 1600 });
  } else if (error.value) {
    uni.showToast({ title: error.value, icon: "none" });
  }
};
const cyclePacing = () => {
  void changePacing(nextGroupPacing(currentPacing.value));
};
const waitingMembers = computed(() => activeMembers.value.slice(0, 3));
const roundViewContext = computed<GroupRoundViewContext>(() => ({
  current: current.value,
  chronologicalRounds: chronologicalRounds.value,
  operationBusy: !!operationBusy.value,
  operationError: operationError.value || "",
  activeOperationKind: activeOperationKind.value,
  hasPersistedNewSendRound: hasPersistedNewSendRound.value,
  activeSpeakerName: activeSpeaker.value?.character.name || null,
  memberNames: memberNames.value,
  callCount: current.value?.active_operation?.call_count ?? 0,
  submitting: !!submitting.value,
  deleting: !!deleting.value,
  loading: !!loading.value,
  locked: !!locked.value,
  canGenerate: !!canGenerateEffective.value,
  loadingCandidates: !!loadingCandidates.value,
  canRegenerate: !!canRegenerateEffective.value,
  canDiscard: !!canDiscard.value,
}));
const isRoundRegenerating = (round: GroupRoundItem) => isGroupRoundRegenerating(round, roundViewContext.value);
const isRoundGenerating = (round: GroupRoundItem) => isGroupRoundGenerating(round, roundViewContext.value);
const hasPausedOrFailedPendingCandidate = (round: GroupRoundItem) => hasPausedOrFailedPending(round, roundViewContext.value);
const activeRoundTab = (round: GroupRoundItem): GroupRoundTab =>
  resolveActiveRoundTab(round, pendingRoundTab.value, roundViewContext.value);
const setRoundTab = (roundId: number, tab: GroupRoundTab) => {
  pendingRoundTab.value = { ...pendingRoundTab.value, [roundId]: tab };
};
const displayedUtterances = (round: GroupRoundItem) => resolveDisplayedUtterances(round, activeRoundTab(round));
const waitingSubtitle = (round?: GroupRoundItem) => buildGroupWaitingSubtitle(round, roundViewContext.value);
const continuationCopy = (round: GroupRoundItem) =>
  buildGroupContinuationCopy(displayedUtterances(round).length, activeSpeaker.value?.character.name || null);
const pendingDiscardRestore = ref<{ roundId: number; content: string } | null>(null);
watch(rounds, (list) => {
  const restore = pendingDiscardRestore.value;
  if (!restore) return;
  if (!list.some((row) => row.round_id === restore.roundId)) {
    pendingDiscardRestore.value = null;
    if (!draft.value.trim() && restore.content) {
      draft.value = restore.content;
      uni.showToast({ title: "已撤回并回填到输入框", icon: "none" });
    }
  }
});

const stopGeneration = () => {
  void state.cancelActiveOperation();
};

const isRenameOpen = ref(false);
const renameInput = ref("");
const renaming = ref(false);
const isInviteOpen = ref(false);
const inviteError = ref("");

const saveSharedSetting = async (nextSetting: string | null) => {
  const ok = await state.updateSharedSetting(nextSetting);
  if (ok) {
    uni.showToast({ title: "共同设定已保存", icon: "success", duration: 1600 });
  } else if (error.value) {
    uni.showToast({ title: error.value, icon: "none" });
  }
  return ok;
};

const toggleMemberMute = async (personaId: number, isMuted: boolean) => {
  const ok = await state.setMemberMuted(personaId, isMuted);
  if (ok) {
    uni.showToast({ title: isMuted ? "已设为暂离" : "已恢复发言", icon: "none", duration: 1600 });
  } else if (error.value) {
    uni.showToast({ title: error.value, icon: "none" });
  }
};

const openInviteModal = () => {
  if (!group.value || operationBusy.value || deleting.value || memberMutating.value) return;
  inviteError.value = "";
  showDetails.value = false;
  isInviteOpen.value = true;
};

const submitInviteMember = async (params: AddGroupMemberParams) => {
  inviteError.value = "";
  const updated = await state.addMember(params);
  if (updated) {
    isInviteOpen.value = false;
    const joined = updated.members[updated.members.length - 1];
    if (joined) drawerPersonaId.value = joined.persona_id;
    uni.showToast({ title: `${joined?.character.name || "新成员"} 已加入群聊`, icon: "success", duration: 1800 });
  } else if (error.value) {
    inviteError.value = error.value;
    uni.showToast({ title: error.value, icon: "none" });
  }
};

const confirmLeaveMember = async (personaId: number) => {
  const target = group.value?.members.find(item => item.persona_id === personaId);
  if (!target || memberMutating.value || operationBusy.value || deleting.value) return;
  const confirmed = await confirmAction(
    `请离 ${target.character.name}？`,
    "其历史发言与记忆会完整保留，后续也可在抽屉恢复归队。"
  );
  if (!confirmed) return;
  const updated = await state.leaveMember(personaId);
  if (updated) {
    if (focusedPersona.value === personaId) focusedPersona.value = null;
    uni.showToast({ title: `${target.character.name} 已退场`, icon: "none", duration: 1800 });
  } else if (error.value) {
    uni.showToast({ title: error.value, icon: "none" });
  }
};

const restoreMemberToGroup = async (personaId: number) => {
  const target = group.value?.members.find(item => item.persona_id === personaId);
  if (!target || memberMutating.value || operationBusy.value || deleting.value) return;
  const updated = await state.restoreMember(personaId);
  if (updated) {
    uni.showToast({ title: `${target.character.name} 已归队`, icon: "success", duration: 1800 });
  } else if (error.value) {
    uni.showToast({ title: error.value, icon: "none" });
  }
};
const openRenameModal = () => {
  if (!group.value || operationBusy.value || deleting.value) return;
  renameInput.value = group.value.title || "";
  showDetails.value = false;
  isRenameOpen.value = true;
};
const cancelRename = () => {
  if (renaming.value) return;
  isRenameOpen.value = false;
  renameInput.value = "";
};
const submitRename = async (nextTitle?: string) => {
  const trimmed = (typeof nextTitle === "string" ? nextTitle : renameInput.value).trim();
  if (!trimmed || renaming.value) return;
  renaming.value = true;
  try {
    const ok = await state.rename(trimmed);
    if (ok) {
      isRenameOpen.value = false;
      renameInput.value = "";
      uni.showToast({ title: "已重命名", icon: "success" });
    } else if (error.value) {
      uni.showToast({ title: error.value, icon: "none" });
    }
  } finally {
    renaming.value = false;
  }
};

const onRoundAction = (key: string, round: GroupRoundItem) => {
  if (key === "candidates") void openCandidates(round.round_id);
  else if (key === "resume") {
    followNewContent();
    void state.resumeRound(round, confirmResume);
  }
  else if (key === "regenerate") {
    followNewContent();
    void state.command("regenerate");
  }
  else if (key === "discard") {
    const target = { roundId: round.round_id, content: round.user_content };
    pendingDiscardRestore.value = target;
    void state.command("discard", undefined, confirmDiscard).then(() => {
      if (operationError.value || (!operationBusy.value && !pending.value)) {
        if (pendingDiscardRestore.value?.roundId === target.roundId && rounds.value.some((row) => row.round_id === target.roundId)) {
          pendingDiscardRestore.value = null;
        }
      }
    });
  }
};
const onJumpToBottom = () => {
  scrollWithAnimation.value = true;
  pinToBottom();
};
const onReachTop = () => {
  if (hasMoreRounds.value && !loading.value && !loadingRounds.value && !deleting.value && !operationBusy.value) {
    void moreRounds();
  }
};
watch(() => {
  const latest = chronologicalRounds.value[chronologicalRounds.value.length - 1];
  const base = latest
    ? JSON.stringify([latest.round_id, latest.status, latest.utterances, latest.pending_candidate])
    : "";
  const live = liveUtterance.value;
  const savedCount = Object.values(liveSavedUtterances.value || {}).reduce((sum, rows) => sum + rows.length, 0);
  const liveStamp = live
    ? `${live.round_id}:${live.candidate_id}:${live.sequence}:${live.speaker_persona_id}:${live.content.length}:${live.reasoning.length}`
    : "";
  return `${base}:${optimisticUserContent.value}:${optimisticObserve.value}:${activeOperationKind.value}:${operationBusy.value}:${savedCount}:${liveStamp}`;
}, () => followNewContent());
watch(() => group.value?.session_id, () => {
  drawerPersonaId.value = null; memoryPersonaId.value = null;
  pendingRoundTab.value = {};
  promptVersion++; promptPreview.value = null; promptLoading.value = false; promptError.value = "";
  pendingDiscardRestore.value = null; isRenameOpen.value = false; renameInput.value = ""; renaming.value = false;
  isInviteOpen.value = false; inviteError.value = "";
  isModelSettingsOpen.value = false;
  if (group.value) chatSettingsStore.activateSession(group.value.session_id);
  showDetails.value = false;
  showCandidates.value = false;
  focusedPersona.value = null;
  isPortraitOnly.value = false;
  failedBackgrounds.value = [];
  backgroundMode.value = 'character';
  try { if (uni.getStorageSync(backgroundKey()) === 'clean') backgroundMode.value = 'clean'; } catch {}
  resetPinState();
});
const send = () => {
  if (!canSendEffective.value || !draft.value.trim()) return;
  pinToBottom();
  void state.command('send');
};
const observe = () => {
  if (!canObserve.value) return;
  pinToBottom();
  void state.observeRound();
};
const openCandidates = async (roundId: number) => {
  const version = pageViewVersion, sessionId = group.value?.session_id, server = getBaseUrl();
  const valid = () => showCandidates.value && version === pageViewVersion && sessionId === group.value?.session_id
    && server === getBaseUrl() && candidateRoundId.value === roundId;
  showCandidates.value = true;
  await state.loadCandidates(roundId);
  if (!valid() || preview.value || loadingPreview.value) return;
  const list = candidates.value || [];
  if (!list.length) return;
  const preferred = list.find(item => item.selected || item.candidate_id === current.value?.latest?.candidate_id) || list[0];
  if (preferred) void state.viewCandidate(roundId, preferred.candidate_id);
};
const selectCandidate = async (candidate: GroupCandidateSummary) => {
  const targetId = candidate.candidate_id;
  await state.command('select', candidate);
  if (!operationError.value && (operationBusy.value || current.value?.latest?.candidate_id === targetId)) {
    showCandidates.value = false;
  }
};
const resumeCandidate = async (candidate: GroupCandidateSummary) => {
  await state.command('resume', candidate, confirmResume);
  if (!operationError.value && operationBusy.value) {
    showCandidates.value = false;
  }
};
const memberNames = computed(() => activeMembers.value.map(member => member.character.name).join(" · ") || "");
const headerGroupAvatars = computed(() =>
  buildGroupHeaderAvatars(activeMembers.value, path => getAvatarUrl(path, "sm"))
);
onLoad(options => state.setSessionId(Number(options?.sessionId)));
onShow(() => {
  if (group.value) chatSettingsStore.activateSession(group.value.session_id);
  void chatSettingsStore.refreshModels();
  state.show();
});
const confirmState = reactive({
  isOpen: false,
  title: "",
  content: "",
  confirmText: "确定",
  cancelText: "取消",
  showCancel: true,
  tone: "primary" as "primary" | "danger",
});
let pendingConfirmResolver: ((confirmed: boolean) => void) | null = null;
const resolveConfirm = (confirmed: boolean) => {
  const resolver = pendingConfirmResolver;
  pendingConfirmResolver = null;
  confirmState.isOpen = false;
  if (resolver) resolver(confirmed);
};
const confirm = (options: { title: string; content?: string; confirmText?: string; tone?: "primary" | "danger" }) => {
  resolveConfirm(false);
  confirmState.title = options.title;
  confirmState.content = options.content ?? "";
  confirmState.confirmText = options.confirmText ?? "确定";
  confirmState.cancelText = "取消";
  confirmState.showCancel = true;
  confirmState.tone = options.tone ?? "primary";
  confirmState.isOpen = true;
  return new Promise<boolean>((resolve) => {
    pendingConfirmResolver = resolve;
  });
};
const handleConfirm = () => resolveConfirm(true);
const handleCancel = () => resolveConfirm(false);
const resetConfirm = () => resolveConfirm(false);
const hide = () => { memoryPersonaId.value = null; promptVersion++; promptPreview.value = null; promptLoading.value = false; pageViewVersion++; isModelSettingsOpen.value = false; isInviteOpen.value = false; isFocused.value = false; showDetails.value = false; showCandidates.value = false; resetConfirm(); state.hide(); };
onHide(hide); onUnload(hide);
const refreshRounds = () => state.loadRounds();
const moreRounds = async () => {
  const anchor = chronologicalRounds.value[0]?.round_id;
  const version = pageViewVersion, sessionId = group.value?.session_id, server = getBaseUrl();
  const valid = () => version === pageViewVersion && sessionId === group.value?.session_id && server === getBaseUrl();
  const loaded = await state.loadRounds(true);
  if (loaded && valid() && anchor !== undefined) maintainScrollPosition(`group-round-${anchor}`, valid);
};
const retryRounds = () => state.retryRounds();
const confirmAction = (title: string, content: string) => confirm({ title, content });
const resolveMissingRequest = () => state.resolveMissing(() => confirmAction(
  "核对上次请求？", "若服务器已受理，将继续查询进度。若尚未受理，将阻止迟到的提交并保留草稿。不会重复发送。"
));
const confirmDiscard = () => confirmAction("撤回当前轮次？", "此轮将移出后续剧情，已确认的更早轮次不会撤销。");
const confirmResume = () => confirmAction("继续未完成候选？", "会沿用原参数，从最后保存的进度继续。未保存成功的步骤可能再次调用模型并产生费用。");
const retry = () => { if (needsSelection.value) backToList(); else void state.load(); };
const remove = () => {
  deletingDraftTarget = group.value ? { id: group.value.session_id, server: getBaseUrl() } : null;
  return state.remove(() => confirm({
    title: "删除整个群聊？",
    content: "全部成员与本群数据将被删除，来源单聊和角色卡会保留。此操作无法撤销。",
    confirmText: "删除群聊",
    tone: "danger",
  }));
};
</script>

<style scoped>
@import "./group.css";
@import "../../components/chat/chatTheme.css";
@import "./detail.css";
</style>
