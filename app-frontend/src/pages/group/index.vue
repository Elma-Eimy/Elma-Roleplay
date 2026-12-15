<template>
  <view class="group-page app-motion-enter" :class="`app-theme-${chatSettingsStore.readingPrefs?.colorTheme || 'system'}`">
    <AppSoftGlow />
    <AppPageHeader title="群聊故事" eyebrow="GROUP STORIES" subtitle="让不同的角色在同一场景相遇" show-back>
      <template #action>
        <view class="group-action header-create-pill" role="button" aria-label="新建群聊" tabindex="0" @tap="create">
          <text class="header-create-text">+ 新建</text>
        </view>
      </template>
    </AppPageHeader>
    <scroll-view class="group-scroll" scroll-y @scrolltolower="loadMore">
      <view class="group-content">
        <view class="group-notice">
          <text class="group-copy">{{ USE_MOCK ? '离线模式可创建和查看示例群聊，角色生成需连接后端。' : '选择一段故事继续互动，角色会根据场景接话。下一条消息将确认上一轮采用的内容。' }}</text>
        </view>
        <AppStatusState v-if="loading && !groups.length" kind="loading" title="正在读取群聊" />
        <AppStatusState v-else-if="error && !groups.length" kind="error" title="群聊加载失败" :description="error" action-label="重新加载" @action="refresh" />
        <AppStatusState v-else-if="!groups.length" kind="empty" title="还没有群聊故事" description="选择 2–5 名角色，设定他们共同的起点。" action-label="创建群聊" @action="create" />
        <template v-else>
          <view class="group-toolbar">
            <text class="group-caption">共 {{ total }} 个群聊</text>
            <view class="group-action" role="button" :aria-disabled="loading" @tap="refresh">刷新</view>
          </view>
          <view
            v-for="group in groups"
            :key="group.session_id"
            class="group-card group-list-card"
            role="button"
            :aria-label="`查看${group.title}`"
            tabindex="0"
            @tap="open(group.session_id)"
            @keydown.enter.prevent="open(group.session_id)"
            @keydown.space.prevent="open(group.session_id)"
          >
            <view class="group-collage" :class="`count-${Math.min(activeMembers(group).length, 3)}`">
              <view
                v-for="(member, idx) in activeMembers(group).slice(0, 3)"
                :key="member.persona_id"
                class="collage-tile"
                :class="{ 'is-lead': activeMembers(group).length >= 3 && idx === 0 }"
              >
                <AvatarImage
                  v-if="member.character.avatar_path"
                  class="collage-img"
                  :src="getAvatarUrl(member.character.avatar_path, 'sm')"
                />
                <text v-else class="collage-fallback">{{ (member.character.name || '角').slice(0, 1) }}</text>
              </view>
            </view>

            <view class="group-card-body">
              <view class="group-card-top">
                <text class="group-heading group-card-title">{{ group.title }}</text>
                <text class="group-time">{{ formatDate(group.last_message?.created_at || group.updated_at || group.created_at) }}</text>
              </view>
              <text class="group-members-line">{{ memberNames(group) }}</text>
              <view class="group-card-bottom">
                <text class="group-preview-line">
                  <text v-if="draftText(group.session_id)" class="draft-badge">[草稿]</text>
                  {{ draftText(group.session_id) || resolveGroupPreview(group) }}
                </text>
                <text class="group-card-arrow">›</text>
              </view>
            </view>
          </view>
          <text v-if="error" class="group-error">{{ error }}</text>
          <view v-if="hasMore" class="group-load-more" role="button" :aria-disabled="loading" @tap="loadMore">{{ loading ? '正在读取…' : '加载更多群聊' }}</view>
          <text v-else class="group-end-note">已显示全部群聊</text>
        </template>
      </view>
    </scroll-view>
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { onShow, onHide, onUnload } from "@dcloudio/uni-app";
import AppPageHeader from "@/components/common/AppPageHeader.vue";
import AppSoftGlow from "@/components/common/AppSoftGlow.vue";
import AppStatusState from "@/components/common/AppStatusState.vue";
import AvatarImage from "@/components/common/AvatarImage.vue";
import { getAvatarUrl } from "@/api/characters";
import { USE_MOCK } from "@/api/config";
import { useChatSettingsStore } from "@/store/chatSettingsStore";
import { useGroupSessionList } from "@/composables/useGroupSessions";
import { readAllChatDrafts } from "@/utils/chatDrafts";
import { resolveGroupPreview } from "@/utils/homeStories";
import { getActiveGroupMembers } from "@/utils/groupDetailView";
import type { GroupSessionDetail } from "@/types/groupSessions";

