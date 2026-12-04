<template>
  <view class="portrait-stage-pane" :class="{ 'is-multi-stage': isMultiStage }">
    <image class="portrait-stage-wash" :src="stageWashSrc" mode="aspectFill" aria-hidden="true" />
    <template v-if="isMultiStage">
      <view
        class="portrait-cast-stage"
        :class="`cast-count-${Math.min(members?.length || 0, 3)}`"
      >
        <view
          v-for="member in members"
          :key="member.personaId"
          class="portrait-cast-slot"
          :class="{
            'is-active': member.isActive,
            'is-speaking': member.isSpeaking,
            'is-dimmed': !member.isActive,
            'is-pinned': member.isPinned,
          }"
          :style="{
            '--cast-accent': member.accent.dark,
            '--cast-soft': member.accent.soft,
          }"
          role="button"
          :aria-label="`聚焦 ${member.name}`"
          @tap="emit('select-member', member.personaId)"
        >
          <image
            v-if="member.imageUrl"
            class="portrait-cast-image"
            :class="{ 'is-breathing': member.isActive }"
            :src="member.imageUrl"
            mode="aspectFill"
            :data-source="member.imageUrl"
            @error="onMemberError($event, member.imageUrl)"
          />
          <view v-else class="portrait-cast-fallback">
            <text class="portrait-cast-initial">{{ member.name.slice(0, 1) }}</text>
          </view>
          <view class="portrait-cast-vignette"></view>
          <view class="portrait-cast-nameplate">
            <view class="portrait-cast-dot"></view>
            <text class="portrait-cast-name">{{ member.name }}</text>
            <text v-if="member.isPinned" class="portrait-cast-badge">聚焦</text>
            <text v-else-if="member.isSpeaking" class="portrait-cast-badge">发言中</text>
          </view>
        </view>
      </view>
    </template>
    <template v-else>
      <image
        v-if="previousSrc"
        class="portrait-stage-image is-previous"
        :src="previousSrc"
        mode="aspectFill"
        aria-hidden="true"
      />
      <image
        :key="src"
        class="portrait-stage-image"
        :class="{ 'is-entering': !incomingVisible, 'is-breathing': incomingVisible }"
        :src="src"
        mode="aspectFill"
        :data-source="src"
        @load="onIncomingLoad"
        @error="onIncomingError"
      />
    </template>
    <view class="portrait-stage-vignette"></view>

    <view v-if="canExpand || isMultiStage" class="portrait-stage-top" :class="{ 'has-left-pill': isMultiStage }">
      <view
        v-if="isMultiStage && pinnedPersonaId != null"
        class="portrait-focus-pill is-pinned"
        role="button"
        aria-label="取消聚焦并恢复自动跟随"
        @tap="emit('reset-focus')"
      >
        <text class="portrait-focus-text">已聚焦 · 恢复跟随</text>
      </view>
      <view v-else-if="isMultiStage" class="portrait-focus-pill">
        <text class="portrait-focus-text">点立绘切焦点</text>
      </view>
      <view v-if="canExpand" class="portrait-expand-pill" role="button" aria-label="全屏欣赏立绘" @tap="emit('expand')">
        <image class="portrait-expand-icon" src="/static/icons/char_camera.svg" mode="aspectFit" />
        <text class="portrait-expand-text">全屏欣赏</text>
      </view>
    </view>

    <view class="portrait-stage-caption">
      <text class="portrait-stage-title">{{ isMultiStage ? (activeStageMember?.name || title) : title }}</text>
      <view
        v-if="isMultiStage ? (activeStageStatus || subtitle) : (subtitle || typeof affectionScore === 'number')"
        class="portrait-stage-meta"
      >
        <template v-if="isMultiStage">
          <text v-if="activeStageStatus" class="portrait-stage-subtitle">{{ activeStageStatus }}</text>
          <text v-if="activeStageStatus && subtitle" class="portrait-stage-sep">·</text>
          <text v-if="subtitle" class="portrait-stage-affection">{{ subtitle }}</text>
        </template>
        <template v-else>
          <text v-if="subtitle" class="portrait-stage-subtitle">{{ subtitle }}</text>
          <text v-if="subtitle && typeof affectionScore === 'number'" class="portrait-stage-sep">·</text>
          <text v-if="typeof affectionScore === 'number'" class="portrait-stage-affection">好感 {{ affectionScore }}</text>
        </template>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref, watch, onBeforeUnmount } from "vue";
import type { GroupStageMember } from "@/utils/groupDetailView";

const props = defineProps<{
  src: string;
  title: string;
  subtitle?: string;
  affectionScore?: number;
  canExpand?: boolean;
  members?: GroupStageMember[];
  pinnedPersonaId?: number | null;
}>();

const emit = defineEmits<{
  (event: "unavailable", error: Event): void;
  (event: "expand"): void;
  (event: "select-member", personaId: number): void;
  (event: "reset-focus"): void;
}>();

