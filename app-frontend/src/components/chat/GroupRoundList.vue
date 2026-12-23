<template>
  <ChatScrollShell
    ref="scrollShellRef"
    :scroll-top="scrollTop"
    :scroll-into-view-id="scrollIntoViewId"
    :scroll-with-animation="scrollWithAnimation"
    :show-jump-button="showJumpButton"
    :has-unread="hasUnread"
    :is-empty="isEmpty"
    :empty-title="emptyTitle"
    :empty-description="emptyDescription"
    @reach-top="emit('reach-top')"
    @scroll-metrics="emit('scroll-metrics', $event)"
    @jump-to-bottom="emit('jump-to-bottom')"
  >
    <AppStatusState v-if="loading && !group" kind="loading" title="正在读取群聊" />
    <AppStatusState
      v-else-if="!group"
      kind="error"
      title="暂时无法查看群聊"
      :description="error || '请返回故事列表重新选择群聊。'"
      :action-label="needsSelection ? '返回故事列表' : '重新加载'"
      @action="emit('retry')"
    />
    <view v-else class="group-transcript" :class="{ 'is-immersive': immersive }">
      <view v-if="hasMoreRounds" class="history-actions">
        <button class="history-pill" :disabled="loading || loadingRounds || deleting || operationBusy" @tap="emit('load-more')">
          <text class="history-pill-text">{{ loadingRounds ? '正在读取…' : '加载更早消息' }}</text>
        </button>
      </view>
      <text v-if="roundsError" class="group-error" role="alert">{{ roundsError }}</text>
      <button v-if="roundsError" class="group-action" :disabled="loading || loadingRounds || deleting" @tap="emit('retry-rounds')">重新读取发言</button>
      <template v-if="!hasMoreRounds">
        <ChatBubble
          v-for="member in group.members.filter(item => item.greeting_content)"
          :key="'greeting-' + member.persona_id"
          :message="{ id: -member.persona_id, role: 'assistant', status: 'done', content: member.greeting_content || '' }"
          :character-name="`${member.character.name} · 开场`"
          :avatar-url="getAvatarUrl(member.character.avatar_path || '', 'sm')"
          :speaker-accent="resolveGroupSpeakerAccent(member.persona_id, group.members)"
          :user-nickname="group.user_nickname"
          show-name
          read-only
        />
      </template>
      <AppStatusState v-if="loadingRounds && !chronologicalRounds.length" kind="loading" title="正在读取发言" />
      <view v-for="round in chronologicalRounds" :id="`group-round-${round.round_id}`" :key="round.round_id" class="saved-round">
        <view v-if="isObserve(round)" class="observe-round-divider" aria-label="旁观继续聊">
          <view class="observe-divider-line is-left" />
          <text class="observe-divider-label">你在一旁静静听着</text>
          <view class="observe-divider-line is-right" />
        </view>
        <ChatBubble
          v-else
          :message="{ id: -round.round_id * 10 - 1, role: 'user', status: 'done', content: round.user_content }"
          :user-nickname="group.user_nickname"
          read-only
        />
        <view v-if="hasPausedOrFailed(round)" class="round-candidate-switcher">
          <text class="switcher-caption">{{ round.pending_candidate?.error_code === 'resource_paused' ? '重新生成已暂停，可继续生成新候选或切回原采用回复。' : '重新生成未完成，以下为已保留草稿，尚未替换原采用回复。' }}</text>
          <view class="switcher-pills">
            <view
              class="switcher-pill"
              :class="{ 'is-active': activeTab(round) === 'pending' }"
              role="button"
              @tap="emit('select-round-tab', round.round_id, 'pending')"
            >
              <text class="switcher-pill-text">新候选草稿 ({{ round.pending_candidate?.utterances.length || 0 }})</text>
            </view>
            <view
              class="switcher-pill"
              :class="{ 'is-active': activeTab(round) === 'adopted' }"
              role="button"
              @tap="emit('select-round-tab', round.round_id, 'adopted')"
            >
              <text class="switcher-pill-text">当前采用 ({{ round.utterances.length }})</text>
            </view>
          </view>
        </view>
        <GroupUtterances
          v-if="displayed(round).length || roundLiveUtterance(round)"
          :utterances="displayed(round)"
          :members="group.members"
          :portraits="round.portraits"
          :user-nickname="group.user_nickname"
          :live-utterance="roundLiveUtterance(round)"
        />
        <GroupRoundWaiting
          v-if="isGenerating(round) && !roundLiveUtterance(round) && !displayed(round).length"
          mode="card"
          :members="waitingMembers"
          :title="waitingTitle(round)"
          :subtitle="waitingSubtitle(round)"
          :speaker-accent="activeSpeakerAccent"
          :immersive="immersive"
        />
        <GroupRoundWaiting
          v-else-if="isGenerating(round) && !roundLiveUtterance(round)"
          mode="continuation"
          :members="waitingMembers"
          :copy="continuationCopy(round)"
          :speaker-accent="activeSpeakerAccent"
          :immersive="immersive"
        />
        <text v-if="!isGenerating(round) && activeTab(round) === 'pending' && !displayed(round).length" class="group-copy round-notice">此新候选尚未生成任何角色发言。</text>
        <text v-if="!isGenerating(round) && activeTab(round) === 'adopted' && groupRoundNotice(round)" :class="round.status === 'failed' && round.error_code !== 'resource_paused' ? 'group-error round-notice' : 'group-copy round-notice'">{{ groupRoundNotice(round) }}</text>
        <view v-if="actionItems(round).length" class="round-actions" :class="{ 'is-historical': !isLatestRound(round) }">
          <ChatActionBar :items="actionItems(round)" :subtle="!isLatestRound(round)" @select="emit('round-action', $event, round)" />
        </view>
      </view>
      <view v-if="optimisticUserContent || optimisticObserve" id="group-round-optimistic" class="saved-round is-optimistic-round">
        <view v-if="optimisticObserve" class="observe-round-divider" aria-label="旁观继续聊">
          <view class="observe-divider-line is-left" />
          <text class="observe-divider-label">你在一旁静静听着</text>
          <view class="observe-divider-line is-right" />
        </view>
        <ChatBubble
          v-else
          :message="{ id: -999999, role: 'user', status: 'sending', content: optimisticUserContent }"
          :user-nickname="group.user_nickname"
          animate-entry
          read-only
        />
        <GroupUtterances
          v-if="optimisticLiveUtterance || optimisticSavedUtterances.length"
          :utterances="optimisticSavedUtterances"
          :members="group.members"
          :user-nickname="group.user_nickname"
          :live-utterance="optimisticLiveUtterance"
        />
        <GroupRoundWaiting
          v-if="!optimisticLiveUtterance && !optimisticSavedUtterances.length"
          mode="card"
          :members="waitingMembers"
          :title="waitingTitle()"
          :subtitle="waitingSubtitle()"
          :speaker-accent="activeSpeakerAccent"
          :immersive="immersive"
        />
        <GroupRoundWaiting
          v-else-if="!optimisticLiveUtterance"
          mode="continuation"
          :members="waitingMembers"
          :copy="optimisticContinuationCopy"
          :speaker-accent="activeSpeakerAccent"
          :immersive="immersive"
        />
      </view>
    </view>
  </ChatScrollShell>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import ChatBubble from "@/components/chat/ChatBubble.vue";
