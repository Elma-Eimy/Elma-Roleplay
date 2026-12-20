<template>
  <view class="page-container app-motion-enter" :class="[`app-theme-${chatSettingsStore.readingPrefs.colorTheme || 'system'}`, { 'is-android': isAndroid }]">
    <AppSoftGlow />

    <AppPageHeader
      title="故事"
      eyebrow="STORIES"
      subtitle="继续一段未完的相遇"
    >
      <template #action>
        <view
          class="plus-btn app-icon-button"
          :class="{ 'is-active': isMenuOpen }"
          role="button"
          aria-label="新建"
          @tap="toggleMenu"
        >
          <image class="plus-icon" src="/static/icons/header_plus.svg" mode="aspectFit" />
        </view>

        <view v-if="isMenuOpen" class="dropdown-menu">
          <view class="menu-item" @tap="handleMenuAction('create_session')">
            <image class="menu-icon" src="/static/icons/menu_chat.svg" mode="aspectFit" />
            <text class="menu-text">开启新故事</text>
          </view>
          <view class="menu-divider"></view>
          <view class="menu-item" @tap="handleMenuAction('create_group')">
            <image class="menu-icon" src="/static/icons/menu_group.svg" mode="aspectFit" />
            <text class="menu-text">发起群聊</text>
          </view>
          <view class="menu-divider"></view>
          <view class="menu-item" @tap="handleMenuAction('add_character')">
            <image class="menu-icon" src="/static/icons/menu_user_plus.svg" mode="aspectFit" />
            <text class="menu-text">创建新角色</text>
          </view>
        </view>

        <view v-if="isMenuOpen" class="menu-backdrop" @tap="isMenuOpen = false"></view>
      </template>
    </AppPageHeader>

    <scroll-view scroll-y class="home-scroll">
      <view class="home-content" :class="{ 'has-recent-stories': recentStories.length > 0 }">
        <view v-if="isHomeLoading && !hasHomeContent" class="home-skeleton">
          <view class="skeleton-feature"></view>
          <view class="skeleton-heading"></view>
          <view class="skeleton-characters">
            <view v-for="index in 4" :key="index" class="skeleton-character"></view>
          </view>
        </view>

        <template v-else-if="hasHomeContent">
          <view v-if="featuredStory" class="featured-section">
            <view class="section-kicker-row">
              <text class="section-kicker">继续故事</text>
              <text class="featured-time">
                {{ formatDate(featuredStory.lastMessageTime) }}
              </text>
            </view>

            <view
              class="featured-card"
              role="button"
              :aria-label="`继续故事${featuredStory.title}`"
              tabindex="0"
              @tap="goToStory(featuredStory)"
              @keydown.enter.prevent="goToStory(featuredStory)"
              @keydown.space.prevent="goToStory(featuredStory)"
              @longpress="onStoryLongPress(featuredStory)"
              @contextmenu.prevent="onStoryLongPress(featuredStory)"
            >
              <AvatarImage
                v-if="featuredBackgroundAvatar"
                class="featured-art"
                :src="getAvatarUrl(featuredBackgroundAvatar, 'card')"
                focal="portrait"
                :lazy-load="false"
              />
              <view class="featured-image-wash"></view>
              <view class="featured-cover-label">{{ featuredStory.kind === 'group' ? '群聊 · 待续' : '未完 · 待续' }}</view>

              <view class="featured-copy">
                <view class="featured-character-row">
                  <view v-if="featuredStory.kind === 'group'" class="featured-group-avatars">
                    <view
                      v-for="(avatar, idx) in featuredStory.avatars.slice(0, 3)"
                      :key="idx"
                      class="featured-group-avatar-item"
                    >
                      <AvatarImage
                        v-if="avatar.avatarPath"
                        class="featured-group-avatar-img"
                        :src="getAvatarUrl(avatar.avatarPath, 'sm')"
                        :lazy-load="false"
                      />
                      <text v-else class="featured-group-avatar-initial">{{ avatar.name.slice(0, 1) }}</text>
                    </view>
                  </view>
                  <view v-else class="featured-status-dot"></view>
                  <text class="featured-character">{{ featuredStory.subtitle }}</text>
                </view>
                <text class="featured-title">{{ featuredStory.title }}</text>
                <text class="featured-preview"><text v-if="featuredStory.draft" class="draft-badge">[草稿]</text>{{ featuredStory.draft || featuredStory.preview }}</text>

                <view class="continue-button" @tap.stop="goToStory(featuredStory)">
                  <text class="continue-label">继续这段故事</text>
                  <text class="continue-arrow">→</text>
                </view>
              </view>
            </view>
          </view>

          <view v-else class="start-story-card">
            <view class="start-story-copy">
              <text class="start-story-kicker">从角色开始</text>
              <text class="start-story-title">挑选一位角色，写下新的篇章</text>
              <text class="start-story-description">你创建的角色会保留各自独立的故事线与记忆。</text>
            </view>
            <view class="start-story-action" @tap="goToCharacterLibrary">
              <text>选择角色</text>
              <text>→</text>
            </view>
          </view>

          <view v-if="quickCharacters.length > 0" class="characters-section">
            <view class="section-heading">
              <view class="section-heading-copy">
                <text class="section-title">我的角色</text>
                <text class="section-caption">每一次相遇，都有新的可能</text>
              </view>
              <view class="section-link" @tap="goToCharacterLibrary">
                <text>查看全部</text>
                <text class="section-link-arrow">›</text>
              </view>
            </view>

            <scroll-view scroll-x class="characters-scroll" :show-scrollbar="false">
              <view class="character-strip">
                <view
                  v-for="character in quickCharacters"
                  :key="character.id"
                  class="character-shortcut"
                  :class="{ 'has-portrait': !!character.avatar_path }"
                  role="button"
                  :aria-label="`查看${character.name || '未命名角色'}的档案`"
                  tabindex="0"
                  @tap="goToCharacter(character.id)"
                  @keydown.enter.prevent="goToCharacter(character.id)"
                  @keydown.space.prevent="goToCharacter(character.id)"
                >
                  <view class="character-portrait-wrap">
                    <AvatarImage
                      v-if="character.avatar_path"
                      class="character-portrait"
                      :src="getAvatarUrl(character.avatar_path, 'card')"
                      focal="portrait"
                    />
                    <text v-else class="character-initial">{{ (character.name || '角色').slice(0, 1) }}</text>
                    <view class="portrait-shade"></view>
                  </view>
                  <view class="character-card-copy">
                    <text class="character-name">{{ character.name || "未命名角色" }}</text>
                    <text class="character-card-link">{{ character.creator ? `作者 · ${character.creator}` : '人物档案 ↗' }}</text>
                  </view>
                </view>

                <view
                  class="character-shortcut add-character-shortcut"
                  role="button"
                  aria-label="创建新角色"
                  tabindex="0"
                  @tap="goToCreateCharacter"
                  @keydown.enter.prevent="goToCreateCharacter"
                  @keydown.space.prevent="goToCreateCharacter"
                >
                  <view class="character-portrait-wrap add-character-portrait">
                    <text class="add-character-plus">＋</text>
                  </view>
                  <text class="character-name add-character-label">新角色</text>
                  <text class="add-character-hint">开启另一段相遇</text>
                </view>
              </view>
            </scroll-view>
          </view>

          <view v-if="recentStories.length > 0" class="recent-section">
            <view class="section-heading recent-heading">
              <view class="section-heading-copy">
                <text class="section-title">最近故事</text>
                <text class="section-caption">翻开其他未完的篇章</text>
              </view>
            </view>

            <view class="recent-story-list">
              <view
                v-for="story in recentStories"
                :key="story.key"
                class="story-row"
                role="button"
                :aria-label="`继续故事${story.title}`"
                tabindex="0"
                @tap="goToStory(story)"
                @keydown.enter.prevent="goToStory(story)"
                @keydown.space.prevent="goToStory(story)"
                @longpress="onStoryLongPress(story)"
                @contextmenu.prevent="onStoryLongPress(story)"
              >
                <AvatarImage
                  v-if="story.kind === 'single'"
                  class="story-avatar"
                  :src="getAvatarUrl(story.avatars[0]?.avatarPath || '', 'sm')"
                  focal="portrait"
                />
                <view
                  v-else
                  class="story-group-avatar"
                  :class="`count-${Math.min(story.avatars.length, 3)}`"
                >
                  <view
                    v-for="(avatar, idx) in story.avatars.slice(0, 3)"
                    :key="idx"
                    class="group-avatar-tile"
                    :class="{ 'is-lead': story.avatars.length === 3 && idx === 0 }"
                  >
                    <AvatarImage
                      v-if="avatar.avatarPath"
                      class="group-avatar-img"
                      :src="getAvatarUrl(avatar.avatarPath, 'sm')"
                    />
                    <text v-else class="group-avatar-fallback">{{ avatar.name.slice(0, 1) }}</text>
                  </view>
                </view>

                <view class="story-copy">
                  <view class="story-meta-row">
                    <view class="story-meta-lead">
                      <text v-if="story.kind === 'group'" class="story-group-badge">群聊</text>
                      <text class="story-character">{{ story.subtitle }}</text>
                    </view>
                    <text class="story-time">
                      {{ formatDate(story.lastMessageTime) }}
                    </text>
                  </view>
                  <text class="story-title">{{ story.title }}</text>
                  <text class="story-preview"><text v-if="story.draft" class="draft-badge">[草稿]</text>{{ story.draft || story.preview }}</text>
                </view>

                <text class="story-chevron">›</text>
              </view>
            </view>
          </view>

          <view v-else-if="featuredStory" class="recent-prompt">
            <text class="recent-prompt-title">这里只有一条故事线</text>
            <text class="recent-prompt-copy">从角色画册选择另一位角色，或从右上角发起群聊，开启不同的相遇。</text>
          </view>
        </template>

        <AppEmptyState
          v-else
          eyebrow="新的篇章"
          title="故事正在等待相遇"
          description="创建或导入一位角色，让第一段故事从这里开始。"
        >
          <template #actions>
            <view class="empty-actions-stack">
              <AppPrimaryButton label="创建角色" block @tap="goToCreateCharacter" />
              <view class="secondary-button" @tap="goToImportCharacter">
                <text class="secondary-button-label">导入角色卡</text>
              </view>
            </view>
          </template>
        </AppEmptyState>
      </view>
    </scroll-view>

    <!-- 重命名会话模态框 -->
    <RenameSessionModal
      :is-open="renamingSessionId !== null"
      :title="newSessionTitle"
      :heading="renamingKind === 'group' ? '重命名群聊' : '重命名会话'"
      placeholder="请输入新名称..."
      :saving="isRenamingSession"
      @close="cancelRename"
      @save="saveRename"
    />
    <AppActionSheet
      :is-open="storyActionTarget !== null"
      :items="storyActionItems"
      :title="storyActionTarget?.title || '故事操作'"
      :is-android="isAndroid"
      @select="onStoryActionSelect"
      @close="storyActionTarget = null"
    />
    <AppConfirmModal
      :is-open="confirmState.isOpen"
      :title="confirmState.title"
      :content="confirmState.content"
      :confirm-text="confirmState.confirmText"
      :cancel-text="confirmState.cancelText"
      :show-cancel="confirmState.showCancel"
      :tone="confirmState.tone"
      :is-android="isAndroid"
      @confirm="handleConfirm"
      @cancel="handleCancel"
    />
    <!-- 自定义底部导航栏 -->
    <TabBar activeTab="index" />
  </view>
