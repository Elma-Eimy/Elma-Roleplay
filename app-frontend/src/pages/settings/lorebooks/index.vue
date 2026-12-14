<template>
  <view class="page-container app-motion-enter" :class="[`app-theme-${chatSettingsStore.readingPrefs.colorTheme || 'system'}`, { 'is-android': isAndroid }]">
    <!-- 导航栏 -->
    <view class="nav-bar">
      <view class="back-btn" @tap="goBack">
        <image class="back-icon" src="/static/icons/header_back.svg" mode="aspectFit" />
      </view>
      <text class="nav-title">独立世界书库</text>
      <view class="placeholder-btn"></view>
    </view>

    <!-- 滚动区域 -->
    <scroll-view scroll-y class="scroll-container">
      <view class="content-panel">
        
        <!-- 导入入口 -->
        <view class="import-card" @tap="triggerFileInput">
          <view class="import-icon-container">
            <image class="import-icon" src="/static/icons/modal_book_gray.svg" mode="aspectFit" />
            <view class="import-plus-badge"><text class="import-plus-text">+</text></view>
          </view>
          <view class="import-info">
            <text class="import-title">导入世界书</text>
            <text class="import-desc">支持导入 SillyTavern (.json) 格式的世界设定集</text>
          </view>
        </view>


        <!-- 列表标题 -->
        <view class="section-header">
          <text class="section-title">已导入设定集 ({{ lorebooks.length }})</text>
        </view>

        <!-- 世界书列表 -->
        <AppStatusState
          v-if="isLoading"
          kind="loading"
          title="正在整理世界书库"
          description="读取已导入的世界设定集。"
        />

        <AppStatusState
          v-else-if="loadError"
          kind="error"
          title="世界书库加载失败"
          description="请检查连接后重试，已导入的设定不会丢失。"
          action-label="重新加载"
          @action="loadLorebooks"
        />

        <view class="lorebooks-list" v-else-if="lorebooks.length > 0">
          <view 
            class="lorebook-item"
            v-for="lb in lorebooks"
            :key="lb.id"
            @tap="editLorebook(lb.id)"
            @longpress="onLongPress(lb)"
            @contextmenu.prevent="onLongPress(lb)"
          >
            <view class="item-header">
              <view class="title-row">
                <image class="book-icon" src="/static/icons/modal_book_gray.svg" mode="aspectFit" />
                <text class="book-name">{{ lb.name }}</text>
              </view>
              <text class="badge">{{ lb.entries_count }} 条词条</text>
            </view>
            
            <text class="item-desc">{{ lb.description || '暂无描述设定。' }}</text>
            
            <view class="item-footer">
              <text class="meta-text" v-if="lb.scan_depth">深度: {{ lb.scan_depth }}</text>
              <text class="meta-text" v-if="lb.token_budget">预算: {{ lb.token_budget }}</text>
              <view class="delete-action-btn" @tap.stop="confirmDelete(lb)">
                <image class="delete-icon" src="/static/icons/drawer_trash.svg" mode="aspectFit" />
                <text class="delete-btn-text">删除</text>
              </view>
            </view>
          </view>
        </view>

        <!-- 空状态 -->
        <AppStatusState
          v-else
          kind="empty"
          title="书库中暂无独立世界书"
          description="点击上方导入卡片，添加第一本世界设定集。"
        />
        
      </view>
    </scroll-view>
    <AppActionSheet
      :is-open="actionTarget !== null"
      :items="lorebookActionItems"
      :title="actionTarget?.name || '世界书操作'"
      :is-android="isAndroid"
      @select="onActionSelect"
      @close="actionTarget = null"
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
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { onShow, onHide } from "@dcloudio/uni-app";
import { getLorebooks, deleteLorebook, importLorebook } from "@/api/lorebooks";
import type { LorebookSummary } from "@/api/lorebooks";
import { useChatSettingsStore } from "@/store/chatSettingsStore";
import AppStatusState from "@/components/common/AppStatusState.vue";
import AppActionSheet, { type ActionSheetItem } from "@/components/common/AppActionSheet.vue";
import AppConfirmModal from "@/components/common/AppConfirmModal.vue";
import { useConfirmDialog } from "@/composables/useConfirmDialog";

