<template>
  <view class="member-states">
    <view v-for="state in states" :key="state.persona_id" class="member-state">
      <view class="member-overview">
        <AvatarImage class="member-portrait" :src="memberImage(state)" />
        <view class="member-identity">
          <text class="member-title">{{ memberName(state.persona_id) }}</text>
          <text class="member-mood">{{ state.current_mood || '心情未记录' }}</text>
        </view>
      </view>
      <AffectionMeter :score="state.affection_score" :label="`对${userNickname || '你'}的好感`" />
      <button class="detail-toggle" :aria-expanded="!!expanded[state.persona_id]" @tap="expanded[state.persona_id] = !expanded[state.persona_id]">{{ expanded[state.persona_id] ? '收起详情' : '状态与关系' }} <text>{{ expanded[state.persona_id] ? '−' : '＋' }}</text></button>
      <view v-if="expanded[state.persona_id]" class="member-detail">
        <text v-if="state.role_state.scene" class="state-copy">场景：{{ state.role_state.scene }}</text>
        <text v-if="state.role_state.time" class="state-copy">时间：{{ state.role_state.time }}</text>
        <view v-for="(actor, name) in state.role_state.characters" :key="name">
          <text class="state-copy">{{ name }}：{{ actorDescription(actor) }}</text>
        </view>
        <text class="state-label">入群时的认知</text>
        <text class="state-copy">{{ state.cognition_state === undefined ? '当前服务器未提供认知资料。' : state.cognition_state || '入群时尚无认知摘要。' }}</text>
        <text class="state-label">当前的认识与关系</text>
        <text v-if="state.insights === undefined" class="state-copy">当前服务器未提供成长资料。</text>
        <text v-else-if="!state.insights.length" class="state-copy">此候选暂无可用的新认识。</text>
        <view v-for="(insight, index) in state.insights" :key="index" class="insight">
          <text class="state-copy">{{ insightLabel(insight) }}</text>
          <text class="state-copy">{{ insight.content }}</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import AffectionMeter from "./AffectionMeter.vue";
import { ref } from "vue";
import type { GroupCandidateMemberState, GroupMemberInsight, GroupSessionMember } from "@/types/groupSessions";
import type { ActorState } from "@/types/roleState";
import AvatarImage from "@/components/common/AvatarImage.vue";
import { getAvatarUrl } from "@/api/characters";

const props = defineProps<{ states: GroupCandidateMemberState[]; members: GroupSessionMember[]; userNickname: string }>();
const expanded = ref<Record<number, boolean>>({});
const memberImage = (state: GroupCandidateMemberState) => getAvatarUrl(state.portrait?.image_path
  || props.members.find(member => member.persona_id === state.persona_id)?.character.avatar_path || '', 'sm');
const memberName = (id: number) => {
  const member = props.members.find(row => row.persona_id === id);
  return member?.character.name || "未知成员";
};
const actorDescription = (actor: ActorState) => [actor.relationship, actor.feelings, actor.attitude, actor.posture, actor.clothing, actor.location, actor.activity, actor.holding].filter(Boolean).join(" · ");
const insightLabel = (insight: GroupMemberInsight) => insight.kind === "cognition" ? "自己的认识"
  : insight.kind === "user" ? `对${props.userNickname}的看法`
    : `对${insight.target_persona_id === null ? insight.target_name || '其他成员' : memberName(insight.target_persona_id)}的看法`;
</script>

<style scoped>
.member-states { display: flex; flex-direction: column; gap: 16rpx; }
.member-state { padding: 22rpx; border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08)); border-radius: 22rpx; background: var(--app-color-surface, #ffffff); }
.member-overview { display: flex; align-items: center; gap: 18rpx; margin-bottom: 14rpx; }
.member-identity { flex: 1; min-width: 0; display: flex; align-items: center; justify-content: space-between; gap: 12rpx; }
.member-title { font-size: 27rpx; font-weight: 650; color: var(--app-color-text-primary, #26332e); overflow-wrap: anywhere; }
.member-portrait { width: 72rpx; height: 72rpx; border-radius: 20rpx; flex-shrink: 0; background: var(--app-color-surface-muted, #f1f5f3); }
.member-mood { padding: 3rpx 14rpx; border-radius: 999rpx; background: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14)); color: var(--app-color-primary-strong, #427a6a); font-size: 20rpx; font-weight: 600; flex-shrink: 0; }
.detail-toggle { display: flex; align-items: center; justify-content: space-between; min-height: 68rpx; margin: 10rpx 0 0; padding: 12rpx 0 0; border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08)); background: transparent; color: var(--app-color-primary-strong, #427a6a); font-size: 23rpx; font-weight: 600; line-height: 1.4; text-align: left; }
.detail-toggle::after { border: 0; }
.member-detail { padding-top: 6rpx; display: flex; flex-direction: column; gap: 8rpx; }
.state-label { display: block; margin-top: 14rpx; color: var(--app-color-primary-strong, #427a6a); font-size: 22rpx; font-weight: 650; }
.state-copy { display: block; margin-top: 4rpx; color: var(--app-color-text-secondary, #64716b); font-size: 23rpx; line-height: 1.65; white-space: pre-wrap; overflow-wrap: anywhere; }
.insight { margin-top: 10rpx; padding: 10rpx 14rpx; border-radius: 0 12rpx 12rpx 0; background: var(--app-color-surface-muted, #f1f5f3); border-left: 4rpx solid var(--app-color-primary, #70ae9b); }
</style>
