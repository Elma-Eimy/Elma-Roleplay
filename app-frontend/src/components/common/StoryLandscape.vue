<template>
  <view class="landscape" :class="variant" :style="skyStyle" aria-hidden="true">
    <view v-if="variant === 'cover'" class="sun"></view>
    <image v-if="variant !== 'tile'" class="hills" src="/static/story-hills.svg" mode="scaleToFill" />
    <text v-if="variant !== 'cover'" class="initial">{{ initial }}</text>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { STORY_PALETTES, type StoryPaletteId } from "@/composables/useStoryKeepsakes";

const props = defineProps<{
  name: string;
  variant: "cover" | "portrait" | "small" | "tile";
  palette?: StoryPaletteId;
}>();

const initial = computed(() => Array.from(props.name.trim())[0] || "故");
// 未指定配色时按名字取色，让同一角色在不同页面和排序下保持一致。
const skyStyle = computed(() => {
  let seed = 0;
  for (const char of props.name.trim()) seed = (seed * 31 + (char.codePointAt(0) || 0)) >>> 0;
  const tone = STORY_PALETTES.find(item => item.id === props.palette)
    ?? STORY_PALETTES[seed % STORY_PALETTES.length];
  return { background: `linear-gradient(160deg, ${tone.mist}, ${tone.color} 56%, #192c34)` };
});
</script>

<style scoped>
.landscape, .hills {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  overflow: hidden;
}
.landscape { display: flex; align-items: center; justify-content: center; }
.sun {
  position: absolute;
  width: 84rpx;
  height: 84rpx;
  right: 15%;
  top: 13%;
  border-radius: 50%;
  background: #fff0cc;
  box-shadow: 0 0 60rpx rgba(255, 231, 174, .62);
}
.initial {
  position: relative;
  color: #fff9ed;
  font-family: var(--app-font-serif, serif);
  font-size: 116rpx;
  text-shadow: 0 2rpx 16rpx rgba(10, 27, 26, .24);
  line-height: 1.1;
}
.portrait .initial, .small .initial { transform: translateY(-54%); }
.small .initial { font-size: 72rpx; }
.tile .initial { font-size: 46rpx; }

@media (orientation: landscape) and (max-height: 500px) {
  .portrait .initial, .small .initial { font-size: 44px; }
  .tile .initial { font-size: 23px; }
  .sun { height: 40px; width: 40px; }
}
</style>
