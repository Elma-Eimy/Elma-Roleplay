<template>
  <view class="page-container app-motion-enter" :class="[`app-theme-${chatSettingsStore.readingPrefs.colorTheme || 'system'}`, { 'is-android': isAndroid }]">
    <AppSoftGlow />
    <AppPageHeader
      title="角色画册"
      eyebrow="CHARACTERS"
      subtitle="收藏每一位故事主角"
    >
      <template #action>
        <view
          class="plus-btn app-icon-button"
          :class="{ 'is-active': isMenuOpen }"
          role="button"
          aria-label="新建或导入角色"
          tabindex="0"
          @tap="toggleMenu"
          @keydown.enter.prevent="toggleMenu"
          @keydown.space.prevent="toggleMenu"
        >
          <image class="plus-icon" src="/static/icons/header_plus.svg" mode="aspectFit" />
        </view>

        <view v-if="isMenuOpen" class="dropdown-menu">
          <view class="menu-item" @tap="handleMenuAction('create')">
            <image class="menu-icon" src="/static/icons/menu_user_plus.svg" mode="aspectFit" />
            <text class="menu-text">创建新角色</text>
          </view>
          <view class="menu-divider"></view>
          <view class="menu-item" @tap="handleMenuAction('import')">
            <image class="menu-icon" src="/static/icons/char_list.svg" mode="aspectFit" />
            <text class="menu-text">导入角色卡</text>
          </view>
        </view>

        <view v-if="isMenuOpen" class="menu-backdrop" @tap="isMenuOpen = false"></view>
      </template>
    </AppPageHeader>

    <scroll-view scroll-y class="character-scroll" :lower-threshold="360" @scrolltolower="loadNextPage">
      <view class="gallery-content">
        <view v-if="personaStore.characterList.length > 0" class="gallery-toolbar">
          <view class="gallery-toolbar-left">
            <text class="gallery-toolbar-label">你收藏的故事主角</text>
            <text class="gallery-toolbar-count">{{ filteredCharacters.length }}</text>
          </view>
        </view>

        <view v-if="personaStore.characterList.length > 0" class="gallery-search-box">
          <input
            v-model="searchQuery"
            class="gallery-search-input"
            type="text"
            confirm-type="search"
            placeholder="搜索角色名、作者或简介…"
            placeholder-class="gallery-search-placeholder"
          />
          <view
            v-if="searchQuery"
            class="gallery-search-clear"
            role="button"
            aria-label="清空搜索"
            tabindex="0"
            @tap="searchQuery = ''"
            @keydown.enter.prevent="searchQuery = ''"
            @keydown.space.prevent="searchQuery = ''"
          >
            <text>×</text>
          </view>
        </view>

        <scroll-view
          v-if="creatorFilterOptions.length > 0"
          scroll-x
          class="creator-filter-scroll"
          :show-scrollbar="false"
        >
          <view class="creator-filter-row">
            <view
              v-for="item in creatorFilterOptions"
              :key="item.value"
              class="creator-filter-pill"
              :class="{ 'is-active': activeCreatorFilter === item.value }"
              role="button"
              :aria-pressed="activeCreatorFilter === item.value"
              tabindex="0"
              @tap="selectedCreator = item.value"
              @keydown.enter.prevent="selectedCreator = item.value"
              @keydown.space.prevent="selectedCreator = item.value"
            >
              <text class="creator-filter-text">{{ item.label }}</text>
            </view>
          </view>
        </scroll-view>

        <view v-if="isInitialLoading" class="gallery-skeleton">
          <view
            v-for="index in 6"
            :key="index"
            class="skeleton-card"
          ></view>
        </view>

        <view v-else-if="filteredCharacters.length > 0" class="character-grid">
          <view
            v-for="char in filteredCharacters"
            :key="char.id"
            class="character-card"
            role="button"
            :aria-label="`查看${char.name || '未命名角色'}的档案`"
            tabindex="0"
            @tap="goToDetail(char)"
            @keydown.enter.prevent="goToDetail(char)"
            @keydown.space.prevent="goToDetail(char)"
            @longpress="onCharacterLongPress(char)"
            @contextmenu.prevent="onCharacterLongPress(char)"
          >
            <AvatarImage
              class="character-art"
              :src="getAvatarUrl(char.avatar_path || '', 'card')"
              focal="portrait"
            />
            <view class="card-content-gradient"></view>

            <view class="card-label">
              <view class="card-label-dot"></view>
              <text class="card-label-text">{{ char.creator ? `by ${char.creator}` : "角色档案" }}</text>
            </view>

            <view class="card-copy">
              <text class="character-name">{{ char.name || "未命名角色" }}</text>
              <text class="character-description">
                {{ plainCardText(char.description).slice(0, 120) || "这位角色还没有留下介绍。" }}
              </text>
            </view>
          </view>
        </view>

        <AppEmptyState
          v-else-if="personaStore.characterList.length > 0"
          eyebrow="画册检索"
          title="没有找到匹配的角色"
          :description="searchQuery.trim() ? `未找到与“${searchQuery.trim()}”相关的角色。` : '当前作者筛选下没有匹配的角色。'"
        >
          <template #actions>
            <view class="empty-actions-stack">
              <view class="secondary-button" role="button" @tap="resetGalleryFilters">
                <text class="secondary-button-label">清空筛选条件</text>
              </view>
            </view>
          </template>
        </AppEmptyState>

        <AppEmptyState
          v-else
          eyebrow="角色画册"
          title="还没有收藏角色"
          description="创建或导入第一位角色，让故事从一张人物卡开始。"
        >
          <template #actions>
            <view class="empty-actions-stack">
              <AppPrimaryButton label="创建角色" block @tap="goToCreate" />
              <view class="secondary-button" @tap="goToImport">
                <text class="secondary-button-label">导入角色卡</text>
              </view>
            </view>
          </template>
        </AppEmptyState>

        <view
          v-if="personaStore.isLoadingCharacters && personaStore.characterList.length > 0"
          class="pagination-state"
        >
          <view class="pagination-spinner"></view>
          <text>正在翻开下一页…</text>
        </view>

        <view
          v-else-if="!personaStore.characterListHasMore && personaStore.characterList.length > CHARACTER_PAGE_SIZE"
          class="pagination-state pagination-end"
        >
          <view class="pagination-line"></view>
          <text>已经看到画册末页</text>
          <view class="pagination-line"></view>
        </view>
      </view>
    </scroll-view>

    <AppActionSheet
      :is-open="characterActionTarget !== null"
      :items="characterActionItems"
      :title="characterActionTarget?.name || '角色操作'"
      :is-android="isAndroid"
      @select="onCharacterActionSelect"
      @close="characterActionTarget = null"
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

    <TabBar activeTab="character" />
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { plainCardText } from "@/utils/characterCard";
import { onShow, onHide } from "@dcloudio/uni-app";
import { usePersonaStore, CHARACTER_PAGE_SIZE } from "@/store/personaStore";
import { useChatSettingsStore } from "@/store/chatSettingsStore";
import TabBar from "@/components/common/TabBar.vue";
import AvatarImage from "@/components/common/AvatarImage.vue";
import AppEmptyState from "@/components/common/AppEmptyState.vue";
import AppPageHeader from "@/components/common/AppPageHeader.vue";
import AppPrimaryButton from "@/components/common/AppPrimaryButton.vue";
import AppSoftGlow from "@/components/common/AppSoftGlow.vue";
import AppActionSheet, { type ActionSheetItem } from "@/components/common/AppActionSheet.vue";
import AppConfirmModal from "@/components/common/AppConfirmModal.vue";
import { useConfirmDialog } from "@/composables/useConfirmDialog";
import { getAvatarUrl } from "@/api/characters";
import type { CharacterSummary } from "@/api/characters";

