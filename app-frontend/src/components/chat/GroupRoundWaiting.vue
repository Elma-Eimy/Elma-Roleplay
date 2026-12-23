<template>
  <view
    v-if="mode === 'card'"
    class="group-waiting-row"
    :class="{ 'is-immersive': immersive, 'has-speaker-accent': !!speakerAccent }"
    :style="accentStyle"
    role="status"
  >
    <view class="waiting-avatar-stack">
      <AvatarImage
        v-for="(member, mIndex) in members"
        :key="'wait-' + member.persona_id"
        class="waiting-avatar"
        :class="{ 'is-stacked': mIndex > 0 }"
        :src="getAvatarUrl(member.character.avatar_path || '', 'sm')"
      />
    </view>
    <view class="waiting-content-area">
      <text class="waiting-speaker-label">{{ title }}</text>
      <view class="waiting-bubble-card">
        <view class="waiting-pulse-row">
          <view class="ai-thinking">
            <view class="ai-dot"></view>
            <view class="ai-dot delay-1"></view>
            <view class="ai-dot delay-2"></view>
          </view>
          <text class="waiting-subtitle">{{ subtitle }}</text>
        </view>
      </view>
    </view>
  </view>
  <view
    v-else
    class="group-continuation-bar"
    :class="{ 'is-immersive': immersive, 'has-speaker-accent': !!speakerAccent }"
    :style="accentStyle"
    role="status"
  >
    <view class="continuation-avatars">
      <AvatarImage
        v-for="(member, mIndex) in members"
        :key="'cont-' + member.persona_id"
        class="continuation-avatar"
        :class="{ 'is-stacked': mIndex > 0 }"
        :src="getAvatarUrl(member.character.avatar_path || '', 'sm')"
      />
    </view>
    <view class="ai-thinking is-compact">
      <view class="ai-dot"></view>
      <view class="ai-dot delay-1"></view>
      <view class="ai-dot delay-2"></view>
    </view>
    <text class="continuation-copy">{{ copy }}</text>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import AvatarImage from "@/components/common/AvatarImage.vue";
import { getAvatarUrl } from "@/api/characters";
import type { GroupSessionMember } from "@/types/groupSessions";
import type { GroupSpeakerAccent } from "@/utils/groupDetailView";

const props = withDefaults(
  defineProps<{
    mode: "card" | "continuation";
    members: GroupSessionMember[];
    title?: string;
    subtitle?: string;
    copy?: string;
    immersive?: boolean;
    speakerAccent?: GroupSpeakerAccent | null;
  }>(),
  {
    title: "",
    subtitle: "",
    copy: "",
    immersive: false,
    speakerAccent: null,
  }
);

const accentStyle = computed(() => {
  const accent = props.speakerAccent;
  if (!accent) return {};
  return {
    "--speaker-accent": accent.light,
    "--speaker-accent-dark": accent.dark,
    "--speaker-accent-soft": accent.soft,
  };
});
</script>

