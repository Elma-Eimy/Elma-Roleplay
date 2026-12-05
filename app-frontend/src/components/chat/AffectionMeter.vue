<template>
  <view>
    <view class="section-title-row">
      <text class="section-title">{{ label }}</text>
      <view class="affection-value-wrapper">
        <text v-if="stageLabel" class="affection-stage-pill">{{ stageLabel }}</text>
        <image class="affection-heart-icon-drawer" :src="(score ?? 0) >= 50 ? '/static/icons/meta_heart.svg' : '/static/icons/meta_heart_broken.svg'" mode="aspectFit" />
        <text class="affection-value">{{ score === null ? '同步中…' : `${score} / 100` }}</text>
      </view>
    </view>
    <view class="progress-bg" role="progressbar" :aria-valuenow="score === null ? undefined : Math.min(100, Math.max(0, score))" :aria-valuemin="0" :aria-valuemax="100" :aria-label="label"><view class="progress-bar-gradient" :style="{ width: Math.min(100, Math.max(0, score ?? 0)) + '%' }" /></view>
  </view>
</template>
<script setup lang="ts">
import { computed } from "vue";
import { describeAffectionStage } from "@/utils/chatDisplay";

const props = withDefaults(defineProps<{ score: number | null; label?: string }>(), { label: "好感度" });
const stageLabel = computed(() => describeAffectionStage(props.score));
</script>
<style scoped>
@import "./chatDrawer.css";
.progress-bg { margin-top: 18rpx; }
.affection-stage-pill {
  padding: 2rpx 12rpx;
  border-radius: 999rpx;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 20rpx;
  font-weight: 600;
  line-height: 1.4;
}
</style>