const personaStore = usePersonaStore();
const chatSettingsStore = useChatSettingsStore();
const searchQuery = ref("");
const selectedCreator = ref("__all__");
const isMenuOpen = ref(false);
const characterActionTarget = ref<CharacterSummary | null>(null);
const { confirmState, confirm, handleConfirm, handleCancel, resetConfirm } = useConfirmDialog();

const characterActionItems: ReadonlyArray<ActionSheetItem> = [
  { key: "edit", label: "编辑人设", icon: "/static/icons/char_pencil.svg" },
  { key: "delete", label: "删除角色", icon: "/static/icons/drawer_trash.svg", danger: true },
];

let isAndroid = false;
// #ifdef APP-PLUS
isAndroid = uni.getSystemInfoSync().platform === "android";
// #endif

const toggleMenu = () => {
  isMenuOpen.value = !isMenuOpen.value;
};

const handleMenuAction = (action: "create" | "import") => {
  isMenuOpen.value = false;
  if (action === "create") {
    goToCreate();
  } else {
    goToImport();
  }
};

const creatorFilterOptions = computed(() => {
  const counts = new Map<string, number>();
  let hasUnnamed = false;
  for (const char of personaStore.characterList) {
    const creator = (char.creator || "").trim();
    if (creator) {
      counts.set(creator, (counts.get(creator) || 0) + 1);
    } else {
      hasUnnamed = true;
    }
  }
  if (counts.size === 0) return [];
  const topCreators = [...counts.entries()]
    .sort((a, b) => (b[1] - a[1]) || a[0].localeCompare(b[0], "zh-CN"))
    .slice(0, 8)
    .map(([creator]) => ({ value: creator, label: creator }));
  const options = [{ value: "__all__", label: "全部" }, ...topCreators];
  if (hasUnnamed) options.push({ value: "__unnamed__", label: "未署名" });
  return options;
});