</template>

<script setup lang="ts">
import { useChatSettingsStore } from "@/store/chatSettingsStore";
import { computed, ref } from "vue";
import { onShow, onHide } from "@dcloudio/uni-app";
import { usePersonaStore, CHARACTER_PAGE_SIZE } from "@/store/personaStore";
import {
  getRecentSessions,
  getAllSessions,
  updateSessionTitle,
  deleteSession,
} from "@/api/sessions";
import { deleteGroupSession, getGroupSessions, updateGroupSessionTitle } from "@/api/groupSessions";
import { getBaseUrl } from "@/api/config";
import type { RecentSessionSummary } from "@/api/sessions";
import type { GroupSessionDetail } from "@/types/groupSessions";
import { mergeHomeStories, type HomeSingleSession, type HomeStoryItem } from "@/utils/homeStories";
import { readAllChatDrafts, clearChatDraft } from "@/utils/chatDrafts";
import TabBar from "@/components/common/TabBar.vue";
import AvatarImage from "@/components/common/AvatarImage.vue";
import AppEmptyState from "@/components/common/AppEmptyState.vue";
import AppPageHeader from "@/components/common/AppPageHeader.vue";
import AppPrimaryButton from "@/components/common/AppPrimaryButton.vue";
import AppSoftGlow from "@/components/common/AppSoftGlow.vue";
import AppActionSheet, { type ActionSheetItem } from "@/components/common/AppActionSheet.vue";
import AppConfirmModal from "@/components/common/AppConfirmModal.vue";
import RenameSessionModal from "@/components/common/RenameSessionModal.vue";
import { useConfirmDialog } from "@/composables/useConfirmDialog";
import { getAvatarUrl } from "@/api/characters";

