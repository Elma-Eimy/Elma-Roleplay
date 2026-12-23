<template>
  <ChatDrawer
    :is-open="isOpen"
    :session-id="group.session_id"
    :background-mode="backgroundMode"
    :profile="drawerProfile"
    :hide-delete="hideDelete"
    memory-entry-label="成员记忆"
    memory-entry-hint="查看群内与继承记忆"
    @close="emit('close')"
    @update:background-mode="emit('update:background-mode', $event)"
    @delete-session="emit('delete-session')"
    @open-prompt-preview="emit('open-prompt-preview', member.persona_id)"
    @open-memory-view="emit('open-memory-view', member.persona_id)"
  >
    <template #top>
      <view class="panel-section">
        <view class="section-head-row">
          <text class="section-title">群聊成员（{{ activeMembers.length }}/5）</text>
          <view
            v-if="activeMembers.length < 5"
            class="drawer-mini-pill"
            :class="{ 'is-disabled': controlsLocked }"
            role="button"
            @tap="!controlsLocked && emit('open-invite-member')"
          >
            <text class="drawer-mini-pill-text">＋ 邀请成员</text>
          </view>
        </view>
        <view class="member-chips">
          <view
            v-for="item in activeMembers"
            :key="item.persona_id"
            class="member-chip"
            :class="{ 'is-active': member.persona_id === item.persona_id, 'is-muted': !!item.is_muted }"
            role="button"
            @tap="emit('select-member', item.persona_id)"
          >
            <AvatarImage class="member-chip-avatar" :src="getAvatarUrl(item.character.avatar_path || '', 'sm')" />
            <text class="member-chip-name">{{ item.character.name }}</text>
            <text v-if="item.is_muted" class="member-mute-badge">暂离</text>
          </view>
        </view>
        <view v-if="archivedMembers.length" class="archived-members-block">
          <text class="drawer-meta-copy">已退场成员（{{ archivedMembers.length }}）</text>
          <view class="member-chips">
            <view
              v-for="item in archivedMembers"
              :key="`archived-${item.persona_id}`"
              class="member-chip is-archived"
              :class="{ 'is-active': member.persona_id === item.persona_id }"
              role="button"
              @tap="emit('select-member', item.persona_id)"
            >
              <AvatarImage class="member-chip-avatar" :src="getAvatarUrl(item.character.avatar_path || '', 'sm')" />
              <text class="member-chip-name">{{ item.character.name }}</text>
              <text class="member-mute-badge">已退场</text>
            </view>
          </view>
        </view>
        <view class="member-control-bar">
          <template v-if="!member.left_at">
            <view
              class="drawer-mini-pill"
              :class="{ 'is-active': !!member.is_muted, 'is-disabled': controlsLocked }"
              role="button"
              @tap="!controlsLocked && emit('toggle-member-mute', member.persona_id, !member.is_muted)"
            >
              <text class="drawer-mini-pill-text">{{ member.is_muted ? '恢复发言' : '设为暂离' }}</text>
            </view>
            <view
              class="drawer-mini-pill is-danger"
              :class="{ 'is-disabled': controlsLocked || activeMembers.length <= 2 }"
              role="button"
              @tap="!controlsLocked && activeMembers.length > 2 && emit('leave-member', member.persona_id)"
            >
              <text class="drawer-mini-pill-text">请离群聊</text>
            </view>
          </template>
          <template v-else>
            <view
              class="drawer-mini-pill is-primary"
              :class="{ 'is-disabled': controlsLocked || activeMembers.length >= 5 }"
              role="button"
              @tap="!controlsLocked && activeMembers.length < 5 && emit('restore-member', member.persona_id)"
            >
              <text class="drawer-mini-pill-text">重新归队</text>
            </view>
          </template>
        </view>
        <text class="member-picker-hint">
          {{
            member.left_at
              ? '该成员已退场，历史发言与记忆已保留（仅只读），可随时恢复归队。'
              : activeMembers.length <= 2
                ? '暂离的成员本轮不会发言，随时可恢复；群聊至少保留 2 名在场成员。'
                : '切换成员查看状态与记忆；暂离成员本轮不会发言，请离后仍保留历史记录。'
          }}
        </text>
        <text v-if="promptError" class="drawer-inline-error">{{ promptError }}</text>
      </view>
    </template>

    <template #quick-secondary>
      <view
        class="drawer-quick-card"
        :class="{ 'is-disabled': loadingAdoptedState || operationBusy }"
        role="button"
        :aria-disabled="loadingAdoptedState || operationBusy"
        tabindex="0"
        @tap="!(loadingAdoptedState || operationBusy) && emit('refresh-state')"
        @keydown.enter.prevent="!(loadingAdoptedState || operationBusy) && emit('refresh-state')"
        @keydown.space.prevent="!(loadingAdoptedState || operationBusy) && emit('refresh-state')"
      >
        <view class="drawer-quick-icon-wrap">
          <image class="drawer-quick-icon" src="/static/icons/drawer_sync.svg" mode="aspectFit" />
        </view>
        <text class="drawer-quick-title">刷新状态</text>
        <text class="drawer-quick-hint">{{ loadingAdoptedState ? '正在同步…' : '同步本轮采用状态' }}</text>
      </view>
    </template>

    <template #role-state>
      <view class="panel-section">
        <text v-if="loadingAdoptedState" class="drawer-inline-hint">正在同步成员状态…</text>
        <text v-if="adoptedStateError" class="drawer-inline-error">{{ adoptedStateError }}</text>
        <RoleStatePanel
          v-if="hasAdoptedStateView"
          :session-id="null"
          :readonly-state="memberState.role_state"
          :editable="canEditState"
          :state-key="`${group.session_id}:${member.persona_id}:${adoptedCandidateId ?? 'base'}:${isOpen ? 'open' : 'closed'}`"
          :save-handler="saveMemberState ? (patch) => saveMemberState!(member.persona_id, patch) : undefined"
          :processing="operationBusy"
        />
        <text v-else class="drawer-inline-hint">
          {{ operationBusy ? '正在生成，完成后同步当前状态。' : '状态尚未同步，请刷新后查看。' }}
        </text>
      </view>
    </template>

    <template #portraits>
      <view class="panel-section">
        <GroupPortraitPicker
          :member="member"
          :portrait-data="portraitData"
          :portrait-options="portraitOptions"
          :loading-portraits="loadingPortraits"
          :portrait-writing="portraitWriting"
          :portrait-error="portraitError"
          :can-choose-portrait="canChoosePortrait && !member.left_at"
          :disabled="operationBusy || !!member.left_at"
          @choose="(personaId, portraitId) => emit('choose-portrait', personaId, portraitId)"
          @load-options="(personaId, append) => emit('load-portrait-options', personaId, append)"
          @refresh="emit('refresh-portraits')"
        />
      </view>
    </template>

    <template #after-cognition>
      <view v-if="memberState.insights?.length" class="panel-section">
        <text class="section-title">认识与关系</text>
        <view v-for="(insight, index) in memberState.insights" :key="index" class="insight-item">
          <text class="insight-text">{{ insight.content }}</text>
        </view>
      </view>
    </template>

    <template #story-extra>
      <view class="panel-section">
        <view class="section-head-row">
          <text class="section-title">共同设定</text>
          <view
            v-if="!editingSetting && saveSharedSetting"
            class="drawer-mini-pill"
            :class="{ 'is-disabled': controlsLocked || sharedSettingSaving }"
            role="button"
            @tap="!(controlsLocked || sharedSettingSaving) && startEditSetting()"
          >
            <text class="drawer-mini-pill-text">编辑设定</text>
          </view>
        </view>
        <template v-if="editingSetting">
          <textarea
            v-model="settingDraft"
            class="drawer-setting-textarea"
            :maxlength="20000"
            :disabled="sharedSettingSaving"
            placeholder="描述群聊共同身处的场景、约定或当前剧情备忘（留空则清除）"
            aria-label="编辑共同设定"
          />
          <view class="drawer-setting-footer">
            <text class="drawer-meta-copy">{{ settingDraft.length }}/20000</text>
            <view class="drawer-setting-actions">
              <view
                class="drawer-mini-pill"
                :class="{ 'is-disabled': sharedSettingSaving }"
                role="button"
                @tap="!sharedSettingSaving && cancelEditSetting()"
              >
                <text class="drawer-mini-pill-text">取消</text>
              </view>
              <view
                class="drawer-mini-pill is-primary"
                :class="{ 'is-disabled': sharedSettingSaving }"
                role="button"
                @tap="!sharedSettingSaving && submitSharedSetting()"
              >
                <text class="drawer-mini-pill-text">{{ sharedSettingSaving ? '保存中…' : '保存设定' }}</text>
              </view>
            </view>
          </view>
        </template>
        <text v-else class="drawer-body-copy">{{ group.shared_setting || '未填写共同设定。' }}</text>
        <text class="drawer-meta-copy">你的名字：{{ group.user_nickname }}</text>
      </view>

      <view class="panel-section">
        <text class="section-title">成员起点</text>
        <text class="drawer-body-copy">
          {{ member.origin.mode === 'card' ? '从原卡开始' : `导入单聊快照 · ${member.origin.inherited_memory_count} 张记忆卡` }}
        </text>
        <text class="drawer-meta-copy">
          起点好感：{{ member.state.affection_score ?? '未记录' }} · 起点心情：{{ member.state.current_mood || '未记录' }}
        </text>
      </view>
    </template>

    <template #settings-extra>

      <view class="panel-section">
        <text class="section-title">聊天节奏</text>
        <view class="member-chips">
          <view
            v-for="option in GROUP_PACING_OPTIONS"
            :key="option.value"
            class="member-chip pacing-chip"
            :class="{ 'is-active': activePacing === option.value, 'is-disabled': operationBusy || deleting || pacingSaving }"
            role="button"
            @tap="!(operationBusy || deleting || pacingSaving) && emit('update:pacing', option.value)"
          >
            <text class="member-chip-name">{{ option.label }}</text>
          </view>
        </view>
        <text class="member-picker-hint">{{ activePacingDescription }}</text>
      </view>

      <view class="panel-section">
        <text class="section-title">背景人物</text>
        <view class="member-chips">
          <view
            class="member-chip"
            :class="{ 'is-active': !focusedPersonaId }"
            role="button"
            @tap="emit('update:focused-persona-id', null)"
          >
            <text class="member-chip-name">跟随发言</text>
          </view>
          <view
            v-for="item in activeMembers"
            :key="`bg-${item.persona_id}`"
            class="member-chip"
            :class="{ 'is-active': focusedPersonaId === item.persona_id }"
            role="button"
            @tap="emit('update:focused-persona-id', item.persona_id)"
          >
            <text class="member-chip-name">{{ item.character.name }}</text>
          </view>
        </view>
        <text class="member-picker-hint">选择“跟随发言”或固定展示某位成员的立绘背景。</text>
      </view>

      <view class="panel-section">
        <text class="section-title">群聊管理</text>
        <view
          class="action-btn outline"
          :class="{ 'is-disabled': operationBusy || deleting || renaming }"
          role="button"
          @tap="!(operationBusy || deleting || renaming) && emit('rename-group')"
        >
          <image class="btn-icon" src="/static/icons/char_pencil.svg" mode="aspectFit" />
          <text class="btn-text">重命名群聊</text>
        </view>
        <view
          class="action-btn outline"
          :class="{ 'is-disabled': loadingGroup || deleting }"
          role="button"
          @tap="!(loadingGroup || deleting) && emit('refresh-group')"
        >
          <image class="btn-icon" src="/static/icons/drawer_sync.svg" mode="aspectFit" />
          <text class="btn-text">刷新群聊资料</text>
        </view>
        <text v-if="groupError" class="drawer-inline-error">{{ groupError }}</text>
      </view>
    </template>
  </ChatDrawer>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import AvatarImage from "@/components/common/AvatarImage.vue";