<style scoped>
.group-waiting-row {
  display: flex; width: 100%; padding: 14rpx 32rpx; gap: 18rpx; align-items: flex-start; box-sizing: border-box;
  animation: waiting-fade-in 0.28s cubic-bezier(0.16, 1, 0.3, 1) both;
}
.waiting-avatar-stack { display: flex; align-items: center; min-width: 72rpx; min-height: 72rpx; flex-shrink: 0; }
.waiting-avatar, .waiting-avatar-stack :deep(.waiting-avatar) {
  width: 44rpx; height: 44rpx; border-radius: 16rpx; flex-shrink: 0;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  border: 2rpx solid var(--app-color-surface, #ffffff);
  box-shadow: 0 6rpx 16rpx rgba(45, 72, 62, 0.12);
}
.waiting-avatar.is-stacked, .waiting-avatar-stack :deep(.waiting-avatar.is-stacked) { margin-left: -18rpx; }
.waiting-content-area { flex: 1; min-width: 0; max-width: calc(100% - 96rpx); display: flex; flex-direction: column; align-items: flex-start; }
.waiting-speaker-label {
  margin-bottom: 8rpx; margin-left: 10rpx;
  color: var(--app-color-primary-strong, #4f8e7c); font-size: var(--app-font-size-caption, 22rpx); font-weight: 650;
}
.waiting-bubble-card {
  padding: 20rpx 26rpx; border-radius: 26rpx; border-top-left-radius: 10rpx;
  background-color: var(--app-color-bubble-ai, rgba(255, 255, 255, 0.72));
  border: 1px solid var(--app-color-bubble-ai-border, rgba(112, 174, 155, 0.22));
  box-shadow: 0 10rpx 30rpx rgba(45, 72, 62, 0.05);
  animation: waiting-glow 2.4s ease-in-out infinite;
}
.waiting-pulse-row { display: flex; align-items: center; gap: 14rpx; flex-wrap: wrap; }
.waiting-subtitle { font-size: 24rpx; line-height: 1.5; color: var(--app-color-text-secondary, #64716b); }
.group-continuation-bar {
  display: inline-flex; align-items: center; align-self: flex-start; flex-wrap: wrap; gap: 12rpx;
  margin: 8rpx 32rpx 16rpx 122rpx; padding: 10rpx 20rpx;
  border-radius: var(--app-radius-pill, 999rpx);
  background-color: var(--app-color-surface-soft, rgba(255, 255, 255, 0.78));
  border: 1px solid var(--app-color-border, rgba(112, 174, 155, 0.18));
  box-shadow: 0 6rpx 18rpx rgba(45, 72, 62, 0.05);
}
.continuation-avatars { display: flex; align-items: center; flex-shrink: 0; }
.continuation-avatar, .continuation-avatars :deep(.continuation-avatar) {
  width: 30rpx; height: 30rpx; border-radius: 10rpx; flex-shrink: 0;
  border: 2rpx solid var(--app-color-surface, #ffffff);
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}
.continuation-avatar.is-stacked, .continuation-avatars :deep(.continuation-avatar.is-stacked) { margin-left: -12rpx; }
.continuation-copy { font-size: 22rpx; line-height: 1.4; color: var(--app-color-text-secondary, #64716b); }
.ai-thinking { display: flex; align-items: center; gap: 8rpx; padding: 4rpx 2rpx; flex-shrink: 0; }
.ai-thinking.is-compact { gap: 6rpx; padding: 2rpx 0; }
.ai-dot {
  width: 10rpx; height: 10rpx; border-radius: 50%;
  background-color: var(--app-color-primary, #70ae9b);
  animation: group-ai-bounce 1.4s ease-in-out infinite;
}
.ai-thinking.is-compact .ai-dot { width: 8rpx; height: 8rpx; }
.ai-dot.delay-1 { animation-delay: 0.2s; }
.ai-dot.delay-2 { animation-delay: 0.4s; }
@keyframes group-ai-bounce {
  0%, 60%, 100% { transform: translateY(0); opacity: 0.35; }
  30% { transform: translateY(-7rpx); opacity: 1; }
}
@keyframes waiting-glow {
  0%, 100% { border-color: var(--app-color-bubble-ai-border, rgba(112, 174, 155, 0.22)); }
  50% { border-color: var(--waiting-glow-accent, var(--app-color-primary, #70ae9b)); }
}
.has-speaker-accent .ai-dot { background-color: var(--speaker-accent, var(--app-color-primary, #70ae9b)); }
.group-waiting-row.has-speaker-accent .waiting-speaker-label { color: var(--speaker-accent, var(--app-color-primary-strong, #4f8e7c)); }
.group-continuation-bar.has-speaker-accent { border-color: var(--speaker-accent-soft, var(--app-color-border, rgba(112, 174, 155, 0.22))); }
.group-waiting-row.has-speaker-accent .waiting-bubble-card { --waiting-glow-accent: var(--speaker-accent, var(--app-color-primary, #70ae9b)); }
@keyframes waiting-fade-in {
  from { opacity: 0; transform: translateY(12rpx); }
  to { opacity: 1; transform: translateY(0); }
}
.group-waiting-row.is-immersive .waiting-speaker-label { color: #ffffff; text-shadow: 0 1px 5px rgba(0, 0, 0, 0.7); }
.group-waiting-row.is-immersive .waiting-bubble-card {
  background-color: rgba(19, 29, 27, 0.72); border-color: rgba(255, 255, 255, 0.2);
}
.group-waiting-row.is-immersive .waiting-subtitle,
.group-continuation-bar.is-immersive .continuation-copy { color: #e0eae4; }
.group-continuation-bar.is-immersive {
  background-color: rgba(19, 29, 27, 0.74); border-color: rgba(255, 255, 255, 0.2);
}
.is-immersive.has-speaker-accent .ai-dot { background-color: var(--speaker-accent-dark, #9ad1bf); }
.group-waiting-row.is-immersive.has-speaker-accent .waiting-speaker-label { color: var(--speaker-accent-dark, #ffffff); }
.group-continuation-bar.is-immersive.has-speaker-accent { border-color: var(--speaker-accent-soft, rgba(255, 255, 255, 0.24)); }
@media (prefers-reduced-motion: reduce) {
  .group-waiting-row, .waiting-bubble-card, .ai-dot { animation: none !important; }
}
</style>