import ChatActionBar from "@/components/chat/ChatActionBar.vue";
import ChatScrollShell from "@/components/chat/ChatScrollShell.vue";
import GroupUtterances from "@/components/chat/GroupUtterances.vue";
import GroupRoundWaiting from "@/components/chat/GroupRoundWaiting.vue";
import AppStatusState from "@/components/common/AppStatusState.vue";
import { getAvatarUrl } from "@/api/characters";
import { groupRoundNotice } from "@/utils/groupRounds";
import type { ScrollMetrics } from "@/utils/chatDisplay";
import {
  buildGroupRelayCopy,
  buildGroupRoundActions,
  buildGroupWaitingSubtitle,
  buildGroupWaitingTitle,
  hasPausedOrFailedPending,
  isGroupRoundGenerating,
  isLatestGroupRound,
  isObserveGroupRound,
  mergeGroupRoundUtterances,
  resolveActiveRoundTab,
  resolveDisplayedUtterances,
  resolveGroupSpeakerAccent,
  resolveRoundLiveUtterance,
  resolveTargetRoundCandidateId,
  type GroupRoundTab,
  type GroupRoundViewContext,
} from "@/utils/groupDetailView";
import type {
  GroupLiveStage,
  GroupLiveUtterance,
  GroupRound,
  GroupSessionDetail,
  GroupSessionMember,
  GroupUtterance,
} from "@/types/groupSessions";

