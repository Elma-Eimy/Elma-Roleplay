<template>
  <view class="role-state-panel">
    <view class="state-heading">
      <view
        class="state-heading-left"
        role="button"
        :aria-expanded="!collapsed"
        @tap="collapsed = editing ? false : !collapsed"
      >
        <text class="state-title">当前状态</text>
        <text v-if="busy" class="state-sync-pill">同步中…</text>
        <image
          v-if="!editing"
          class="state-chevron"
          :class="{ 'is-active': !collapsed }"
          src="/static/icons/settings_chevron.svg"
          mode="aspectFit"
        />
      </view>
      <button
        v-if="!editing && (!readonlyState || (editable && saveHandler))"
        class="state-btn state-btn-soft"
        :disabled="busy || generating || !snapshot"
        @tap.stop="beginEdit()"
      >
        编辑
      </button>
    </view>
    <text v-if="collapsed && !editing && snapshot" class="state-collapsed-summary">
      {{ collapsedSummary }}
    </text>
    <text v-else-if="editing || generating || (readonlyState && !editable)" class="state-hint">
      {{ generating ? '回复生成中，完成后更新状态。' : readonlyState && !editable ? '当前采用剧情中的角色状态。' : '未变化的状态会沿用；你可以手动校正。' }}
    </text>
    <view v-if="error" class="state-error">
      <text class="state-error-text">{{ error }}</text>
      <button v-if="!editing && !readonlyState" class="state-btn state-btn-retry" @tap="load">重试</button>
    </view>
    <template v-if="editing">
      <text class="state-label">场景</text>
      <textarea v-model="scene" :maxlength="300" auto-height placeholder="未描述，留空可清除" :disabled="busy" />
      <text class="state-label">剧情时间</text>
      <input v-model="storyTime" :maxlength="50" placeholder="如次日傍晚，可留空" :disabled="busy" />
      <view v-for="(actor, index) in actors" :key="actor.name" class="actor-state">
        <view class="state-heading">
          <text class="actor-name">{{ actor.name }}</text>
          <button class="state-btn state-btn-danger" :disabled="busy" @tap="actors.splice(index, 1)">清除</button>
        </view>
        <text class="state-label">姿势</text><textarea v-model="actor.posture" :maxlength="200" auto-height placeholder="未描述" :disabled="busy" />
        <text class="state-label">衣着</text><textarea v-model="actor.clothing" :maxlength="200" auto-height placeholder="未描述" :disabled="busy" />
        <text class="state-label">位置</text><textarea v-model="actor.location" :maxlength="200" auto-height placeholder="未描述" :disabled="busy" />
        <template v-for="field in extraFields" :key="field.key">
          <text class="state-label">{{ field.label }}</text>
          <textarea v-model="actor[field.key]" :maxlength="200" auto-height placeholder="未描述" :disabled="busy" />
        </template>
        <text class="state-label">短期意图（仅在编辑或主动查看时显示）</text>
        <textarea v-model="actor.intent" :maxlength="200" auto-height placeholder="尚未确定" :disabled="busy" />
        <text class="state-label">后续计划与约定</text>
        <textarea v-model="actor.plans" :maxlength="200" auto-height placeholder="多项用分号分隔，留空可清除" :disabled="busy" />
      </view>
      <view class="add-actor">
        <input v-model="newName" :maxlength="50" placeholder="角色名称" :disabled="busy" />
        <button class="state-btn state-btn-soft" :disabled="busy || actors.length >= 8" @tap="addActor">添加人物</button>
      </view>
      <text class="state-hint">清除表示恢复为未知；模型之后仍可根据新剧情更新。</text>
      <view class="state-actions">
        <button class="state-btn state-btn-ghost" :disabled="busy" @tap="cancel">取消</button>
        <button class="state-btn state-btn-primary" :disabled="busy || generating" @tap="save">保存状态</button>
      </view>
    </template>
    <template v-else-if="snapshot && !collapsed">
      <view class="state-scene-card">
        <view class="state-scene-head">
          <text class="state-scene-kicker">当前场景</text>
          <text v-if="snapshot.state.time" class="state-time-pill">{{ snapshot.state.time }}</text>
        </view>
        <text class="state-scene-copy">{{ snapshot.state.scene || '场景暂未描述' }}</text>
      </view>
      <view v-for="(actor, name) in snapshot.state.characters || {}" :key="name" class="actor-state">
        <view class="actor-head">
          <text class="actor-name">{{ name }}</text>
          <text v-if="actor.relationship" class="actor-rel-pill">{{ actor.relationship }}</text>
        </view>
        <view v-if="actor.feelings || actor.attitude" class="actor-emotion-note">
          <text v-if="actor.feelings" class="actor-feelings">{{ actor.feelings }}</text>
          <text v-if="actor.attitude" class="actor-attitude">{{ actor.attitude }}</text>
        </view>
        <view v-if="actorDetailItems(actor).length" class="actor-detail-list">
          <view v-for="item in actorDetailItems(actor)" :key="item.label" class="actor-field-row">
            <text class="actor-field-key">{{ item.label }}</text>
            <text class="actor-field-val">{{ item.value }}</text>
          </view>
        </view>
        <text v-else class="actor-empty-detail">外貌与姿态细节待剧情补充</text>
        <button
          v-if="actor.intent || actor.plans"
          class="actor-intent-toggle"
          :aria-expanded="shownIntent === name"
          @tap="shownIntent = shownIntent === name ? null : name"
        >
          {{ shownIntent === name ? '收起意图与计划 ▴' : '查看意图与计划 ▾' }}
        </button>
        <view v-if="shownIntent === name" class="actor-intent-card">
          <view v-if="actor.intent" class="actor-field-row">
            <text class="actor-intent-key">眼下</text>
            <text class="actor-field-val">{{ actor.intent }}</text>
          </view>
          <view v-if="actor.plans" class="actor-field-row">
            <text class="actor-intent-key">以后</text>
            <text class="actor-field-val">{{ actor.plans }}</text>
          </view>
        </view>
      </view>
      <text v-if="!actorCount" class="state-hint">{{ readonlyState ? '暂无人物状态，将随剧情逐步补充。' : '暂无人物状态。可手动填写，或由后续剧情逐步补充。' }}</text>
    </template>
  </view>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRoleState } from "@/composables/useRoleState";
