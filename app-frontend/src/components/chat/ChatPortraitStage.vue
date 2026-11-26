<template>
  <view class="portrait-stage-pane">
    <image class="portrait-stage-wash" :src="previousSrc || src" mode="aspectFill" aria-hidden="true" />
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
      :class="{ 'is-entering': !incomingVisible }"
      :src="src"
      mode="aspectFill"
      :data-source="src"
      @load="onIncomingLoad"
      @error="onIncomingError"
    />
    <view class="portrait-stage-vignette"></view>

    <view v-if="canExpand" class="portrait-stage-top">
      <view class="portrait-expand-pill" role="button" aria-label="全屏欣赏立绘" @tap="emit('expand')">
        <image class="portrait-expand-icon" src="/static/icons/char_camera.svg" mode="aspectFit" />
        <text class="portrait-expand-text">全屏欣赏</text>
      </view>
    </view>

    <view class="portrait-stage-caption">
      <text class="portrait-stage-title">{{ title }}</text>
      <view v-if="subtitle || typeof affectionScore === 'number'" class="portrait-stage-meta">
        <text v-if="subtitle" class="portrait-stage-subtitle">{{ subtitle }}</text>
        <text v-if="subtitle && typeof affectionScore === 'number'" class="portrait-stage-sep">·</text>
        <text v-if="typeof affectionScore === 'number'" class="portrait-stage-affection">好感 {{ affectionScore }}</text>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref, watch, onBeforeUnmount } from "vue";

const props = defineProps<{
  src: string;
  title: string;
  subtitle?: string;
  affectionScore?: number;
  canExpand?: boolean;
}>();

const emit = defineEmits<{
  (event: "unavailable", error: Event): void;
  (event: "expand"): void;
}>();

const previousSrc = ref("");
const incomingVisible = ref(true);
let revealTimer: ReturnType<typeof setTimeout> | null = null;
let settleTimer: ReturnType<typeof setTimeout> | null = null;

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
  transition: opacity 320ms ease;
}

.portrait-stage-image.is-entering {
  opacity: 0;
}

.portrait-stage-image.is-previous {
  transition: none;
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
  .portrait-stage-image {
    transition: none;
  }
}
</style>