const chatSettingsStore = useChatSettingsStore();
const lorebooks = ref<LorebookSummary[]>([]);
const isLoading = ref(true);
const loadError = ref(false);
const actionTarget = ref<LorebookSummary | null>(null);
const { confirmState, confirm, handleConfirm, handleCancel, resetConfirm } = useConfirmDialog();
const lorebookActionItems: ReadonlyArray<ActionSheetItem> = [
  { key: "edit", label: "编辑条目", icon: "/static/icons/char_pencil.svg" },
  { key: "delete", label: "删除设定集", icon: "/static/icons/drawer_trash.svg", danger: true },
];

let isAndroid = false;
// #ifdef APP-PLUS
isAndroid = uni.getSystemInfoSync().platform === 'android';
// #endif

const loadLorebooks = async () => {
  isLoading.value = true;
  loadError.value = false;
  try {
    const res = await getLorebooks();
    lorebooks.value = res.lorebooks;
  } catch (e) {
    loadError.value = true;
    console.error("Failed to load lorebooks", e);
  } finally {
    isLoading.value = false;
  }
};

onShow(() => {
  loadLorebooks();
});

onHide(() => {
  actionTarget.value = null;
  resetConfirm();
});

const goBack = () => {
  uni.navigateBack();
};

const editLorebook = (id: number) => {
  uni.navigateTo({
    url: `/pages/settings/lorebooks/edit?id=${id}`
  });
};

const triggerFileInput = () => {
  // #ifdef H5
  const input = document.createElement("input");
  input.type = "file";
  input.accept = ".json";
  input.onchange = async (event: Event) => {
    const target = event.target as HTMLInputElement;
    const file = target.files?.[0];
    if (!file) return;

    uni.showLoading({ title: "正在导入世界书..." });
    try {
      const importRes = await importLorebook(file);
      uni.showToast({ title: `导入成功: ${importRes.name}`, icon: "success" });
      loadLorebooks();
    } catch (err: unknown) {
      console.error("Failed to import lorebook", err);
      const errMessage = err instanceof Error ? err.message : "导入失败，请检查文件格式";
      uni.showToast({ title: errMessage || "导入失败，请检查文件格式", icon: "none" });
    } finally {
      uni.hideLoading();
    }
  };
  input.click();
  return;
  // #endif

  // 非 H5 网页平台降级使用 uni.chooseFile
  handleImport();
};

const submitImportedLorebook = async (fileObj: File | string) => {
  uni.showLoading({ title: "正在导入世界书..." });
  try {
    const importRes = await importLorebook(fileObj);
    uni.showToast({ title: `导入成功: ${importRes.name}`, icon: "success" });
    loadLorebooks();
  } catch (e: unknown) {
    console.error("Failed to import lorebook", e);
    const errMessage = e instanceof Error ? e.message : "导入失败，请检查文件格式";
    uni.showToast({ title: errMessage || "导入失败，请检查文件格式", icon: "none" });
  } finally {
    uni.hideLoading();
  }
};

const handleImport = () => {
  // #ifdef APP-PLUS
  uni.showToast({ title: "请选择包含世界书配置的 JSON 文件", icon: "none" });
  // #endif

  // #ifdef MP-WEIXIN
  uni.chooseMessageFile({
    count: 1,
    type: "file",
    extension: ["json"],
    success: (res) => {
      const firstPath = res.tempFiles?.[0]?.path;
      if (firstPath) {
        submitImportedLorebook(firstPath);
      }
    },
    fail: (err) => {
      console.log("取消文件选择", err);
    },
  });
  // #endif

  // #ifndef MP-WEIXIN
  uni.chooseFile({
    count: 1,
    type: "all",
    extension: [".json"],
    success: (res) => {
      const tempFiles = res.tempFiles as Array<File | { file?: File; path?: string }> | undefined;
      const firstTemp = tempFiles?.[0];
      const fileObj = (firstTemp && "file" in firstTemp && firstTemp.file) || firstTemp || res.tempFilePaths[0];
      submitImportedLorebook(fileObj as File | string);
    },
    fail: (err) => {
      console.log("取消文件选择", err);
    },
  });
  // #endif
};