import { getAvatarUrl } from "@/api/characters";
import type { GroupPacing, GroupPortraitsResponse, GroupSessionDetail, GroupSessionMember } from "@/types/groupSessions";
import {
  GROUP_PACING_OPTIONS,
  getActiveGroupMembers,
  getArchivedGroupMembers,
  resolveGroupPacing,
} from "@/utils/groupDetailView";
import type { RoleState, RoleStatePatch } from "@/types/roleState";
import ChatDrawer, { type ChatDrawerProfile } from "./ChatDrawer.vue";
import RoleStatePanel from "./RoleStatePanel.vue";
import GroupPortraitPicker, { type GroupPortraitOptionBucket } from "./GroupPortraitPicker.vue";

export interface GroupDrawerMemberState {
  affection_score?: number | null;
  current_mood?: string | null;
  cognition_state?: string | null;
  role_state: RoleState;
  insights?: { content: string }[];
}

const props = defineProps<{
  isOpen: boolean;
  group: GroupSessionDetail;
  member: GroupSessionMember;
  memberState: GroupDrawerMemberState;
  hasAdoptedStateView: boolean;
  backgroundMode: "clean" | "character";
  hideDelete?: boolean;
  operationBusy: boolean;
  loadingAdoptedState: boolean;
  adoptedStateError: string;
  portraitData: GroupPortraitsResponse | null;
  portraitOptions: Record<number, GroupPortraitOptionBucket>;
  loadingPortraits: boolean;
  portraitWriting: boolean;
  portraitError: string;
  canChoosePortrait: boolean;
  loadingGroup: boolean;
  deleting: boolean;
  groupError: string;
  focusedPersonaId?: number | null;
  pacing?: GroupPacing;
  pacingSaving?: boolean;
  canEditState?: boolean;
  adoptedCandidateId?: number | null;
  saveMemberState?: (personaId: number, patch: RoleStatePatch) => Promise<RoleState | null>;
  saveSharedSetting?: (next: string | null) => Promise<boolean>;
  sharedSettingSaving?: boolean;
  memberMutating?: boolean;
  promptError?: string;
  renaming?: boolean;
}>();