import type { ActorState, RoleState, RoleStatePatch } from "@/types/roleState";
const props = defineProps<{
  sessionId: number | null;
  readonlyState?: RoleState;
  editable?: boolean;
  stateKey?: string | number;
  saveHandler?: (patch: RoleStatePatch) => Promise<RoleState | null>;
  processing?: boolean;
  timeline?: string;
}>();
const extraFields = [
  { key: "activity", label: "当前活动" }, { key: "holding", label: "手持物品" },
  { key: "relationship", label: "与用户的关系" }, { key: "feelings", label: "持续情感（用顿号分隔）" },
  { key: "attitude", label: "关系现状" },
] as const;
const shownIntent = ref<string | null>(null);
const collapsed = ref(false);
const generating = computed(() => !!props.processing);
const { snapshot: editableSnapshot, busy, error, editing, scene, storyTime, actors, newName, load, beginEdit, addActor, cancel, save } = useRoleState(
  () => (props.readonlyState ? null : props.sessionId),
  () => generating.value,
  {
    externalState: () => props.readonlyState,
    stateKey: () => props.stateKey,
    onSave: patch => (props.saveHandler ? props.saveHandler(patch) : Promise.resolve(null)),
  }
);
const snapshot = computed(() => props.readonlyState ? { state: props.readonlyState } : editableSnapshot.value);
const actorCount = computed(() => Object.keys(snapshot.value?.state.characters || {}).length);
const collapsedSummary = computed(() => {
  const state = snapshot.value?.state;
  if (!state) return "";
  const timePart = state.time ? `${state.time} · ` : "";
  const scenePart = state.scene || "场景未描述";
  return `${timePart}${scenePart} · ${actorCount.value} 人`;
});
const actorDetailItems = (actor: ActorState) => {
  const rows: Array<{ label: string; value: string }> = [
    { label: "位置", value: actor.location?.trim() || "" },
    { label: "姿势", value: actor.posture?.trim() || "" },
    { label: "衣着", value: actor.clothing?.trim() || "" },
    { label: "活动", value: actor.activity?.trim() || "" },
    { label: "手持", value: actor.holding?.trim() || "" },
  ];
  return rows.filter(row => !!row.value);
};
watch([snapshot, collapsed, editing], () => { shownIntent.value = null; });
watch(() => [props.processing, props.timeline, props.editable], () => {
  if (props.readonlyState && (!props.editable || generating.value) && editing.value) editing.value = false;
  if (!props.readonlyState && !generating.value && !editing.value) void load();
});
</script>