const props = withDefaults(defineProps<{
  group: GroupSessionDetail | null;
  error: string;
  needsSelection: boolean;
  chronologicalRounds: GroupRound[];
  loading: boolean;
  loadingRounds: boolean;
  roundsError: string;
  hasMoreRounds: boolean;
  deleting: boolean;
  operationBusy: boolean;
  optimisticUserContent: string;
  optimisticObserve?: boolean;
  waitingMembers: GroupSessionMember[];
  immersive: boolean;
  pendingRoundTab: Record<number, GroupRoundTab>;
  viewContext: GroupRoundViewContext;
  liveUtterance?: GroupLiveUtterance | null;
  liveSavedUtterances?: Record<string, GroupUtterance[]>;
  liveStage?: GroupLiveStage | null;
  activeCandidateId?: number | null;
  scrollTop: number;
  scrollIntoViewId: string;
  scrollWithAnimation: boolean;
  showJumpButton?: boolean;
  hasUnread?: boolean;
  isEmpty?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
}>(), {
  liveUtterance: null,
  liveSavedUtterances: () => ({}),
  liveStage: null,
  activeCandidateId: null,
  showJumpButton: false,
  hasUnread: false,
  isEmpty: false,
  emptyTitle: "故事从这里开始",
  emptyDescription: "写下你的行动或台词，让角色回应你。",
});

const emit = defineEmits<{
  (e: "reach-top"): void;
  (e: "scroll-metrics", metrics: ScrollMetrics): void;
  (e: "jump-to-bottom"): void;
  (e: "retry"): void;
  (e: "load-more"): void;
  (e: "retry-rounds"): void;
  (e: "select-round-tab", roundId: number, tab: GroupRoundTab): void;
  (e: "round-action", key: string, round: GroupRound): void;
}>();

const scrollShellRef = ref<InstanceType<typeof ChatScrollShell> | null>(null);
const measureViewport = () => scrollShellRef.value?.measureViewport();
defineExpose({ measureViewport });

const isGenerating = (round: GroupRound) => isGroupRoundGenerating(round, props.viewContext);
const isLatestRound = (round: GroupRound) =>
  isLatestGroupRound(round, props.viewContext.current, props.chronologicalRounds);
const activeSpeakerId = computed(() =>
  props.liveUtterance?.speaker_persona_id
  ?? props.viewContext.current?.active_operation?.speaking_persona_id
  ?? null
);
const activeSpeakerAccent = computed(() => {
  if (!activeSpeakerId.value || !props.group?.members?.length) return null;
  return resolveGroupSpeakerAccent(activeSpeakerId.value, props.group.members);
});
const isObserve = (round: GroupRound) => isObserveGroupRound(round);
const hasPausedOrFailed = (round: GroupRound) => hasPausedOrFailedPending(round, props.viewContext);
const activeTab = (round: GroupRound) => resolveActiveRoundTab(round, props.pendingRoundTab, props.viewContext);
const targetCandidateId = (round: GroupRound, tab: GroupRoundTab) =>
  resolveTargetRoundCandidateId(round, tab, isGenerating(round) ? props.activeCandidateId : null);