const confirmDelete = async (lb: LorebookSummary) => {
  const confirmed = await confirm({
    title: "删除世界书",
    content: `确定要删除《${lb.name}》吗？删除后，已关联该世界书的角色将不再检索其中的设定条目。`,
    confirmText: "删除世界书",
    tone: "danger",
  });
  if (!confirmed) return;
  try {
    uni.showLoading({ title: "正在删除..." });
    await deleteLorebook(lb.id);
    uni.showToast({ title: "已成功删除", icon: "success" });
    loadLorebooks();
  } catch (e) {
    console.error("Failed to delete lorebook", e);
    uni.showToast({ title: "删除失败", icon: "none" });
  } finally {
    uni.hideLoading();
  }
};

const onLongPress = (lb: LorebookSummary) => {
  try {
    uni.vibrateShort({ success: () => {} });
  } catch (_) {}
  actionTarget.value = lb;
};

const onActionSelect = (key: string) => {
  const target = actionTarget.value;
  actionTarget.value = null;
  if (!target) return;
  if (key === "edit") {
    editLorebook(target.id);
  } else if (key === "delete") {
    void confirmDelete(target);
  }
};
</script>

<style scoped>
.page-container {
  display: flex;
  flex-direction: column;
  width: 100vw;
  height: 100vh;
  min-height: 100vh;
  background-color: var(--app-color-background, #f7f9f7);
  overflow: hidden;
}

/* ===== 导航栏 ===== */
.nav-bar {
  position: relative;
  padding-top: env(safe-area-inset-top, 40rpx);
  height: calc(env(safe-area-inset-top, 40rpx) + 110rpx);
  padding-left: 36rpx;
  padding-right: 36rpx;
  display: flex;
  justify-content: space-between;
  align-items: center;
  background-color: var(--app-color-surface-translucent, rgba(255, 255, 255, 0.88));
  backdrop-filter: blur(20px);
  border-bottom: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  z-index: 50;
  flex-shrink: 0;
}

.back-btn {
  width: 60rpx;
  height: 60rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background-color: rgba(112, 174, 155, 0.08);
  transition: background-color 0.2s;
}

.back-btn:active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.back-icon {
  width: 34rpx;
  height: 34rpx;
  filter: var(--app-icon-filter, none);
}

.nav-title {
  font-size: 34rpx;
  font-weight: 600;
  color: var(--app-color-text-primary, #26332e);
  letter-spacing: -0.5px;
}

.placeholder-btn {
  width: 60rpx;
  height: 60rpx;
}

/* ===== 滚动容器 ===== */
.scroll-container {
  flex: 1;
  height: 0;
  overflow: hidden;
}

.content-panel {
  padding: 30rpx 36rpx 100rpx 36rpx;
  max-width: 900px;
  margin: 0 auto;
  box-sizing: border-box;
}

/* ===== 导入卡片 ===== */
.import-card {
  display: flex;
  align-items: center;
  padding: 36rpx;
  background-color: var(--app-color-surface, #ffffff);
  border: 1px dashed rgba(112, 174, 155, 0.42);
  border-radius: 24rpx;
  gap: 28rpx;
  transition: all 0.2s ease;
  margin-bottom: 40rpx;
  box-shadow: var(--app-shadow-soft, 0 12rpx 36rpx rgba(45, 72, 62, 0.06));
}

.import-card:active {
  background-color: rgba(112, 174, 155, 0.05);
  transform: scale(0.99);
}

.import-icon-container {
  position: relative;
  width: 88rpx;
  height: 88rpx;
  border-radius: 20rpx;
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.import-icon {
  width: 44rpx;
  height: 44rpx;
  filter: var(--app-icon-filter, none);
}

.import-plus-badge {
  position: absolute;
  right: 8rpx;
  bottom: 8rpx;
  width: 28rpx;
  height: 28rpx;
  border-radius: 50%;
  background-color: var(--app-color-primary, #70ae9b);
  border: 2rpx solid var(--app-color-surface, #ffffff);
  display: flex;
  align-items: center;
  justify-content: center;
}

.import-plus-text {
  color: #ffffff;
  font-size: 20rpx;
  font-weight: 700;
  line-height: 1;
}

.import-info {
  display: flex;
  flex-direction: column;
  gap: 4rpx;
}

.import-title {
  font-size: 30rpx;
  font-weight: 600;
  color: var(--app-color-text-primary, #26332e);
}

.import-desc {
  font-size: 24rpx;
  color: var(--app-color-text-secondary, #64716b);
  line-height: 1.3;
}

/* ===== 部分标题 ===== */
.section-header {
  margin-bottom: 20rpx;
}

.section-title {
  font-size: 26rpx;
  font-weight: 600;
  color: var(--app-color-text-muted, #89958f);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

/* ===== 列表卡片 ===== */
.lorebooks-list {
  display: flex;
  flex-direction: column;
  gap: 24rpx;
}

.lorebook-item {
  background-color: var(--app-color-surface, #ffffff);
  border-radius: 24rpx;
  padding: 36rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  box-shadow: var(--app-shadow-soft, 0 12rpx 36rpx rgba(45, 72, 62, 0.06));
  display: flex;
  flex-direction: column;
  gap: 16rpx;
  transition: all 0.2s ease;
}

.lorebook-item:active {
  transform: translateY(-2rpx);
  box-shadow: 0 16rpx 40rpx rgba(45, 72, 62, 0.09);
}

.item-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.title-row {
  display: flex;
  align-items: center;
  gap: 16rpx;
  min-width: 0;
  flex: 1;
}

.book-icon {
  width: 38rpx;
  height: 38rpx;
  flex-shrink: 0;
  filter: var(--app-icon-filter, none);
}

.book-name {
  font-size: 30rpx;
  font-weight: 600;
  color: var(--app-color-text-primary, #26332e);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.badge {
  font-size: 22rpx;
  font-weight: 600;
  color: var(--app-color-primary-strong, #4f8e7c);
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
  padding: 6rpx 16rpx;
  border-radius: 30rpx;
  flex-shrink: 0;
}

.item-desc {
  font-size: 26rpx;
  color: var(--app-color-text-secondary, #64716b);
  line-height: 1.4;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  text-overflow: ellipsis;
}

.item-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 10rpx;
  padding-top: 20rpx;
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
}

.meta-text {
  font-size: 22rpx;
  color: var(--app-color-text-secondary, #64716b);
  background-color: var(--app-color-background, #f7f9f7);
  padding: 4rpx 12rpx;
  border-radius: 8rpx;
  margin-right: 12rpx;
}

.delete-action-btn {
  display: flex;
  align-items: center;
  gap: 8rpx;
  padding: 10rpx 18rpx;
  border-radius: 12rpx;
  background-color: rgba(217, 101, 93, 0.07);
  transition: background-color 0.2s;
}

.delete-action-btn:active {
  background-color: rgba(217, 101, 93, 0.15);
}

.delete-icon {
  width: 28rpx;
  height: 28rpx;
}

.delete-btn-text {
  font-size: 22rpx;
  font-weight: 600;
  color: var(--app-color-danger, #d9655d);
}

/* Android Performance Fallbacks */
.is-android .nav-bar {
  backdrop-filter: none !important;
  background-color: var(--app-color-surface, #ffffff) !important;
}
</style>
