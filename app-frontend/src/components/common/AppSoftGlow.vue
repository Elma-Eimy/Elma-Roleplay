<template>
  <view class="app-soft-glow" aria-hidden="true">
    <view class="paper-grain"></view>
    <view class="glow glow-primary"></view>
    <view class="glow glow-secondary"></view>
    <view class="glow glow-warm"></view>
    <SeasonScene />
  </view>
</template>

<script setup lang="ts">
import SeasonScene from "./SeasonScene.vue";
</script>

<style scoped>
.app-soft-glow {
  position: absolute;
  inset: 0;
  z-index: 0;
  overflow: hidden;
  pointer-events: none;
}

.paper-grain {
  position: absolute;
  inset: 0;
  opacity: var(--app-paper-grain-opacity, 0.036);
  background-image:
    radial-gradient(var(--app-paper-grain-dot, rgba(38, 51, 46, 0.42)) 0.65px, transparent 0.65px),
    radial-gradient(var(--app-paper-grain-dot, rgba(38, 51, 46, 0.42)) 0.65px, transparent 0.65px);
  background-size: 16px 16px, 22px 22px;
  background-position: 0 0, 9px 11px;
}

.glow {
  position: absolute;
  border-radius: 50%;
  filter: blur(22px);
  opacity: 0.52;
}

.glow-primary {
  top: -120rpx;
  right: -180rpx;
  width: 520rpx;
  height: 420rpx;
  background: radial-gradient(
    circle,
    var(--app-glow-primary, rgba(112, 174, 155, 0.14)) 0%,
    transparent 70%
  );
}

.glow-secondary {
  top: 280rpx;
  left: -240rpx;
  width: 480rpx;
  height: 480rpx;
  background: radial-gradient(
    circle,
    var(--app-glow-secondary, rgba(139, 184, 220, 0.13)) 0%,
    transparent 72%
  );
}

.glow-warm {
  right: -180rpx;
  bottom: 120rpx;
  width: 400rpx;
  height: 400rpx;
  background: radial-gradient(
    circle,
    var(--app-glow-warm, rgba(241, 201, 141, 0.12)) 0%,
    transparent 72%
  );
}
</style>
