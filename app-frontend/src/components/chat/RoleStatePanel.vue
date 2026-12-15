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
    <text class="state-hint">
      <template v-if="collapsed && !editing && snapshot">
        场景：{{ snapshot.state.scene || '未描述' }} · {{ Object.keys(snapshot.state.characters || {}).length }} 人 · 点击展开
      </template>
      <template v-else>
        {{ generating ? '回复生成中，完成后更新状态。' : readonlyState && !editable ? '当前采用剧情中的角色状态。' : '未变化的状态会沿用；你可以手动校正。' }}
      </template>
    </text>
    <view v-if="error" class="state-error">
      <text class="state-error-text">{{ error }}</text>
      <button v-if="!editing && !readonlyState" class="state-btn state-btn-retry" @tap="load">重试</button>
    </view>
    <template v-if="editing">
      <text class="state-label">场景</text>
      <textarea v-model="scene" :maxlength="300" auto-height placeholder="未描述，留空可清除" :disabled="busy" />
      <view v-for="(actor, index) in actors" :key="actor.name" class="actor-state">
        <view class="state-heading">
          <text class="actor-name">{{ actor.name }}</text>
          <button class="state-btn state-btn-danger" :disabled="busy" @tap="actors.splice(index, 1)">清除</button>
        </view>
        <text class="state-label">姿势</text><textarea v-model="actor.posture" :maxlength="200" auto-height placeholder="未描述" :disabled="busy" />
        <text class="state-label">衣着</text><textarea v-model="actor.clothing" :maxlength="200" auto-height placeholder="未描述" :disabled="busy" />
        <text class="state-label">位置</text><textarea v-model="actor.location" :maxlength="200" auto-height placeholder="未描述" :disabled="busy" />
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
        <text class="state-scene-kicker">当前场景</text>
        <text class="state-scene-copy">{{ snapshot.state.scene || '未描述' }}</text>
      </view>
      <view v-for="(actor, name) in snapshot.state.characters || {}" :key="name" class="actor-state">
        <text class="actor-name">{{ name }}</text>
        <view class="actor-field-row">
          <text class="actor-field-key">姿势</text>
          <text class="actor-field-val">{{ actor.posture || '未描述' }}</text>
        </view>
        <view class="actor-field-row">
          <text class="actor-field-key">衣着</text>
          <text class="actor-field-val">{{ actor.clothing || '未描述' }}</text>
        </view>
        <view class="actor-field-row">
          <text class="actor-field-key">位置</text>
          <text class="actor-field-val">{{ actor.location || '未描述' }}</text>
        </view>
      </view>
      <text v-if="!Object.keys(snapshot.state.characters || {}).length" class="state-hint">{{ readonlyState ? '暂无人物状态，将随剧情逐步补充。' : '暂无人物状态。可手动填写，或由后续剧情逐步补充。' }}</text>
    </template>
  </view>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRoleState } from "@/composables/useRoleState";
import type { RoleState, RoleStatePatch } from "@/types/roleState";
const props = defineProps<{
  sessionId: number | null;
  readonlyState?: RoleState;
  editable?: boolean;
  stateKey?: string | number;
  saveHandler?: (patch: RoleStatePatch) => Promise<RoleState | null>;
  processing?: boolean;
  timeline?: string;
}>();
const collapsed = ref(false);
const generating = computed(() => !!props.processing);
const { snapshot: editableSnapshot, busy, error, editing, scene, actors, newName, load, beginEdit, addActor, cancel, save } = useRoleState(
  () => (props.readonlyState ? null : props.sessionId),
  () => generating.value,
  {
    externalState: () => props.readonlyState,
    stateKey: () => props.stateKey,
    onSave: patch => (props.saveHandler ? props.saveHandler(patch) : Promise.resolve(null)),
  }
);
const snapshot = computed(() => props.readonlyState ? { state: props.readonlyState } : editableSnapshot.value);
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

.state-scene-card {
  padding: 14rpx 18rpx;
  background: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  border-left: 5rpx solid var(--app-color-primary, #70ae9b);
  border-radius: 14rpx;
  display: flex;
  flex-direction: column;
  gap: 6rpx;
}

.state-scene-kicker {
  font-size: 19rpx;
  font-weight: 650;
  letter-spacing: 0.8rpx;
  color: var(--app-color-primary-strong, #427a6a);
}

.state-scene-copy {
  font-size: 24rpx;
  line-height: 1.6;
  color: var(--app-color-text-primary, #26332e);
  overflow-wrap: anywhere;
}

.actor-state {
  padding: 16rpx 18rpx;
  background: var(--app-color-surface-muted, #f1f5f3);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  border-radius: 16rpx;
  display: flex;
  flex-direction: column;
  gap: 10rpx;
}

.actor-field-row {
  display: flex;
  align-items: flex-start;
  gap: 12rpx;
}

.actor-field-key {
  flex-shrink: 0;
  padding: 2rpx 12rpx;
  border-radius: 999rpx;
  background: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  color: var(--app-color-text-secondary, #64716b);
  font-size: 20rpx;
  font-weight: 600;
  line-height: 1.5;
}

.actor-field-val {
  flex: 1;
  min-width: 0;
  font-size: 23rpx;
  line-height: 1.55;
  color: var(--app-color-text-primary, #26332e);
  overflow-wrap: anywhere;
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
