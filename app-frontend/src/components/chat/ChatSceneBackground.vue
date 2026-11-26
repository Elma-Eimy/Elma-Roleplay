<template>
  <view class="chat-bg" :class="{ 'mode-clean': !immersive, 'is-immersive': immersive }">
    <image v-if="immersive && wide" class="chat-scene-wash" :src="previousSrc || src" mode="aspectFill" aria-hidden="true" />
    <image
      v-if="immersive && previousSrc"
      class="chat-scene-image is-previous"
      :src="previousSrc"
      :mode="wide ? 'aspectFit' : 'aspectFill'"
      aria-hidden="true"
    />
    <image
      v-if="immersive"
      :key="src"
      class="chat-scene-image"
      :class="{ 'is-entering': !incomingVisible }"
      :src="src"
      :mode="wide ? 'aspectFit' : 'aspectFill'"
      :data-source="src"
      @load="onIncomingLoad"
      @error="onIncomingError"
    />
  </view>
</template>

<script setup lang="ts">
import { ref, watch, onBeforeUnmount } from "vue";

const props = defineProps<{ src: string; immersive: boolean; wide: boolean }>();
const emit = defineEmits<{ (event: 'unavailable', error: Event): void }>();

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
  () => [props.src, props.immersive] as const,
  ([nextSrc, nextImmersive], [prevSrc, prevImmersive]) => {
    clearTimers();
    if (!nextImmersive || !nextSrc) {
      previousSrc.value = "";
      incomingVisible.value = true;
      return;
    }
    if (prevImmersive && prevSrc && prevSrc !== nextSrc) {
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
.chat-bg { position: absolute; inset: 0; pointer-events: none; z-index: 0; }
.mode-clean { display: none; }
.chat-scene-image {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 1;
  transition: opacity 320ms ease;
}
.chat-scene-image.is-entering { opacity: 0; }
.chat-scene-image.is-previous { transition: none; }
.is-immersive { background: #24342c; }
.chat-scene-wash { position: absolute; inset: -24px; width: calc(100% + 48px); height: calc(100% + 48px); filter: blur(20px); opacity: .32; }
.is-immersive::after { content: ''; position: absolute; inset: 0; background: linear-gradient(180deg, rgba(10,18,18,.40) 0%, transparent 22%, transparent 72%, rgba(10,18,18,.40) 100%); }
@media (prefers-reduced-motion: reduce) {
  .chat-scene-image { transition: none; }
}
</style>