const personaStore = usePersonaStore();
const chatSettingsStore = useChatSettingsStore();
const isMenuOpen = ref(false);

const renamingSessionId = ref<number | null>(null);
const renamingKind = ref<"single" | "group">("single");
const newSessionTitle = ref("");
const isRenamingSession = ref(false);
const storyActionTarget = ref<HomeStoryItem | null>(null);
const { confirmState, confirm, handleConfirm, handleCancel, resetConfirm } = useConfirmDialog();

const storyActionItems = computed<ActionSheetItem[]>(() => {
  const story = storyActionTarget.value;
  if (!story) return [];
  return [
    { key: "rename", label: "重命名", icon: "/static/icons/char_pencil.svg" },
    { key: "delete", label: story.kind === "group" ? "删除群聊" : "删除会话", icon: "/static/icons/drawer_trash.svg", danger: true },
  ];
});

const singleSessions = ref<HomeSingleSession[]>([]);
const groupSessions = ref<GroupSessionDetail[]>([]);
const storyDrafts = ref<Record<string, string>>({});
const refreshStoryDrafts = () => {
  storyDrafts.value = readAllChatDrafts();
};
const isLoading = ref(false);
let storyLoadVersion = 0;
const RECENT_SESSION_LIMIT = 50;
const QUICK_CHARACTER_LIMIT = 10;