const isMultiStage = computed(() => (props.members?.length ?? 0) >= 2);
const activeStageMember = computed(
  () => props.members?.find((member) => member.isActive) || props.members?.[0] || null
);
const activeStageStatus = computed(() => {
  const member = activeStageMember.value;
  if (!member) return "";
  if (member.isSpeaking) return "正在接话…";
  return member.mood;
});

const previousSrc = ref("");
const incomingVisible = ref(true);
let revealTimer: ReturnType<typeof setTimeout> | null = null;
let settleTimer: ReturnType<typeof setTimeout> | null = null;

const stageWashSrc = computed(() =>
  isMultiStage.value
    ? (activeStageMember.value?.imageUrl || props.src)
    : (previousSrc.value || props.src)
);

const clearTimers = () => {
  if (revealTimer) { clearTimeout(revealTimer); revealTimer = null; }
  if (settleTimer) { clearTimeout(settleTimer); settleTimer = null; }
};

const revealIncoming = () => {
  incomingVisible.value = true;
  if (settleTimer) clearTimeout(settleTimer);
  settleTimer = setTimeout(() => {
    previousSrc.value = "";
    settleTimer = null;
  }, 340);
};

watch(
  () => props.src,
  (nextSrc, prevSrc) => {
    clearTimers();
    if (prevSrc && prevSrc !== nextSrc && nextSrc) {
      previousSrc.value = prevSrc;
      incomingVisible.value = false;
      revealTimer = setTimeout(revealIncoming, 450);
    } else {
      previousSrc.value = "";
      incomingVisible.value = true;
    }
  }
);

const onIncomingLoad = () => {
  if (revealTimer) { clearTimeout(revealTimer); revealTimer = null; }
  revealIncoming();
};

const onIncomingError = (event: Event) => {
  clearTimers();
  previousSrc.value = "";
  incomingVisible.value = true;
  emit("unavailable", event);
};

const onMemberError = (event: Event, url: string) => {
  const target = event?.currentTarget as unknown as { dataset?: { source?: string } } | undefined;
  if (target?.dataset?.source) {
    emit("unavailable", event);
    return;
  }
  const fallbackEvent = { currentTarget: { dataset: { source: url } } } as unknown as Event;
  emit("unavailable", fallbackEvent);
};

onBeforeUnmount(clearTimers);
</script>

<style scoped>
.portrait-stage-pane {
  position: relative;
  width: 38vw;
  min-width: 300px;
  max-width: 440px;
  height: 100%;
  flex-shrink: 0;
  overflow: hidden;
  background-color: #192621;
  border-right: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.1));
}

.portrait-stage-pane.is-multi-stage {
  width: 42vw;
  min-width: 340px;
  max-width: 520px;
}

.portrait-stage-wash {
  position: absolute;
  inset: -24px;
  width: calc(100% + 48px);
  height: calc(100% + 48px);
  filter: blur(28px);
  opacity: 0.38;
}

.portrait-stage-image {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 1;
  transform-origin: center 22%;
  transition: opacity 320ms ease;
}

.portrait-stage-image.is-entering {
  opacity: 0;
}

.portrait-stage-image.is-previous {
  transition: none;
}

.portrait-stage-image.is-breathing,
.portrait-cast-image.is-breathing {
  animation: portrait-breathe 16s ease-in-out infinite;
}

@keyframes portrait-breathe {
  0%, 100% {
    transform: scale(1);
  }
  50% {
    transform: scale(1.028);
  }
}

.portrait-cast-stage {
  position: absolute;
  inset: calc(env(safe-area-inset-top, 16px) + 64px) 16px calc(env(safe-area-inset-bottom, 12px) + 92px);
  z-index: 1;
  display: flex;
  align-items: stretch;
  justify-content: center;
  gap: 10px;
}

.portrait-cast-slot {
  position: relative;
  flex: 1;
  min-width: 0;
  border-radius: 18px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background-color: rgba(15, 27, 24, 0.56);
  box-shadow: 0 12px 26px rgba(8, 16, 13, 0.36);
  cursor: pointer;
  transition:
    flex 320ms cubic-bezier(0.22, 1, 0.36, 1),
    transform 320ms cubic-bezier(0.22, 1, 0.36, 1),
    filter 280ms ease,
    opacity 280ms ease,
    border-color 280ms ease,
    box-shadow 280ms ease;
}

.cast-count-2 .portrait-cast-slot.is-active {
  flex: 1.22;
}

.cast-count-2 .portrait-cast-slot.is-dimmed {
  flex: 0.88;
}

.cast-count-3 .portrait-cast-slot.is-active {
  flex: 1.32;
}

.cast-count-3 .portrait-cast-slot.is-dimmed {
  flex: 0.84;
}