<style scoped>
.role-state-panel {
  display: flex;
  flex-direction: column;
  gap: 16rpx;
  color: var(--app-color-text-primary, #26332e);
}

.role-state-panel button::after {
  border: 0;
  display: none;
}

.state-heading,
.state-actions,
.add-actor {
  display: flex;
  align-items: center;
  gap: 14rpx;
  justify-content: space-between;
}

.state-heading-left {
  display: flex;
  align-items: center;
  gap: 10rpx;
  min-width: 0;
  cursor: pointer;
}

.state-title {
  font-size: 28rpx;
  font-weight: 700;
}

.state-chevron {
  width: 26rpx;
  height: 26rpx;
  opacity: 0.6;
  filter: var(--app-icon-filter, none);
  transition: transform 0.22s ease;
}

.state-chevron.is-active {
  transform: rotate(180deg);
}

.state-sync-pill {
  padding: 2rpx 12rpx;
  border-radius: 999rpx;
  background: var(--app-color-surface-muted, #f1f5f3);
  color: var(--app-color-text-secondary, #64716b);
  font-size: 20rpx;
  line-height: 1.4;
}

.state-btn {
  margin: 0;
  padding: 0 22rpx;
  height: 52rpx;
  min-width: 0;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  white-space: nowrap;
  font-size: 23rpx;
  font-weight: 600;
  line-height: 1;
  border-radius: 999rpx;
  border: none;
  box-sizing: border-box;
}

.state-btn[disabled] {
  opacity: 0.48;
}

.state-btn-soft {
  background: var(--app-color-primary-soft, rgba(112, 174, 155, 0.15));
  color: var(--app-color-primary-strong, #427a6a);
}

.state-btn-ghost {
  background: var(--app-color-surface-muted, #f1f5f3);
  color: var(--app-color-text-secondary, #64716b);
}

.state-btn-danger {
  height: 46rpx;
  padding: 0 18rpx;
  font-size: 22rpx;
  background: rgba(217, 101, 93, 0.1);
  color: var(--app-color-danger, #d9655d);
}

.state-btn-retry {
  height: 46rpx;
  padding: 0 18rpx;
  font-size: 22rpx;
  background: rgba(217, 101, 93, 0.14);
  color: var(--app-color-danger, #d9655d);
}

.state-btn-primary {
  background: var(--app-color-primary, #70ae9b);
  color: #ffffff;
}

.state-hint {
  display: block;
  font-size: 22rpx;
  line-height: 1.6;
  color: var(--app-color-text-secondary, #64716b);
}

.state-label,
.actor-name {
  display: block;
  font-size: 24rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #26332e);
}

.state-collapsed-summary {
  display: block;
  padding: 10rpx 16rpx;
  border-radius: 12rpx;
  background: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  font-size: 22rpx;
  line-height: 1.5;
  color: var(--app-color-text-secondary, #64716b);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.state-scene-card {
  padding: 18rpx 20rpx;
  background: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  border-radius: 18rpx;
  display: flex;
  flex-direction: column;
  gap: 8rpx;
}

.state-scene-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.state-scene-kicker {
  font-size: 20rpx;
  font-weight: 650;
  letter-spacing: 0.6rpx;
  color: var(--app-color-text-muted, #68766f);
}

.state-time-pill {
  padding: 3rpx 14rpx;
  border-radius: 999rpx;
  background: var(--app-tone-amber-soft, rgba(186, 134, 78, 0.14));
  color: var(--app-tone-amber, #a16f37);
  font-size: 20rpx;
  font-weight: 600;
  line-height: 1.4;
}

.state-scene-copy {
  font-size: 24rpx;
  line-height: 1.65;
  color: var(--app-color-text-primary, #26332e);
  overflow-wrap: anywhere;
}

.actor-state {
  padding: 18rpx 20rpx;
  background: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  border-radius: 18rpx;
  display: flex;
  flex-direction: column;
  gap: 12rpx;
}

.actor-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.actor-rel-pill {
  padding: 3rpx 14rpx;
  border-radius: 999rpx;
  background: var(--app-tone-pine-soft, rgba(112, 174, 155, 0.14));
  color: var(--app-tone-pine, #3f7e6d);
  font-size: 20rpx;
  font-weight: 600;
  line-height: 1.4;
  flex-shrink: 0;
}

.actor-emotion-note {
  padding: 12rpx 16rpx;
  border-radius: 12rpx;
  border-left: 5rpx solid var(--app-tone-plum, #9c5b6d);
  background: var(--app-tone-plum-soft, rgba(156, 91, 109, 0.13));
  display: flex;
  flex-direction: column;
  gap: 4rpx;
}

.actor-feelings {
  font-size: 22rpx;
  font-weight: 650;
  line-height: 1.45;
  color: var(--app-tone-plum, #9c5b6d);
  overflow-wrap: anywhere;
}

.actor-attitude {
  font-size: 23rpx;
  line-height: 1.55;
  color: var(--app-color-text-primary, #26332e);
  overflow-wrap: anywhere;
}

.actor-detail-list {
  display: flex;
  flex-direction: column;
  gap: 8rpx;
}

.actor-empty-detail {
  font-size: 22rpx;
  line-height: 1.5;
  color: var(--app-color-text-muted, #68766f);
}

.actor-field-row {
  display: flex;
  align-items: flex-start;
  gap: 12rpx;
}

.actor-field-key {
  flex-shrink: 0;
  min-width: 68rpx;
  padding: 2rpx 10rpx;
  border-radius: 999rpx;
  background: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  color: var(--app-color-text-secondary, #64716b);
  font-size: 20rpx;
  font-weight: 600;
  line-height: 1.45;
  text-align: center;
}

.actor-field-val {
  flex: 1;
  min-width: 0;
  font-size: 23rpx;
  line-height: 1.55;
  color: var(--app-color-text-primary, #26332e);
  overflow-wrap: anywhere;
}

.actor-intent-toggle {
  align-self: flex-start;
  margin: 0;
  padding: 0 18rpx;
  height: 46rpx;
  line-height: 46rpx;
  border-radius: 999rpx;
  background: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  color: var(--app-color-text-secondary, #64716b);
  font-size: 21rpx;
  font-weight: 600;
}

.actor-intent-card {
  padding: 12rpx 16rpx;
  border-radius: 12rpx;
  background: var(--app-color-surface, #ffffff);
  border: 1px dashed var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  display: flex;
  flex-direction: column;
  gap: 8rpx;
}

.actor-intent-key {
  flex-shrink: 0;
  padding: 2rpx 12rpx;
  border-radius: 999rpx;
  background: var(--app-tone-mist-soft, rgba(104, 148, 200, 0.14));
  color: var(--app-tone-mist, #4a6f9c);
  font-size: 20rpx;
  font-weight: 600;
  line-height: 1.45;
}

textarea,
input {
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
  padding: 14rpx 16rpx;
  border: 2rpx solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  border-radius: 12rpx;
  background: var(--app-color-surface, #fff);
  color: var(--app-color-text-primary, #26332e);
  font-size: 24rpx;
}

.add-actor input {
  flex: 1;
  height: 64rpx;
  padding: 0 16rpx;
}

.state-actions .state-btn {
  flex: 1;
  height: 60rpx;
  border-radius: 14rpx;
  font-size: 24rpx;
}

.state-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
  padding: 12rpx 16rpx;
  border-radius: 12rpx;
  background: rgba(217, 101, 93, 0.08);
  font-size: 22rpx;
  line-height: 1.5;
  color: var(--app-color-error, #a65542);
}

.state-error-text {
  flex: 1;
  min-width: 0;
}
</style>