const stories = computed(() => mergeHomeStories(singleSessions.value, groupSessions.value, storyDrafts.value));
const featuredStory = computed(() => stories.value[0] || null);
const featuredBackgroundAvatar = computed(
  () => featuredStory.value?.avatars.find(item => !!item.avatarPath)?.avatarPath || ""
);
const recentStories = computed(() => stories.value.slice(1));
const quickCharacters = computed(() =>
  personaStore.characterList.slice(0, QUICK_CHARACTER_LIMIT)
);
const isHomeLoading = computed(
  () => isLoading.value || personaStore.isLoadingCharacters
);
const hasHomeContent = computed(
  () => stories.value.length > 0 || personaStore.characterList.length > 0
);

let isAndroid = false;
// #ifdef APP-PLUS
isAndroid = uni.getSystemInfoSync().platform === 'android';
// #endif

const fetchSingleSessions = async (): Promise<HomeSingleSession[]> => {
  try {
    const response = await getRecentSessions(RECENT_SESSION_LIMIT);
    if (!response || !Array.isArray(response.sessions)) {
      throw new Error("最近会话响应格式异常");
    }
    return response.sessions.map(decorateRecentSession);
  } catch (error) {
    // 仅在旧后端尚未提供聚合接口时回退，网络故障时避免制造更多请求。
    if (!isUnsupportedRecentSessionsEndpoint(error)) {
      throw error;
    }
    console.warn("Recent sessions endpoint is unavailable; using legacy requests.");
  }

  // 旧后端回退：复用首页已加载的角色列表，逐一读取其会话。
  const allSessions: HomeSingleSession[] = [];
  const promises = personaStore.characterList.map(async (char) => {
    try {
      const res = await getAllSessions(char.id);
      const sessions = Array.isArray(res?.sessions) ? res.sessions : [];
      const decorated = sessions.map((s) => ({
        ...s,
        characterName: char.name,
        characterAvatar: char.avatar_path,
        lastMessage: s.last_message?.content
          ? s.last_message.content.replace(/\s+/g, " ").trim()
          : "开启新的聊天...",
        lastMessageTime: s.last_message?.created_at || s.updated_at,
        unread: false
      }));
      allSessions.push(...decorated);
    } catch (err) {
      console.error(`Failed to load sessions for character ${char.id}`, err);
    }
  });
  await Promise.all(promises);
  return allSessions;
};