const displayed = (round: GroupRound) => {
  const tab = activeTab(round);
  const cid = targetCandidateId(round, tab);
  const stalePendingDraft =
    tab === "pending"
    && isGenerating(round)
    && !!cid
    && round.pending_candidate?.candidate_id !== cid;
  const base = stalePendingDraft ? [] : resolveDisplayedUtterances(round, tab);
  const streamed = cid ? props.liveSavedUtterances?.[`${round.round_id}:${cid}`] : undefined;
  return mergeGroupRoundUtterances(base, streamed);
};
const roundLiveUtterance = (round: GroupRound) =>
  resolveRoundLiveUtterance(
    round,
    activeTab(round),
    props.liveUtterance,
    displayed(round),
    props.activeCandidateId
  );
const optimisticRoundId = computed(() => {
  const opRoundId = props.viewContext.current?.active_operation?.round_id ?? props.liveUtterance?.round_id ?? null;
  if (!opRoundId || props.chronologicalRounds.some(row => row.round_id === opRoundId)) return null;
  return opRoundId;
});
const optimisticSavedUtterances = computed(() => {
  const rid = optimisticRoundId.value;
  const cid = props.activeCandidateId ?? props.liveUtterance?.candidate_id ?? null;
  if (!rid || !cid) return [];
  return props.liveSavedUtterances?.[`${rid}:${cid}`] ?? [];
});
const optimisticLiveUtterance = computed(() => {
  const live = props.liveUtterance;
  if (!live || props.chronologicalRounds.some(row => row.round_id === live.round_id)) return null;
  if (optimisticSavedUtterances.value.some(item => item.sequence === live.sequence)) return null;
  return live;
});
const optimisticContinuationCopy = computed(() =>
  buildGroupRelayCopy(
    optimisticSavedUtterances.value.length,
    props.viewContext.activeSpeakerName,
    props.liveStage
  )
);
const waitingTitle = (round?: GroupRound) => buildGroupWaitingTitle(round, props.viewContext);
const waitingSubtitle = (round?: GroupRound) => buildGroupWaitingSubtitle(round, props.viewContext);
const continuationCopy = (round: GroupRound) =>
  buildGroupRelayCopy(displayed(round).length, props.viewContext.activeSpeakerName, props.liveStage);
const actionItems = (round: GroupRound) => buildGroupRoundActions(round, props.viewContext);
</script>

