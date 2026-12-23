<template>
  <view v-if="season" class="season-scene" :class="[season, { quiet }]" aria-hidden="true">
    <image class="sprig" :src="`/static/seasons/${season}.svg`" mode="aspectFit" />
    <view v-if="settings.readingPrefs.seasonMotion" class="drift">
      <view v-for="(left, index) in paths" :key="index" class="trail"
        :style="{ left: left + '%', animationDelay: -(index * 3 + 2) + 's', animationDuration: (15 + index % 5 * 2) + 's' }">
        <view class="petal"></view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useChatSettingsStore } from "@/store/chatSettingsStore";

const props = defineProps<{ quiet?: boolean }>();
const settings = useChatSettingsStore();
const season = computed(() => settings.activeSeason);
// 阅读页只让少量装饰经过外沿，正文中央保持清晰。
const paths = computed(() => props.quiet ? [3, 96, 6, 92] : [10, 31, 91, 74, 5, 56, 96, 20]);
</script>

<style scoped>
.season-scene, .drift {
  position: absolute;
  inset: 0;
  overflow: hidden;
  pointer-events: none;
  user-select: none;
}
.season-scene {
  --tint: rgba(225, 119, 149, .2);
  background: radial-gradient(ellipse at 85% 0%, var(--tint), transparent 42%),
    radial-gradient(ellipse at 0% 95%, var(--tint), transparent 32%);
}
.summer { --tint: rgba(95, 174, 139, .2); }
.autumn { --tint: rgba(224, 141, 56, .22); }
.winter { --tint: rgba(114, 162, 198, .22); }
.sprig {
  position: absolute;
  top: calc(env(safe-area-inset-top, 0px) - 12rpx);
  right: -20rpx;
  width: 380rpx;
  height: 192rpx;
  opacity: .67;
  -webkit-mask-image: linear-gradient(black 55%, transparent);
  mask-image: linear-gradient(black 55%, transparent);
}
.quiet { opacity: .52; }
.quiet .sprig { top: calc(env(safe-area-inset-top, 0px) + 60rpx); opacity: .34; }
.trail {
  position: absolute;
  top: -22px;
  animation: descend 18s linear infinite;
}
.petal {
  width: 10px;
  height: 15px;
  border-radius: 85% 12% 80% 18%;
  background: linear-gradient(125deg, #f8c8d4, #d55b82);
  animation: flutter 5.8s ease-in-out infinite alternate;
}
.trail:nth-child(even) .petal { animation-delay: -3.5s; width: 7px; height: 10px; }
.summer .petal, .winter .petal { width: 5px; height: 5px; border-radius: 50%; }
.summer .petal { background: #f4d150; box-shadow: 0 0 9px 3px rgba(232, 187, 51, .48); }
.summer .trail { animation-direction: reverse; }
.autumn .petal { background: linear-gradient(130deg, #eeb951, #be4924); }
.winter .petal { background: #fff; box-shadow: 0 0 5px 2px rgba(117, 166, 194, .44); }
@keyframes descend {
  0% { transform: translateY(0); opacity: 0; }
  12%, 84% { opacity: .7; }
  100% { transform: translateY(calc(100vh + 44px)); opacity: 0; }
}
@keyframes flutter {
  from { transform: translateX(-12px) rotate(-30deg) scaleX(.55); }
  53% { transform: translateX(9px) rotate(80deg) scaleX(1); }
  to { transform: translateX(-4px) rotate(185deg) scaleX(.48); }
}
@media (prefers-reduced-motion: reduce) {
  .drift { display: none; }
  .trail, .petal { animation: none; }
}
@media (min-width: 1000px) {
  .sprig { width: 300px; height: 152px; }
}
</style>
