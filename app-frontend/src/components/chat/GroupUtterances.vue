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
  </view>
</template>

<script setup lang="ts">
import ChatBubble from "./ChatBubble.vue";
import { getAvatarUrl } from "@/api/characters";
import { resolveGroupSpeakerAccent } from "@/utils/groupDetailView";
import type { GroupSessionMember, GroupUtterance, GroupMemberPortrait } from "@/types/groupSessions";

const props = withDefaults(defineProps<{
  utterances: GroupUtterance[];
  members: GroupSessionMember[];
  portraits?: GroupMemberPortrait[];
  userNickname?: string;
}>(), {
  portraits: undefined,
  userNickname: "",
});

const shouldShowSpeaker = (index: number) =>
  index === 0 || props.utterances[index - 1]?.speaker_persona_id !== props.utterances[index]?.speaker_persona_id;

const speakerAccent = (id: number) => resolveGroupSpeakerAccent(id, props.members);

const memberAvatar = (id: number) => getAvatarUrl(
  props.portraits?.find(row => row.persona_id === id)?.image_path
    || props.members.find(member => member.persona_id === id)?.character.avatar_path || "",
  "sm",
);
</script>
