<template>
  <view
    v-if="isOpen && group"
    class="modal-backdrop"
    :class="{ 'is-android': isAndroid }"
    @tap="emit('close')"
  >
    <view class="candidate-modal" role="dialog" aria-label="整轮候选" @tap.stop>
      <view class="sheet-grabber-row" aria-hidden="true">
        <view class="sheet-grabber"></view>
      </view>
      <view class="modal-header">
        <view class="header-copy">
          <text class="modal-title">整轮候选</text>
          <text class="modal-subtitle">切换对比整轮回复与角色状态</text>
        </view>
        <view class="header-actions">
          <button
            v-if="candidateRoundId"
            role="button"
            class="candidate-pill-btn"
            :disabled="submitting || loadingCandidates || deleting"
            @tap="emit('refresh', candidateRoundId)"
          >
            <image class="pill-icon" src="/static/icons/drawer_sync.svg" mode="aspectFit" />
            <text>刷新</text>
          </button>
          <view class="close-btn" role="button" aria-label="关闭" @tap="emit('close')">
            <image class="close-icon" src="/static/icons/drawer_close.svg" mode="aspectFit" />
          </view>
        </view>
      </view>

      <!-- 顶部固定横向候选条 -->
      <view v-if="candidateRoundId && (candidates.length || hasMoreCandidates)" class="candidate-strip-wrap">
        <scroll-view scroll-x class="candidate-strip-scroll" :show-scrollbar="false">
          <view class="candidate-strip">
            <view
              v-for="candidate in candidates"
              :key="candidate.candidate_id"
              class="candidate-chip"
              :class="{
                'is-selected': isSelected(candidate.candidate_id),
                'is-previewing': activeCandidateId === candidate.candidate_id,
              }"
              role="tab"
              :aria-selected="activeCandidateId === candidate.candidate_id"
              tabindex="0"
              @tap="!submitting && !deleting && candidateRoundId && emit('view', candidateRoundId, candidate.candidate_id)"
            >
              <text class="chip-title">候选 {{ candidate.version }}</text>
              <text
                v-if="isSelected(candidate.candidate_id)"
                class="chip-badge is-adopted"
              >
                当前
              </text>
              <text
                v-else-if="candidate.status !== 'awaiting_confirmation'"
                class="chip-badge"
                :class="{
                  'is-failed': candidate.status === 'failed' && candidate.error_code !== 'resource_paused',
                  'is-paused': candidate.error_code === 'resource_paused',
                }"
              >
                {{ candidateStatus(candidate.status, candidate.error_code) }}
              </text>
            </view>
            <button
              v-if="hasMoreCandidates"
              role="button"
              class="candidate-chip is-more"
              :disabled="loadingCandidates || submitting || deleting"
              @tap="emit('load-more', candidateRoundId)"
            >
              <text class="chip-title">+ 更早候选</text>
            </button>
          </view>
        </scroll-view>
      </view>

      <scroll-view class="modal-scroll" scroll-y>
        <view class="modal-body">
          <view v-if="candidateRoundId" class="candidate-section">
            <view v-if="loadingCandidates" class="candidate-status-tip">
              <text class="candidate-status-text">正在读取候选…</text>
            </view>

            <text v-if="candidatesError" class="candidate-error-text" role="alert">
              {{ candidatesError }}
            </text>

            <view v-if="loadingPreview" class="candidate-status-tip">
              <text class="candidate-status-text">正在读取候选正文…</text>
            </view>
            <text v-if="previewError" class="candidate-error-text" role="alert">
              {{ previewError }}，可再次点击查看。
            </text>

            <view v-if="preview" class="candidate-preview">
              <view class="preview-header">
                <text class="preview-title">
                  第 {{ preview.round.round_index }} 轮 · 候选 {{ preview.candidate.version }}
                </text>
                <text
                  class="preview-status-pill"
                  :class="{ 'is-adopted': isSelected(preview.candidate.candidate_id) }"
                >
                  {{ isSelected(preview.candidate.candidate_id) ? '当前采用' : '仅预览，未采用' }}
                </text>
              </view>

              <view class="preview-transcript">
                <view
                  v-if="preview.round.user_mode === 'observe' && !preview.round.user_content"
                  class="observe-divider"
                >
                  <view class="observe-line is-left"></view>
                  <text class="observe-text">你在一旁静静听着</text>
                  <view class="observe-line is-right"></view>
                </view>
                <ChatBubble
                  v-else
                  :message="{ id: -preview.round.round_id * 10 - 2, role: 'user', status: 'done', content: preview.round.user_content }"
                  :user-nickname="group.user_nickname"
                  read-only
                />
                <GroupUtterances
                  :utterances="preview.utterances"
                  :members="group.members"
                  :portraits="previewPortraits"
                  :user-nickname="group.user_nickname"
                />
              </view>

              <text v-if="preview.candidate.status === 'failed'" class="candidate-error-text">
                此候选未完成，以上仅为已保存前缀，不会作为完整结果确认。
              </text>
              <text v-else-if="!preview.utterances.length" class="candidate-status-text">
                此候选尚无角色发言。
              </text>

              <text class="preview-section-label">状态变化</text>
              <GroupMemberStates
                :states="preview.state_preview.members"
                :members="group.members"
                :user-nickname="group.user_nickname"
              />
            </view>

            <view v-else-if="!loadingCandidates && !loadingPreview && !candidatesError" class="candidate-empty-hint">
              <text class="candidate-status-text">点击上方候选胶囊查看正文与状态</text>
            </view>
          </view>
        </view>
      </scroll-view>

      <!-- 底部吸底操作栏 -->
      <view v-if="candidateRoundId && activeCandidate" class="sheet-footer">
        <view v-if="isSelected(activeCandidate.candidate_id)" class="footer-adopted-pill">
          <view class="footer-adopted-dot"></view>
          <text class="footer-adopted-text">候选 {{ activeCandidate.version }} 为当前采用</text>
        </view>
        <button
          v-if="activeCandidate.can_resume"
          role="button"
          class="footer-action-btn is-accent"
          :disabled="locked || !canGenerate || loadingCandidates || !!candidatesError"
          @tap="emit('resume', activeCandidate)"
        >
          继续此候选
        </button>
        <button
          v-if="activeCandidate.can_select && !isSelected(activeCandidate.candidate_id)"
          role="button"
          class="footer-action-btn is-primary"
          :disabled="locked || loadingCandidates || !!candidatesError"
          @tap="emit('select', activeCandidate)"
        >
          采用候选 {{ activeCandidate.version }}
        </button>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import ChatBubble from "./ChatBubble.vue";