const fetchGroupSessions = async (): Promise<GroupSessionDetail[]> => {
  try {
    const response = await getGroupSessions(RECENT_SESSION_LIMIT, 0);
    return Array.isArray(response?.sessions) ? response.sessions : [];
  } catch (error) {
    console.warn("Failed to load group sessions", error);
    return [];
  }
};

const loadRecentStories = async () => {
  const version = ++storyLoadVersion;
  const server = getBaseUrl();
  isLoading.value = true;
  try {
    const [singleResult, groupResult] = await Promise.allSettled([
      fetchSingleSessions(),
      fetchGroupSessions(),
    ]);
    if (version !== storyLoadVersion || getBaseUrl() !== server) return;
    if (singleResult.status === "fulfilled") {
      singleSessions.value = singleResult.value;
    } else {
      console.error("Failed to load recent sessions", singleResult.reason);
    }
    if (groupResult.status === "fulfilled") {
      groupSessions.value = groupResult.value;
    }
  } finally {
    if (version === storyLoadVersion) {
      isLoading.value = false;
    }
  }
};

const loadHomeData = async () => {
  await personaStore.ensureCharactersLoaded(CHARACTER_PAGE_SIZE);
  await loadRecentStories();
};

const decorateRecentSession = (session: RecentSessionSummary): HomeSingleSession => {
  const lastMessage = session.last_message;
  return {
    ...session,
    characterName: session.character.name,
    characterAvatar: session.character.avatar_path,
    lastMessage: lastMessage?.content
      ? lastMessage.content.replace(/\s+/g, " ").trim()
      : "开启新的聊天...",
    lastMessageTime: lastMessage?.created_at || session.updated_at,
    unread: false,
  };
};

const isUnsupportedRecentSessionsEndpoint = (error: unknown) => {
  const message = error instanceof Error ? error.message : String(error);
  return /\[API Error (404|405|422)\]/.test(message);
};

onShow(() => {
  // #ifndef H5
  uni.hideTabBar({ animation: false });
  // #endif
  refreshStoryDrafts();
  loadHomeData();
});

onHide(() => {
  isMenuOpen.value = false;
  storyActionTarget.value = null;
  resetConfirm();
});

const toggleMenu = () => {
  isMenuOpen.value = !isMenuOpen.value;
};

const handleMenuAction = (action: string) => {
  isMenuOpen.value = false;

  if (action === 'create_session') {
    uni.switchTab({
      url: '/pages/character/index'
    });
  } else if (action === 'create_group') {
    uni.navigateTo({
      url: '/pages/group/create'
    });
  } else if (action === 'add_character') {
    uni.navigateTo({
      url: '/pages/character/create'
    });
  }
};

const goToStory = (story: HomeStoryItem) => {
  if (story.kind === "group") {
    uni.navigateTo({
      url: `/pages/group/detail?sessionId=${story.id}`
    });
    return;
  }
  uni.navigateTo({
    url: `/pages/chat/chat?sessionId=${story.id}`
  });
};

const goToCharacterLibrary = () => {
  uni.switchTab({
    url: "/pages/character/index"
  });
};

const goToCharacter = (characterId: number) => {
  uni.navigateTo({
    url: `/pages/character/detail?id=${characterId}`
  });
};

const goToCreateCharacter = () => {
  uni.navigateTo({
    url: "/pages/character/create"
  });
};

const goToImportCharacter = () => {
  uni.navigateTo({
    url: "/pages/character/create?import=1"
  });
};