const chatSettingsStore = useChatSettingsStore();
const state = useGroupSessionList();
const { groups, loading, error, total, hasMore } = state;
const drafts = ref<Record<string, string>>({});

const refreshDrafts = () => {
  drafts.value = readAllChatDrafts();
};

onShow(() => {
  refreshDrafts();
  state.show();
});
onHide(state.hide);
onUnload(state.hide);

const refresh = () => {
  refreshDrafts();
  void state.load();
};
const loadMore = () => state.load(true);
const create = () => uni.navigateTo({ url: "/pages/group/create" });
const open = (id: number) => {
  if (groups.value.some(group => group.session_id === id)) uni.navigateTo({ url: `/pages/group/detail?sessionId=${id}` });
};
const activeMembers = (group: GroupSessionDetail) => getActiveGroupMembers(group.members);
const memberNames = (group: GroupSessionDetail) => activeMembers(group).map(member => member.character.name).join(" · ");
const draftText = (sessionId: number) => (drafts.value[`group:${sessionId}`] || "").replace(/\s+/g, " ").trim();

const formatDate = (dateString: string | null | undefined) => {
  if (!dateString) return "";
  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return "";
  const now = new Date();
  const diffMinutes = Math.floor((now.getTime() - date.getTime()) / 60000);
  if (diffMinutes >= 0 && diffMinutes < 1) return "刚刚";
  if (diffMinutes >= 1 && diffMinutes < 60) return `${diffMinutes} 分钟前`;
  if (date.toDateString() === now.toDateString()) {
    return `今天 ${date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
  }
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) return "昨天";
  return date.toLocaleDateString("zh-CN", { month: "numeric", day: "numeric" });
};
</script>

<style scoped>
@import "./group.css";

.header-create-pill {
  min-height: 58rpx;
  padding: 0 22rpx;
  background-color: var(--app-color-primary-soft);
  border: 1px solid var(--app-color-border);
}

.header-create-text {
  font-size: 23rpx;
  font-weight: 650;
  color: var(--app-color-primary-strong);
}

.group-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16rpx;
}

.group-list-card {
  display: flex;
  align-items: center;
  gap: 24rpx;
  padding: 26rpx 28rpx;
  cursor: pointer;
}

.group-list-card:active {
  transform: scale(0.988);
  border-color: var(--app-color-border-strong);
}

.group-collage {
  width: 104rpx;
  height: 104rpx;
  flex-shrink: 0;
  display: flex;
  flex-wrap: wrap;
  align-content: center;
  justify-content: center;
  gap: 4rpx;
  padding: 6rpx;
  box-sizing: border-box;
  border-radius: 22rpx;
  border: 1px solid var(--app-color-border);
  background-color: var(--app-color-primary-soft);
  overflow: hidden;
}

.collage-tile {
  width: 44rpx;
  height: 44rpx;
  border-radius: 10rpx;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--app-color-surface-soft);
}

.collage-tile.is-lead {
  margin: 0 22rpx;
}

.collage-img {
  width: 100%;
  height: 100%;
}

.collage-fallback {
  color: var(--app-color-primary-strong);
  font-size: 20rpx;
  font-weight: 650;
}

.group-card-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6rpx;
}

.group-card-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 14rpx;
}

.group-card-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 30rpx;
}

.group-time {
  flex-shrink: 0;
  font-size: 21rpx;
  color: var(--app-color-text-muted);
}

.group-members-line {
  font-size: 22rpx;
  font-weight: 600;
  color: var(--app-color-primary-strong);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-card-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
  margin-top: 2rpx;
}

.group-preview-line {
  flex: 1;
  min-width: 0;
  font-size: 24rpx;
  line-height: 1.5;
  color: var(--app-color-text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.draft-badge {
  color: var(--app-color-primary-strong);
  font-weight: 650;
  margin-right: 6rpx;
}

.group-card-arrow {
  flex-shrink: 0;
  font-size: 32rpx;
  color: var(--app-color-text-muted);
  line-height: 1;
}

.group-load-more {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 76rpx;
  margin-top: 8rpx;
  border-radius: var(--app-radius-pill, 999rpx);
  border: 1px solid var(--app-color-border-strong);
  background-color: var(--app-color-surface);
  color: var(--app-color-primary-strong);
  font-size: 24rpx;
  font-weight: 600;
}

.group-end-note {
  display: block;
  text-align: center;
  padding: 20rpx 0 8rpx;
  font-size: 22rpx;
  color: var(--app-color-text-muted);
}

@media (hover: hover) {
  .group-list-card:hover {
    transform: translateY(-2px);
    box-shadow: var(--app-shadow-raised);
  }
}
</style>