.portrait-cast-slot.is-active {
  z-index: 3;
  transform: translateY(0) scale(1);
  filter: brightness(1) saturate(1);
  opacity: 1;
  border-color: var(--cast-accent, #9ad1bf);
  box-shadow:
    0 18px 36px rgba(8, 16, 13, 0.48),
    0 0 0 1px var(--cast-soft, rgba(154, 209, 191, 0.28));
}

.portrait-cast-slot.is-dimmed {
  z-index: 1;
  transform: translateY(10px) scale(0.96);
  filter: brightness(0.68) saturate(0.82);
  opacity: 0.88;
}

.portrait-cast-image {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  transform-origin: center 22%;
}

.portrait-cast-fallback {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: radial-gradient(circle at 50% 35%, var(--cast-soft, rgba(112, 174, 155, 0.28)), rgba(15, 27, 24, 0.86));
}

.portrait-cast-initial {
  font-size: 42px;
  font-weight: 700;
  color: rgba(237, 245, 241, 0.88);
}

.portrait-cast-vignette {
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: linear-gradient(
    180deg,
    rgba(15, 27, 24, 0.04) 48%,
    rgba(15, 27, 24, 0.84) 100%
  );
}

.portrait-cast-nameplate {
  position: absolute;
  left: 10px;
  right: 10px;
  bottom: 10px;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  padding: 5px 8px;
  border-radius: 999px;
  background-color: rgba(15, 27, 24, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.14);
  backdrop-filter: blur(8px);
}

.portrait-cast-slot.is-active .portrait-cast-nameplate {
  border-color: var(--cast-accent, rgba(154, 209, 191, 0.68));
}

.portrait-cast-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
  background-color: var(--cast-accent, #9ad1bf);
}

.portrait-cast-slot.is-speaking .portrait-cast-dot {
  animation: cast-dot-pulse 1.3s ease-in-out infinite;
}

@keyframes cast-dot-pulse {
  0%, 100% {
    transform: scale(1);
    opacity: 0.72;
  }
  50% {
    transform: scale(1.38);
    opacity: 1;
  }
}

.portrait-cast-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  font-weight: 600;
  color: #edf5f1;
}

.portrait-cast-badge {
  flex-shrink: 0;
  font-size: 10px;
  font-weight: 600;
  color: var(--cast-accent, #9ad1bf);
}

.portrait-stage-vignette {
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: linear-gradient(
    180deg,
    rgba(15, 27, 24, 0.28) 0%,
    rgba(15, 27, 24, 0) 24%,
    rgba(15, 27, 24, 0.14) 64%,
    rgba(15, 27, 24, 0.88) 100%
  );
}

.portrait-stage-top {
  position: relative;
  z-index: 2;
  padding: calc(env(safe-area-inset-top, 16px) + 16px) 20px 0;
  display: flex;
  justify-content: flex-end;
}

.portrait-stage-top.has-left-pill {
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}

.portrait-focus-pill {
  display: inline-flex;
  align-items: center;
  min-height: 30px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background-color: rgba(15, 27, 24, 0.48);
  backdrop-filter: blur(10px);
}

.portrait-focus-pill.is-pinned {
  cursor: pointer;
  border-color: rgba(154, 209, 191, 0.52);
  background-color: rgba(24, 48, 39, 0.72);
}

.portrait-focus-text {
  color: rgba(237, 245, 241, 0.9);
  font-size: 11px;
  font-weight: 560;
}

.portrait-expand-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 32px;
  padding: 0 14px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.2);
  background-color: rgba(15, 27, 24, 0.54);
  backdrop-filter: blur(10px);
  cursor: pointer;
}

.portrait-expand-icon {
  width: 15px;
  height: 15px;
  filter: brightness(0) invert(1);
}

.portrait-expand-text {
  color: #edf5f1;
  font-size: 12px;
  font-weight: 560;
}

.portrait-stage-caption {
  position: absolute;
  right: 24px;
  bottom: calc(env(safe-area-inset-bottom, 12px) + 24px);
  left: 24px;
  z-index: 2;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.portrait-stage-title {
  color: #ffffff;
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.2px;
  text-shadow: 0 2px 12px rgba(0, 0, 0, 0.35);
}

.portrait-stage-meta {
  display: flex;
  align-items: center;
  gap: 8px;
}

.portrait-stage-subtitle,
.portrait-stage-sep,
.portrait-stage-affection {
  color: rgba(231, 239, 233, 0.86);
  font-size: 13px;
  font-weight: 550;
}

@media (prefers-reduced-motion: reduce) {
  .portrait-stage-image,
  .portrait-cast-slot {
    transition: none;
  }

  .portrait-stage-image.is-breathing,
  .portrait-cast-image.is-breathing,
  .portrait-cast-slot.is-speaking .portrait-cast-dot {
    animation: none !important;
  }
}
</style>