<style scoped>
.group-transcript { flex: 1; display: flex; flex-direction: column; padding: 0 0 8rpx; }
.group-copy { display: block; color: var(--app-color-text-secondary); font-size: var(--app-font-size-body-sm); line-height: 1.7; margin-top: 12rpx; white-space: pre-wrap; overflow-wrap: anywhere; }
.group-error { display: block; color: var(--app-color-danger); font-size: var(--app-font-size-body-sm); line-height: 1.7; margin: 20rpx 0; overflow-wrap: anywhere; }
.group-action {
  display: flex; min-height: var(--app-touch-target); padding: 8rpx 12rpx;
  align-items: center; justify-content: center; color: var(--app-color-primary-strong);
  font-size: var(--app-font-size-body-sm); text-align: center;
}
button.group-action { margin: 4rpx 0; background: transparent; border-radius: var(--app-radius-sm); }
button.group-action::after { border: none; }
button.group-action[disabled] { opacity: .45; }
.history-actions, .round-actions { display: flex; flex-wrap: wrap; justify-content: center; gap: 12rpx; }
.history-actions { margin: 8rpx 0 18rpx; }
.history-pill { margin: 0; padding: 8rpx 24rpx; min-height: 0; line-height: 1.4; border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08)); border-radius: var(--app-radius-pill, 999rpx); background-color: var(--app-color-surface-soft, rgba(255, 255, 255, 0.78)); }
.history-pill::after { border: 0; }
.history-pill[disabled] { opacity: .55; }
.history-pill-text { color: var(--app-color-text-secondary, #64716b); font-size: var(--app-font-size-caption, 22rpx); font-weight: 560; }
.is-immersive .history-pill { background-color: rgba(19, 31, 27, 0.72); border-color: rgba(255, 255, 255, 0.16); }
.is-immersive .history-pill-text { color: #d9e4df; }
.round-actions { justify-content: flex-start; padding: 0 32rpx 16rpx 116rpx; }
.round-actions.is-historical { padding-bottom: 10rpx; }
.round-notice { display: block; margin: 12rpx 28rpx; padding: 18rpx 24rpx; border-radius: 18rpx; background: var(--app-color-surface); font-size: 24rpx; line-height: 1.6; }
.observe-round-divider {
  display: flex; align-items: center; justify-content: center; gap: 18rpx;
  margin: 22rpx 48rpx 14rpx;
}
.observe-divider-line {
  flex: 1; max-width: 140rpx; height: 1px;
  background-color: transparent;
}
.observe-divider-line.is-left {
  background: linear-gradient(90deg, transparent, var(--app-color-border-strong, rgba(38, 51, 46, 0.16)));
}
.observe-divider-line.is-right {
  background: linear-gradient(270deg, transparent, var(--app-color-border-strong, rgba(38, 51, 46, 0.16)));
}
.observe-divider-label {
  flex-shrink: 0;
  font-family: var(--app-font-narration, var(--app-font-serif));
  font-size: 22rpx; font-weight: 500; letter-spacing: 0.08em;
  color: var(--app-color-text-muted, #7c8983);
  opacity: 0.88;
}
.is-immersive .observe-divider-line.is-left {
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.28));
}
.is-immersive .observe-divider-line.is-right {
  background: linear-gradient(270deg, transparent, rgba(255, 255, 255, 0.28));
}
.is-immersive .observe-divider-label {
  color: rgba(235, 243, 239, 0.86);
  text-shadow: 0 1px 6px rgba(0, 0, 0, 0.65);
}
.round-candidate-switcher {
  display: flex; flex-direction: column; gap: 14rpx;
  margin: 10rpx 32rpx 14rpx; padding: 18rpx 22rpx;
  border-radius: 20rpx; background: var(--app-color-surface-soft, rgba(255, 255, 255, 0.82));
  border: 1px dashed var(--app-color-border-strong, rgba(38, 51, 46, 0.16));
}
.switcher-caption { font-size: 23rpx; line-height: 1.5; color: var(--app-color-text-secondary, #64716b); }
.switcher-pills { display: flex; flex-wrap: wrap; gap: 12rpx; }
.switcher-pill {
  display: inline-flex; align-items: center; min-height: 56rpx; padding: 0 22rpx;
  border-radius: var(--app-radius-pill, 999rpx);
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  transition: background-color 0.18s ease, border-color 0.18s ease, transform 0.15s ease;
}
.switcher-pill:active { transform: scale(0.96); }
.switcher-pill.is-active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  border-color: var(--app-color-primary, #70ae9b);
}
.switcher-pill-text { font-size: 22rpx; font-weight: 560; color: var(--app-color-text-secondary, #64716b); }
.switcher-pill.is-active .switcher-pill-text { color: var(--app-color-primary-strong, #4f8e7c); font-weight: 650; }
.is-immersive .round-actions, .is-immersive .round-notice {
  --app-color-surface: rgba(20,34,28,.92); --app-color-border: rgba(255,255,255,.18);
  --app-color-border-strong: rgba(255,255,255,.35); --app-color-text-secondary: #e0eae4;
  --app-color-primary-strong: #d2eddf; --app-color-danger: #ffb5ad;
}
.is-immersive .round-candidate-switcher {
  background-color: rgba(20, 34, 28, 0.86); border-color: rgba(255, 255, 255, 0.22);
}
.is-immersive .switcher-caption { color: #d9e4df; }
.is-immersive .switcher-pill {
  background-color: rgba(255, 255, 255, 0.08); border-color: rgba(255, 255, 255, 0.2);
}
.is-immersive .switcher-pill.is-active {
  background-color: rgba(157, 207, 179, 0.24); border-color: rgba(210, 237, 223, 0.55);
}
.is-immersive .switcher-pill-text { color: #e0eae4; }
.is-immersive .switcher-pill.is-active .switcher-pill-text { color: #ffffff; }
</style>
