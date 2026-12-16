<template>
  <view class="cache-ring-panel">
    <view class="ring-stage">
      <view class="ring-outer" :style="ringStyle">
        <view class="ring-inner">
          <text class="ring-value">{{ rateText }}</text>
          <text class="ring-label">缓存命中率</text>
        </view>
      </view>
    </view>

    <view class="ring-breakdown">
      <view class="breakdown-row">
        <view class="breakdown-key">
          <view class="legend-dot is-cached"></view>
          <text class="legend-name">命中缓存</text>
        </view>
        <text class="breakdown-num">{{ formatCompactTokens(cachedTokens) }}</text>
      </view>

      <view class="breakdown-row">
        <view class="breakdown-key">
          <view class="legend-dot is-uncached"></view>
          <text class="legend-name">新增输入</text>
        </view>
        <text class="breakdown-num">{{ formatCompactTokens(uncachedPromptTokens) }}</text>
      </view>

      <view class="breakdown-row">
        <view class="breakdown-key">
          <view class="legend-dot is-completion"></view>
          <text class="legend-name">回复输出</text>
        </view>
        <text class="breakdown-num">{{ formatCompactTokens(completionTokens) }}</text>
      </view>

      <text v-if="reasoningTokens > 0" class="reasoning-note">
        其中思考推理 {{ formatCompactTokens(reasoningTokens) }}
      </text>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import {
  buildRingConicGradient,
  formatCompactTokens,
  formatPercent,
} from "@/utils/dashboardLedger";

const props = defineProps<{
  cacheHitRate: number;
  cachedTokens: number;
  uncachedPromptTokens: number;
  completionTokens: number;
  reasoningTokens: number;
}>();

const rateText = computed(() => formatPercent(props.cacheHitRate, 1));

const ringStyle = computed(() => ({
  backgroundImage: buildRingConicGradient(
    props.cacheHitRate,
    "var(--app-color-primary-strong, #427a6a)",
    "var(--app-color-primary-soft, rgba(112, 174, 155, 0.14))",
  ),
}));
</script>

<style scoped>
.cache-ring-panel {
  display: flex;
  align-items: center;
  gap: 28rpx;
}

.ring-stage {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.ring-outer {
  position: relative;
  width: 212rpx;
  height: 212rpx;
  border-radius: 50%;
  padding: 18rpx;
  box-sizing: border-box;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  box-shadow:
    inset 0 0 0 1px var(--app-color-border, rgba(38, 51, 46, 0.08)),
    0 12rpx 28rpx rgba(45, 72, 62, 0.08);
  transition: transform var(--app-motion-normal, 240ms) ease;
}

.ring-inner {
  width: 100%;
  height: 100%;
  border-radius: 50%;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4rpx;
  box-shadow: inset 0 4rpx 14rpx rgba(45, 72, 62, 0.05);
}

.ring-value {
  font-family: var(--app-font-serif, Georgia, serif);
  font-size: 38rpx;
  font-weight: 700;
  line-height: 1.08;
  color: var(--app-color-text-primary, #26332e);
  font-variant-numeric: tabular-nums;
}

.ring-label {
  font-size: 19rpx;
  letter-spacing: 0.6rpx;
  color: var(--app-color-text-muted, #68766f);
}

.ring-breakdown {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 14rpx;
}

.breakdown-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
}

.breakdown-key {
  display: flex;
  align-items: center;
  gap: 10rpx;
  min-width: 0;
}

.legend-dot {
  width: 14rpx;
  height: 14rpx;
  border-radius: 50%;
  flex-shrink: 0;
}

.legend-dot.is-cached {
  background-color: var(--app-color-primary-strong, #427a6a);
}

.legend-dot.is-uncached {
  background-color: var(--app-color-secondary, #8bb8dc);
}

.legend-dot.is-completion {
  background-color: var(--app-color-warning, #d69c4a);
}

.legend-name {
  font-size: 23rpx;
  color: var(--app-color-text-secondary, #64716b);
}

.breakdown-num {
  font-size: 25rpx;
  font-weight: 650;
  color: var(--app-color-text-primary, #26332e);
  font-variant-numeric: tabular-nums;
}

.reasoning-note {
  margin-top: 2rpx;
  padding-top: 10rpx;
  border-top: 1px dashed var(--app-color-border, rgba(38, 51, 46, 0.08));
  font-size: 21rpx;
  color: var(--app-color-text-muted, #68766f);
  font-variant-numeric: tabular-nums;
}

@media (max-width: 460px) {
  .cache-ring-panel {
    gap: 20rpx;
  }

  .ring-outer {
    width: 184rpx;
    height: 184rpx;
    padding: 16rpx;
  }

  .ring-value {
    font-size: 33rpx;
  }
}
</style>