const activeCreatorFilter = computed(() =>
  creatorFilterOptions.value.some((item) => item.value === selectedCreator.value)
    ? selectedCreator.value
    : "__all__"
);

const resetGalleryFilters = () => {
  searchQuery.value = "";
  selectedCreator.value = "__all__";
};

const filteredCharacters = computed(() => {
  const creatorFilter = activeCreatorFilter.value;
  const keyword = searchQuery.value.trim().toLowerCase();
  return personaStore.characterList.filter((char) => {
    const creator = (char.creator || "").trim();
    if (creatorFilter === "__unnamed__" && creator) return false;
    if (creatorFilter !== "__all__" && creatorFilter !== "__unnamed__" && creator !== creatorFilter) {
      return false;
    }
    if (!keyword) return true;
    const haystack = [
      char.name || "",
      char.creator || "",
      plainCardText(char.description || "")
    ]
      .join(" ")
      .toLowerCase();
    return haystack.includes(keyword);
  });
});

const isInitialLoading = computed(
  () =>
    personaStore.isLoadingCharacters &&
    personaStore.characterList.length === 0
);

const loadNextPage = async () => {
  await personaStore.loadMoreCharacters(CHARACTER_PAGE_SIZE);
};

onShow(() => {
  // #ifndef H5
  uni.hideTabBar({ animation: false });
  // #endif
  void personaStore.ensureCharactersLoaded(CHARACTER_PAGE_SIZE);
});

onHide(() => {
  isMenuOpen.value = false;
  characterActionTarget.value = null;
  resetConfirm();
});

const goToDetail = (char: CharacterSummary) => {
  uni.navigateTo({
    url: `/pages/character/detail?id=${char.id}`
  });
};

const goToCreate = () => {
  uni.navigateTo({
    url: "/pages/character/create"
  });
};

const goToImport = () => {
  uni.navigateTo({
    url: "/pages/character/create?import=1"
  });
};

const onCharacterLongPress = (char: CharacterSummary) => {
  try {
    uni.vibrateShort({ success: () => {} });
  } catch (_) {}
  characterActionTarget.value = char;
};

const onCharacterActionSelect = async (key: string) => {
  const char = characterActionTarget.value;
  characterActionTarget.value = null;
  if (!char) return;
  if (key === "edit") {
    uni.navigateTo({
      url: `/pages/character/create?id=${char.id}`
    });
    return;
  }
  if (key !== "delete") return;
  const confirmed = await confirm({
    title: "删除角色",
    content: `确定要删除“${char.name}”吗？此角色关联的所有会话故事及记忆都将无法找回。`,
    confirmText: "删除角色",
    tone: "danger",
  });
  if (!confirmed) return;
  try {
    uni.showLoading({ title: "正在删除..." });
    await personaStore.removeCharacterFromList(char.id);
    uni.hideLoading();
    uni.showToast({ title: "角色已删除", icon: "success" });
  } catch (e) {
    uni.hideLoading();
    uni.showToast({ title: "删除失败，请重试", icon: "none" });
    console.error("Failed to delete character", e);
  }
};
</script>