const onStoryLongPress = (story: HomeStoryItem) => {
  try {
    uni.vibrateShort({ success: () => {} });
  } catch (_) {}
  storyActionTarget.value = story;
};

const onStoryActionSelect = async (key: string) => {
  const story = storyActionTarget.value;
  storyActionTarget.value = null;
  if (!story) return;

  if (story.kind === "group") {
    if (key === "rename") {
      renamingKind.value = "group";
      renamingSessionId.value = story.id;
      newSessionTitle.value = story.title || "";
      return;
    }
    if (key !== "delete") return;
    const confirmed = await confirm({
      title: "删除群聊",
      content: "确定要删除此群聊吗？所有群聊记录与群内记忆数据将无法找回。",
      confirmText: "删除群聊",
      tone: "danger",
    });
    if (!confirmed) return;
    try {
      await deleteGroupSession(story.id);
      clearChatDraft("group", story.id);
      refreshStoryDrafts();
      await loadRecentStories();
      uni.showToast({ title: "删除成功", icon: "success" });
    } catch (e: unknown) {
      console.error("Failed to delete group session", e);
      const errMessage = e instanceof Error ? e.message : "删除失败，请检查网络与后端配置";
      uni.showToast({ title: errMessage || "删除失败，请检查网络与后端配置", icon: "none", duration: 3000 });
    }
    return;
  }

  const session = story.singleSession;
  if (key === "rename") {
    renamingKind.value = "single";
    renamingSessionId.value = session.id;
    newSessionTitle.value = session.title || session.characterName;
    return;
  }
  if (key !== "delete") return;
  const confirmed = await confirm({
    title: "删除会话",
    content: "确定要删除此会话吗？所有聊天记录与记忆数据将无法找回。",
    confirmText: "删除会话",
    tone: "danger",
  });
  if (!confirmed) return;
  try {
    await deleteSession(session.id);
    clearChatDraft("single", session.id);
    refreshStoryDrafts();
    useChatSettingsStore().removeSession(session.id);
    await loadRecentStories();
    uni.showToast({ title: "删除成功", icon: "success" });
  } catch (e: unknown) {
    console.error("Failed to delete session", e);
    const errMessage = e instanceof Error ? e.message : "删除失败，请检查网络与后端配置";
    uni.showToast({ title: errMessage || "删除失败，请检查网络与后端配置", icon: "none", duration: 3000 });
  }
};

const cancelRename = () => {
  if (isRenamingSession.value) return;
  renamingSessionId.value = null;
  renamingKind.value = "single";
  newSessionTitle.value = "";
};

const saveRename = async (submittedTitle?: string) => {
  const nextTitle = (typeof submittedTitle === "string" ? submittedTitle : newSessionTitle.value).trim();
  if (renamingSessionId.value !== null && nextTitle !== "" && !isRenamingSession.value) {
    isRenamingSession.value = true;
    try {
      if (renamingKind.value === "group") {
        await updateGroupSessionTitle(renamingSessionId.value, nextTitle);
      } else {
        await updateSessionTitle(renamingSessionId.value, nextTitle);
      }
      isRenamingSession.value = false;
      cancelRename();
      await loadRecentStories();
    } catch (e) {
      isRenamingSession.value = false;
      console.error("Failed to update session title", e);
      const errMessage = e instanceof Error ? e.message : "重命名失败，请稍后重试";
      uni.showToast({ title: errMessage || "重命名失败", icon: "none" });
    }
  }
};

const formatDate = (dateString: string) => {
  if (!dateString) return "";
  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return "";

  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMinutes = Math.floor(diffMs / 60000);

  if (diffMinutes >= 0 && diffMinutes < 1) return "刚刚";
  if (diffMinutes >= 1 && diffMinutes < 60) return `${diffMinutes} 分钟前`;

  const isToday = date.toDateString() === now.toDateString();
  if (isToday) {
    return `今天 ${date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
  }

  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) return "昨天";

  return date.toLocaleDateString("zh-CN", { month: "numeric", day: "numeric" });
};
</script>

<style scoped>
@import "./index.css";
</style>