import GroupUtterances from "./GroupUtterances.vue";
import GroupMemberStates from "./GroupMemberStates.vue";
import type {
  GetGroupCandidateResponse,
  GroupCandidateSummary,
  GroupCurrentState,
  GroupSessionDetail,
} from "@/types/groupSessions";

const props = withDefaults(
  defineProps<{
    isOpen: boolean;
    group: GroupSessionDetail | null;
    current: GroupCurrentState | null;
    candidateRoundId: number | null;
    candidates: GroupCandidateSummary[];
    loadingCandidates: boolean;
    candidatesError: string;
    hasMoreCandidates: boolean;
    preview: GetGroupCandidateResponse | null;
    loadingPreview: boolean;
    previewError: string;
    submitting: boolean;
    deleting: boolean;
    locked: boolean;
    canGenerate: boolean;
    isAndroid?: boolean;
  }>(),
  {
    isAndroid: false,
  }
);

const emit = defineEmits<{
  (e: "close"): void;
  (e: "refresh", roundId: number): void;
  (e: "load-more", roundId: number): void;
  (e: "view", roundId: number, candidateId: number): void;
  (e: "select", candidate: GroupCandidateSummary): void;
  (e: "resume", candidate: GroupCandidateSummary): void;
}>();

const isSelected = (id: number) =>
  props.candidateRoundId === props.current?.latest?.round_id
    ? props.current.latest.candidate_id === id
    : props.preview?.round.selected_candidate_id === id ||
      props.candidates.some((row) => row.candidate_id === id && row.selected);

const candidateStatus = (status: string, code?: string | null) =>
  code === "resource_paused"
    ? "已暂停"
    : status === "failed"
      ? "未完成"
      : status === "generating"
        ? "处理中"
        : "完整结果";

const activeCandidate = computed<GroupCandidateSummary | null>(() => {
  const previewId = props.preview?.candidate.candidate_id;
  if (previewId !== undefined) {
    const matched = props.candidates.find((row) => row.candidate_id === previewId);
    if (matched) return matched;
    if (props.preview?.candidate) return props.preview.candidate;
  }
  return props.candidates[0] ?? null;
});

const activeCandidateId = computed(() => activeCandidate.value?.candidate_id ?? null);