<style scoped>
.page-container {
  position: relative;
  display: flex;
  flex-direction: column;
  width: 100vw;
  height: 100%;
  background-color: var(--app-color-background, #f7f9f7);
  overflow: hidden;
}

/* ===== 角色画册 ===== */
.character-scroll {
  position: relative;
  z-index: 1;
  flex: 1;
  height: 0;
  min-height: 0;
}

.gallery-content {
  width: 100%;
  max-width: 1180px;
  margin: 0 auto;
  padding: 28rpx var(--app-page-gutter, 36rpx) 188rpx;
  box-sizing: border-box;
}

/* ===== 顶部操作与下拉菜单 ===== */
.plus-btn {
  position: relative;
  width: 72rpx;
  height: 72rpx;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  transition: transform var(--app-motion-normal, 240ms) cubic-bezier(0.16, 1, 0.3, 1);
}

.plus-btn::after {
  content: "";
  position: absolute;
  inset: -8rpx;
}

.plus-btn:active {
  transform: scale(0.94);
}

.plus-btn.is-active {
  transform: rotate(45deg);
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.22));
}

.plus-icon {
  width: 32rpx;
  height: 32rpx;
  filter: var(--app-icon-filter, none);
  transition: transform 0.25s cubic-bezier(0.16, 1, 0.3, 1);
}

.menu-backdrop {
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  height: 100dvh;
  z-index: 40;
}

.dropdown-menu {
  position: absolute;
  top: calc(var(--app-header-height, 112rpx) + env(safe-area-inset-top, 40rpx));
  right: 28rpx;
  width: 280rpx;
  background-color: var(--app-color-surface-translucent, rgba(255, 255, 255, 0.88));
  backdrop-filter: blur(20px);
  border-radius: var(--app-radius-md, 24rpx);
  box-shadow: var(--app-shadow-raised, 0 20rpx 52rpx rgba(45, 72, 62, 0.12));
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  z-index: 100;
  padding: 8rpx 0;
}

