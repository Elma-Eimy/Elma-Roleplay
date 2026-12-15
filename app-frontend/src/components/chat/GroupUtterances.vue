<template>
  <view class="group-utterances">
    <ChatBubble
      v-for="(utterance, index) in utterances"
      :key="utterance.item_id"
      :message="{ role: 'assistant', content: utterance.content, status: 'done' }"
      :character-name="utterance.speaker_name"
      :avatar-url="memberAvatar(utterance.speaker_persona_id)"
      :speaker-accent="speakerAccent(utterance.speaker_persona_id)"
      :user-nickname="userNickname"
      :show-avatar="shouldShowSpeaker(index)"
      :show-name="shouldShowSpeaker(index)"
      read-only
    />
    <view v-if="liveUtterance" class="group-live-utterance is-relay-speaking">
      <ChatBubble
        :key="`live-${liveUtterance.round_id}-${liveUtterance.candidate_id}-${liveUtterance.sequence}`"
        :message="{
          role: 'assistant',
          content: liveUtterance.content,
          reasoning_content: liveUtterance.reasoning || null,
          status: 'streaming',
        }"
        :character-name="liveUtterance.speaker_name"
        :avatar-url="memberAvatar(liveUtterance.speaker_persona_id)"
        :speaker-accent="speakerAccent(liveUtterance.speaker_persona_id)"
        :user-nickname="userNickname"
        :show-avatar="shouldShowLiveSpeaker"
        :show-name="shouldShowLiveSpeaker"
        animate-entry
        read-only
      />
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import ChatBubble from "./ChatBubble.vue";
import { getAvatarUrl } from "@/api/characters";
import { resolveGroupSpeakerAccent } from "@/utils/groupDetailView";
import type { GroupLiveUtterance, GroupSessionMember, GroupUtterance, GroupMemberPortrait } from "@/types/groupSessions";

const props = withDefaults(defineProps<{
  utterances: GroupUtterance[];
  members: GroupSessionMember[];
  portraits?: GroupMemberPortrait[];
  userNickname?: string;
  liveUtterance?: GroupLiveUtterance | null;
}>(), {
  portraits: undefined,
  userNickname: "",
  liveUtterance: null,
});

const shouldShowSpeaker = (index: number) =>
  index === 0 || props.utterances[index - 1]?.speaker_persona_id !== props.utterances[index]?.speaker_persona_id;

const shouldShowLiveSpeaker = computed(() => {
  if (!props.liveUtterance) return false;
  if (!props.utterances.length) return true;
  return props.utterances[props.utterances.length - 1]?.speaker_persona_id !== props.liveUtterance.speaker_persona_id;
});

const speakerAccent = (id: number) => resolveGroupSpeakerAccent(id, props.members);

const memberAvatar = (id: number) => getAvatarUrl(
  props.portraits?.find(row => row.persona_id === id)?.image_path
    || props.members.find(member => member.persona_id === id)?.character.avatar_path || "",
  "sm",
);
</script>

<style scoped>
.group-live-utterance.is-relay-speaking :deep(.avatar) {
  box-shadow: 0 0 0 3rpx var(--speaker-accent, var(--app-color-primary, #70ae9b)),
    0 10rpx 24rpx rgba(45, 72, 62, 0.16);
  animation: group-relay-avatar-glow 1.8s ease-in-out infinite;
}
@keyframes group-relay-avatar-glow {
  0%, 100% { transform: scale(1); }
  50% { transform: scale(1.04); }
}
@media (prefers-reduced-motion: reduce) {
  .group-live-utterance.is-relay-speaking :deep(.avatar) { animation: none !important; }
}
</style>