const previewPortraits = computed(
  () => props.preview?.state_preview.members.flatMap((row) => (row.portrait ? [row.portrait] : [])) || []
);
</script>

<style scoped>
.modal-backdrop {
  position: fixed;
  inset: 0;
  width: 100vw;
  height: 100vh;
  background-color: var(--app-color-mask, rgba(15, 23, 20, 0.42));
  backdrop-filter: blur(10px);
  z-index: 120;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  animation: fadeIn 0.2s ease;
}

.modal-backdrop.is-android {
  backdrop-filter: none;
  background-color: rgba(15, 23, 20, 0.56);
}

@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

.candidate-modal {
  width: 100%;
  max-width: 820rpx;
  height: 88vh;
  height: 88dvh;
  background-color: var(--app-color-background, #f7f9f7);
  color: var(--app-color-text-primary, #26332e);
  border-radius: 36rpx 36rpx 0 0;
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  display: flex;
  flex-direction: column;
  box-shadow: var(--app-shadow-raised, 0 -16rpx 56rpx rgba(18, 30, 25, 0.2));
  animation: sheetSlideUp 0.28s cubic-bezier(0.16, 1, 0.3, 1);
  overflow: hidden;
}

@keyframes sheetSlideUp {
  from { transform: translateY(100%); }
  to { transform: translateY(0); }
}

.sheet-grabber-row {
  display: flex;
  justify-content: center;
  padding: 14rpx 0 6rpx;
  background-color: var(--app-color-surface, #ffffff);
  flex-shrink: 0;
}

.sheet-grabber {
  width: 72rpx;
  height: 8rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-border-strong, rgba(38, 51, 46, 0.16));
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 20rpx;
  padding: 14rpx 32rpx 20rpx;
  background-color: var(--app-color-surface, #ffffff);
  border-bottom: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  flex-shrink: 0;
}

.header-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6rpx;
}

.modal-title {
  font-size: 32rpx;
  font-weight: 700;
  color: var(--app-color-text-primary, #26332e);
}

.modal-subtitle {
  font-size: 22rpx;
  line-height: 1.4;
  color: var(--app-color-text-secondary, #64716b);
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 12rpx;
  flex-shrink: 0;
}

.candidate-pill-btn {
  display: inline-flex;
  align-items: center;
  gap: 8rpx;
  min-height: 54rpx;
  margin: 0;
  padding: 0 20rpx;
  border-radius: 999rpx;
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  background-color: var(--app-color-surface-muted, #f1f5f3);
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 23rpx;
  font-weight: 600;
  line-height: 1;
}

.candidate-pill-btn::after,
.candidate-chip::after,
.footer-action-btn::after {
  border: 0;
}

.candidate-pill-btn[disabled] {
  opacity: 0.48;
}

.pill-icon {
  width: 24rpx;
  height: 24rpx;
  filter: var(--app-icon-filter, none);
}

.close-btn {
  width: 56rpx;
  height: 56rpx;
  border-radius: 50%;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  display: flex;
  align-items: center;
  justify-content: center;
}

.close-btn:active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.close-icon {
  width: 24rpx;
  height: 24rpx;
  opacity: 0.72;
  filter: var(--app-icon-filter, none);
}

.candidate-strip-wrap {
  background-color: var(--app-color-surface, #ffffff);
  border-bottom: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  padding: 14rpx 0;
  flex-shrink: 0;
}

.candidate-strip-scroll {
  width: 100%;
  white-space: nowrap;
}

.candidate-strip {
  display: inline-flex;
  align-items: center;
  gap: 12rpx;
  padding: 0 28rpx;
}

.candidate-chip {
  display: inline-flex;
  align-items: center;
  gap: 8rpx;
  margin: 0;
  min-height: 58rpx;
  padding: 0 22rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  color: var(--app-color-text-secondary, #64716b);
  flex-shrink: 0;
  transition: background-color 0.16s ease, border-color 0.16s ease;
}

.candidate-chip.is-previewing {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  border-color: var(--app-color-primary, #70ae9b);
  color: var(--app-color-primary-strong, #427a6a);
}

.candidate-chip.is-more {
  border-style: dashed;
  background-color: transparent;
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 23rpx;
  line-height: 58rpx;
}

.candidate-chip.is-more[disabled] {
  opacity: 0.45;
}

.chip-title {
  font-size: 24rpx;
  font-weight: 600;
  line-height: 1.2;
}

.chip-badge {
  padding: 2rpx 10rpx;
  border-radius: 999rpx;
  font-size: 19rpx;
  font-weight: 600;
  background-color: var(--app-color-surface, #ffffff);
  color: var(--app-color-text-secondary, #64716b);
}

.chip-badge.is-adopted {
  background-color: var(--app-tone-pine-soft, rgba(112, 174, 155, 0.18));
  color: var(--app-tone-pine, #3f7e6d);
}

.chip-badge.is-paused {
  background-color: var(--app-tone-amber-soft, rgba(186, 134, 78, 0.16));
  color: var(--app-tone-amber, #a16f37);
}

.chip-badge.is-failed {
  background-color: rgba(217, 101, 93, 0.14);
  color: var(--app-color-danger, #d9655d);
}

.modal-scroll {
  flex: 1;
  height: 0;
  min-height: 0;
}

.modal-body {
  box-sizing: border-box;
  padding: 24rpx 28rpx 32rpx;
}

.candidate-section {
  display: flex;
  flex-direction: column;
  gap: 18rpx;
}

.candidate-status-tip,
.candidate-empty-hint {
  padding: 28rpx 12rpx;
  text-align: center;
}

.candidate-status-text {
  display: block;
  font-size: 24rpx;
  color: var(--app-color-text-secondary, #64716b);
  line-height: 1.6;
}

.candidate-error-text {
  display: block;
  padding: 16rpx 20rpx;
  border-radius: 16rpx;
  background-color: rgba(217, 101, 93, 0.1);
  border: 1px solid rgba(217, 101, 93, 0.24);
  color: var(--app-color-danger, #d9655d);
  font-size: 24rpx;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.candidate-preview {
  display: flex;
  flex-direction: column;
  gap: 18rpx;
}

.preview-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.preview-title {
  font-size: 26rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #26332e);
}

.preview-status-pill {
  padding: 4rpx 14rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-surface-muted, #f1f5f3);
  color: var(--app-color-text-secondary, #64716b);
  font-size: 20rpx;
  font-weight: 600;
  flex-shrink: 0;
}

.preview-status-pill.is-adopted {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  color: var(--app-color-primary-strong, #427a6a);
}

.preview-transcript {
  padding: 18rpx 10rpx;
  border-radius: 22rpx;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.observe-divider {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16rpx;
  margin: 8rpx 20rpx 18rpx;
}

.observe-line {
  flex: 1;
  height: 1px;
}

.observe-line.is-left {
  background: linear-gradient(90deg, transparent 0%, var(--app-color-border-strong, rgba(38, 51, 46, 0.14)) 100%);
}

.observe-line.is-right {
  background: linear-gradient(90deg, var(--app-color-border-strong, rgba(38, 51, 46, 0.14)) 0%, transparent 100%);
}

.observe-text {
  font-size: 21rpx;
  color: var(--app-color-text-muted, #68766f);
  font-family: var(--app-font-narration, Georgia, serif);
  white-space: nowrap;
}

.preview-section-label {
  display: block;
  margin-top: 6rpx;
  font-size: 25rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #26332e);
}

.sheet-footer {
  display: flex;
  align-items: center;
  gap: 14rpx;
  padding: 16rpx 28rpx calc(18rpx + env(safe-area-inset-bottom, 16rpx));
  background-color: var(--app-color-surface, #ffffff);
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  flex-shrink: 0;
}

.footer-adopted-pill {
  flex: 1;
  height: 76rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.12));
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10rpx;
}

.footer-adopted-dot {
  width: 10rpx;
  height: 10rpx;
  border-radius: 50%;
  background-color: var(--app-color-primary-strong, #427a6a);
}

.footer-adopted-text {
  font-size: 25rpx;
  font-weight: 600;
  color: var(--app-color-primary-strong, #427a6a);
}

.footer-action-btn {
  flex: 1;
  margin: 0;
  height: 76rpx;
  line-height: 76rpx;
  border-radius: 999rpx;
  font-size: 26rpx;
  font-weight: 650;
}

.footer-action-btn[disabled] {
  opacity: 0.48;
}

.footer-action-btn.is-primary {
  background-color: var(--app-color-primary-strong, #427a6a);
  color: #ffffff;
}

.footer-action-btn.is-accent {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  border: 1px solid var(--app-color-primary, #70ae9b);
  color: var(--app-color-primary-strong, #427a6a);
}

@media (prefers-reduced-motion: reduce) {
  .modal-backdrop,
  .candidate-modal {
    animation: none;
  }
}
</style>