const emit = defineEmits<{
  (e: "close"): void;
  (e: "update:background-mode", mode: "clean" | "character"): void;
  (e: "update:focused-persona-id", personaId: number | null): void;
  (e: "update:pacing", pacing: GroupPacing): void;
  (e: "rename-group"): void;
  (e: "delete-session"): void;
  (e: "select-member", personaId: number): void;
  (e: "toggle-member-mute", personaId: number, isMuted: boolean): void;
  (e: "open-invite-member"): void;
  (e: "leave-member", personaId: number): void;
  (e: "restore-member", personaId: number): void;
  (e: "open-prompt-preview", personaId: number): void;
  (e: "open-memory-view", personaId: number): void;
  (e: "refresh-state"): void;
  (e: "refresh-group"): void;
  (e: "choose-portrait", personaId: number, portraitId: number | null): void;
  (e: "load-portrait-options", personaId: number, append: boolean): void;
  (e: "refresh-portraits"): void;
}>();

const activeMembers = computed(() => getActiveGroupMembers(props.group.members));
const archivedMembers = computed(() => getArchivedGroupMembers(props.group.members));
const controlsLocked = computed(() => !!(props.operationBusy || props.deleting || props.memberMutating || props.loadingGroup));

const editingSetting = ref(false);
const settingDraft = ref("");
watch([() => props.isOpen, () => props.group.session_id], ([open, nextId], [, prevId]) => {
  if (!open || nextId !== prevId) editingSetting.value = false;
});
const startEditSetting = () => {
  settingDraft.value = props.group.shared_setting || "";
  editingSetting.value = true;
};
const cancelEditSetting = () => {
  editingSetting.value = false;
  settingDraft.value = "";
};
const submitSharedSetting = async () => {
  if (!props.saveSharedSetting || props.sharedSettingSaving) return;
  const ok = await props.saveSharedSetting(settingDraft.value);
  if (ok) editingSetting.value = false;
};