.is-android .dropdown-menu {
  backdrop-filter: none !important;
  background-color: var(--app-color-surface, #ffffff) !important;
}

.menu-item {
  display: flex;
  align-items: center;
  padding: 20rpx 28rpx;
  gap: 16rpx;
  transition: background-color 0.2s;
}

.menu-item:active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.menu-icon {
  width: 34rpx;
  height: 34rpx;
  filter: var(--app-icon-filter, none);
}

.menu-text {
  font-size: 26rpx;
  color: var(--app-color-text-primary, #26332e);
  font-weight: 500;
}

.menu-divider {
  height: 1px;
  background-color: var(--app-color-border, rgba(38, 51, 46, 0.08));
  margin: 0 20rpx;
}

.gallery-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 20rpx;
  margin-bottom: 18rpx;
}

.gallery-toolbar-left {
  display: flex;
  align-items: center;
  gap: 12rpx;
  min-width: 0;
}

.gallery-toolbar-label {
  font-size: 24rpx;
  font-weight: 600;
  color: var(--app-color-text-secondary, #64716b);
}

.gallery-toolbar-count {
  min-width: 36rpx;
  height: 36rpx;
  padding: 0 12rpx;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999rpx;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  color: var(--app-color-primary-strong, #4f8e7c);
  font-size: 20rpx;
  font-weight: 700;
}

.gallery-import-pill {
  min-height: 64rpx;
  padding: 10rpx 22rpx;
  display: flex;
  align-items: center;
  border-radius: 999rpx;
  background-color: rgba(112, 174, 155, 0.14);
  border: 1px solid rgba(112, 174, 155, 0.24);
  transition: background-color var(--app-motion-fast, 160ms) ease, transform var(--app-motion-fast, 160ms) ease;
}

.gallery-import-pill:active {
  background-color: rgba(112, 174, 155, 0.24);
  transform: scale(0.97);
}

.plus-btn:focus-visible,
.gallery-search-clear:focus-visible {
  outline: 3rpx solid var(--app-focus-ring, rgba(66, 122, 106, 0.3));
  outline-offset: 3rpx;
}

.gallery-import-pill-text {
  font-size: 23rpx;
  font-weight: 600;
  color: var(--app-color-primary-strong, #4f8e7c);
}

.gallery-search-box {
  position: relative;
  display: flex;
  align-items: center;
  margin-bottom: 20rpx;
}

.creator-filter-scroll {
  width: 100%;
  margin-bottom: 22rpx;
  white-space: nowrap;
}

.creator-filter-row {
  display: inline-flex;
  align-items: center;
  gap: 12rpx;
  padding: 2rpx 0;
}

.creator-filter-pill {
  flex-shrink: 0;
  min-height: 52rpx;
  padding: 0 22rpx;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background-color: var(--app-color-surface-soft, rgba(255, 255, 255, 0.78));
  transition: background-color var(--app-motion-fast, 160ms) ease, border-color var(--app-motion-fast, 160ms) ease, transform var(--app-motion-fast, 160ms) ease;
}

.creator-filter-pill:active {
  transform: scale(0.96);
}

.creator-filter-pill.is-active {
  border-color: var(--app-color-primary, #70ae9b);
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.creator-filter-text {
  font-size: 22rpx;
  font-weight: 560;
  color: var(--app-color-text-secondary, #64716b);
}

.creator-filter-pill.is-active .creator-filter-text {
  color: var(--app-color-primary-strong, #427a6a);
  font-weight: 660;
}

.gallery-search-input {
  width: 100%;
  height: 76rpx;
  padding: 0 68rpx 0 26rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  border-radius: 22rpx;
  background-color: var(--app-color-surface-soft, rgba(255, 255, 255, 0.86));
  color: var(--app-color-text-primary, #26332e);
  font-size: 25rpx;
  box-shadow: var(--app-shadow-soft, 0 6rpx 18rpx rgba(45, 72, 62, 0.04));
  box-sizing: border-box;
}

.gallery-search-placeholder {
  color: var(--app-color-text-muted, #89958f);
}

.gallery-search-clear {
  position: absolute;
  right: 18rpx;
  width: 44rpx;
  height: 44rpx;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--app-color-surface-muted, rgba(38, 51, 46, 0.07));
  color: var(--app-color-text-secondary, #64716b);
  font-size: 26rpx;
  line-height: 1;
}

.character-grid,
.gallery-skeleton {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 24rpx 22rpx;
}

.character-card {
  position: relative;
  display: flex;
  height: 438rpx;
  overflow: hidden;
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  border-radius: 34rpx;
  background-color: var(--app-color-surface-muted, #eff4f1);
  box-shadow: var(--app-shadow-soft, 0 12rpx 36rpx rgba(45, 72, 62, 0.08));
  transform: translateZ(0);
  transition:
    transform var(--app-motion-fast, 160ms) ease,
    box-shadow var(--app-motion-fast, 160ms) ease;
}

.character-card:active {
  box-shadow: 0 8rpx 24rpx rgba(20, 34, 28, 0.18);
  transform: scale(0.978);
}

.character-card:focus-visible {
  outline: 4rpx solid var(--app-focus-ring, rgba(66, 122, 106, 0.36));
  outline-offset: 4rpx;
}

.character-art {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  background-color: var(--app-color-surface-muted, #eff4f1);
  transition: transform 360ms cubic-bezier(0.16, 1, 0.3, 1);
}

.card-content-gradient {
  position: absolute;
  inset: 0;
  background: linear-gradient(
    180deg,
    rgba(15, 27, 24, 0.04) 36%,
    rgba(15, 27, 24, 0.46) 68%,
    rgba(15, 27, 24, 0.90) 100%
  );
  pointer-events: none;
}

.card-copy {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 2;
  display: flex;
  min-width: 0;
  padding: 56rpx 24rpx 24rpx;
  flex-direction: column;
}

.card-label {
  position: absolute;
  top: 18rpx;
  right: 18rpx;
  z-index: 2;
  display: inline-flex;
  max-width: calc(100% - 36rpx);
  height: 38rpx;
  padding: 0 14rpx;
  align-items: center;
  gap: 8rpx;
  border: 1px solid rgba(255, 255, 255, 0.18);
  border-radius: var(--app-radius-pill, 999rpx);
  background-color: rgba(15, 27, 24, 0.56);
  color: #edf5f1;
  font-size: 19rpx;
  font-weight: 600;
  backdrop-filter: blur(10px);
}

.card-label-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-label-dot {
  width: 8rpx;
  height: 8rpx;
  border-radius: 50%;
  flex-shrink: 0;
  background-color: var(--app-color-primary, #70ae9b);
}

.character-name {
  overflow: hidden;
  color: #ffffff;
  font-family: var(--app-font-serif, Georgia, serif);
  font-size: 32rpx;
  font-weight: 700;
  letter-spacing: 0.2rpx;
  text-shadow: 0 2rpx 10rpx rgba(0, 0, 0, 0.3);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.character-description {
  display: -webkit-box;
  min-height: 62rpx;
  margin-top: 6rpx;
  overflow: hidden;
  color: rgba(231, 239, 233, 0.84);
  font-size: 22rpx;
  line-height: 1.42;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

/* ===== 空状态 ===== */
.empty-actions-stack {
  display: flex;
  width: 100%;
  max-width: 440rpx;
  flex-direction: column;
  gap: 16rpx;
}

.secondary-button {
  display: flex;
  width: 100%;
  height: var(--app-control-height, 88rpx);
  align-items: center;
  justify-content: center;
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  border-radius: var(--app-radius-pill, 999rpx);
  background-color: var(--app-color-surface-soft, rgba(255, 255, 255, 0.78));
}

.secondary-button-label {
  color: var(--app-color-primary-strong, #4f8e7c);
  font-size: var(--app-font-size-body, 28rpx);
  font-weight: 650;
}

/* ===== 加载与分页 ===== */
.skeleton-card {
  height: 438rpx;
  border-radius: 34rpx;
  background: linear-gradient(
    105deg,
    var(--app-color-skeleton-base, rgba(255, 255, 255, 0.56)) 12%,
    var(--app-color-skeleton-shine, rgba(255, 255, 255, 0.98)) 34%,
    var(--app-color-skeleton-base, rgba(255, 255, 255, 0.56)) 58%
  );
  background-size: 220% 100%;
  animation: skeleton-shimmer 1.4s ease-in-out infinite;
}

.pagination-state {
  display: flex;
  height: 112rpx;
  align-items: center;
  justify-content: center;
  gap: 14rpx;
  color: var(--app-color-text-secondary, #7c8983);
  font-size: var(--app-font-size-caption, 22rpx);
}

.pagination-spinner {
  width: 24rpx;
  height: 24rpx;
  border: 3rpx solid var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  border-top-color: var(--app-color-primary, #70ae9b);
  border-radius: 50%;
  animation: pagination-spin 800ms linear infinite;
}

.pagination-end {
  color: var(--app-color-text-muted, #a4aea9);
}

.pagination-line {
  width: 56rpx;
  height: 1px;
  background-color: var(--app-color-border, rgba(38, 51, 46, 0.08));
}

@keyframes skeleton-shimmer {
  from {
    background-position: 100% 0;
  }
  to {
    background-position: -120% 0;
  }
}

@keyframes pagination-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (hover: hover) {
  .character-card:hover {
    transform: translateY(-4px);
    box-shadow: 0 18px 38px rgba(45, 72, 62, 0.12);
  }

  .character-card:hover .character-art {
    transform: scale(1.035);
  }
}

@media screen and (min-width: 720px) {
  .character-grid,
  .gallery-skeleton {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 24px 20px;
  }

  .character-card,
  .skeleton-card {
    height: 300px;
    border-radius: 22px;
  }
}

@media screen and (min-width: 1040px) {
  .character-grid,
  .gallery-skeleton {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 24px 22px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .character-card,
  .character-art,
  .creator-filter-pill,
  .plus-btn {
    transition: none;
  }

  .skeleton-card,
  .pagination-spinner {
    animation: none;
  }
}
</style>