const activePacing = computed(() => resolveGroupPacing(props.pacing ?? props.group.pacing));
const activePacingDescription = computed(() =>
  (GROUP_PACING_OPTIONS.find(option => option.value === activePacing.value) || GROUP_PACING_OPTIONS[1]).description
);

const drawerProfile = computed<ChatDrawerProfile>(() => ({
  name: props.member.character.name,
  character: props.member.character,
  affection: props.hasAdoptedStateView ? props.memberState.affection_score ?? 0 : null,
  mood: props.memberState.current_mood ?? null,
  cognition: props.memberState.cognition_state ?? null,
}));
</script>

<style scoped>
@import "./chatDrawer.css";

.member-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 12rpx;
}

.member-chip {
  display: inline-flex;
  align-items: center;
  gap: 10rpx;
  padding: 8rpx 18rpx 8rpx 10rpx;
  border-radius: 999rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background: var(--app-color-surface-muted, rgba(0, 0, 0, 0.025));
  color: var(--app-color-text-secondary, #46544e);
  transition: background-color 0.16s ease, border-color 0.16s ease;
}

.member-chip.is-active {
  background: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  border-color: var(--app-color-primary, rgba(79, 142, 124, 0.45));
  color: var(--app-color-primary-strong, #2f6355);
}

.member-chip-avatar {
  width: 40rpx;
  height: 40rpx;
  border-radius: 50%;
  flex-shrink: 0;
}

.member-chip-name {
  font-size: 23rpx;
  font-weight: 600;
}

.member-picker-hint,
.drawer-meta-copy,
.drawer-inline-hint {
  font-size: 22rpx;
  line-height: 1.5;
  color: var(--app-color-text-muted, #7c8983);
}

.drawer-body-copy {
  font-size: 24rpx;
  line-height: 1.65;
  color: var(--app-color-text-primary, #3a3a3c);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.drawer-inline-error {
  font-size: 23rpx;
  line-height: 1.5;
  color: var(--app-color-danger, #d9655d);
  overflow-wrap: anywhere;
}

.insight-item {
  padding: 12rpx 16rpx;
  border-left: 4rpx solid var(--app-color-primary, rgba(112, 174, 155, 0.45));
  background: var(--app-color-surface-muted, rgba(0, 0, 0, 0.02));
  border-radius: 0 12rpx 12rpx 0;
}

.insight-text {
  font-size: 24rpx;
  line-height: 1.6;
  color: var(--app-color-text-primary, #3a3a3c);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.member-chip.is-disabled {
  opacity: 0.45;
  pointer-events: none;
}

.pacing-chip {
  padding: 8rpx 20rpx;
}

.action-btn.is-disabled {
  opacity: 0.45;
  pointer-events: none;
}

.section-head-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.drawer-mini-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 6rpx 16rpx;
  border-radius: 999rpx;
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  background: var(--app-color-surface-muted, rgba(0, 0, 0, 0.03));
  color: var(--app-color-text-secondary, #46544e);
}

.drawer-mini-pill.is-active,
.drawer-mini-pill.is-primary {
  background: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  border-color: var(--app-color-primary, rgba(79, 142, 124, 0.45));
  color: var(--app-color-primary-strong, #2f6355);
}

.drawer-mini-pill.is-danger {
  border-color: rgba(217, 101, 93, 0.35);
  color: var(--app-color-danger, #d9655d);
}

.drawer-mini-pill.is-disabled {
  opacity: 0.45;
  pointer-events: none;
}

.drawer-mini-pill-text {
  font-size: 21rpx;
  font-weight: 600;
}

.member-chip.is-muted,
.member-chip.is-archived {
  opacity: 0.78;
}

.member-mute-badge {
  font-size: 19rpx;
  padding: 2rpx 8rpx;
  border-radius: 999rpx;
  background: rgba(124, 137, 131, 0.14);
  color: var(--app-color-text-muted, #6f7c76);
}

.archived-members-block {
  display: flex;
  flex-direction: column;
  gap: 10rpx;
  margin-top: 6rpx;
}

.member-control-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
  margin-top: 4rpx;
}

.drawer-setting-textarea {
  width: 100%;
  min-height: 160rpx;
  padding: 14rpx 16rpx;
  border-radius: var(--app-radius-sm, 14rpx);
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.16));
  background: var(--app-color-background, #f7f9f8);
  color: var(--app-color-text-primary, #24312b);
  font-size: 24rpx;
  line-height: 1.55;
  box-sizing: border-box;
}

.drawer-setting-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.drawer-setting-actions {
  display: flex;
  align-items: center;
  gap: 10rpx;
}
</style>
