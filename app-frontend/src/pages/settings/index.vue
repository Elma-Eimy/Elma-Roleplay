<template>
  <view class="page-container app-motion-enter" :class="`app-theme-${chatSettingsStore.readingPrefs.colorTheme || 'system'}`">
    <AppSoftGlow />
    <AppPageHeader
      title="设置"
      eyebrow="PREFERENCES"
      compact
    >
      <template #action>
        <view
          class="header-status-btn"
          role="button"
          :aria-label="connectionSummaryText"
          tabindex="0"
          @tap="activeSection = 'connection'"
          @keydown.enter.prevent="activeSection = 'connection'"
          @keydown.space.prevent="activeSection = 'connection'"
        >
          <view class="header-status-dot" :class="`is-${statusDotTone}`"></view>
        </view>
      </template>
    </AppPageHeader>

    <view class="settings-workbench">
      <!-- 移动端极简下划线导航（< 900px，一屏五等分） -->
      <view class="mobile-editorial-nav">
        <view
          v-for="item in navItems"
          :key="item.key"
          class="editorial-tab"
          :class="{ 'is-active': activeSection === item.key }"
          role="button"
          :aria-label="item.label"
          :aria-current="activeSection === item.key ? 'page' : undefined"
          tabindex="0"
          @tap="activeSection = item.key"
          @keydown.enter.prevent="activeSection = item.key"
          @keydown.space.prevent="activeSection = item.key"
        >
          <view class="editorial-tab-inner">
            <text class="editorial-tab-label">{{ item.shortLabel }}</text>
            <text v-if="item.dirtyCount > 0" class="editorial-tab-badge">{{ item.dirtyCount }}</text>
          </view>
          <view class="editorial-tab-indicator"></view>
        </view>
      </view>

      <!-- 主工作区：移动端上下结构，宽屏左右双栏 -->
      <view class="workbench-body">
        <!-- 桌面端左侧导航栏（>= 900px） -->
        <view class="desktop-sidebar">
          <view
            v-for="item in navItems"
            :key="item.key"
            class="sidebar-item"
            :class="{ 'is-active': activeSection === item.key }"
            role="button"
            :aria-label="item.label"
            :aria-current="activeSection === item.key ? 'page' : undefined"
            tabindex="0"
            @tap="activeSection = item.key"
            @keydown.enter.prevent="activeSection = item.key"
            @keydown.space.prevent="activeSection = item.key"
          >
            <view class="sidebar-item-top">
              <view class="sidebar-item-title-wrap">
                <image class="sidebar-icon" :src="item.icon" mode="aspectFit" />
                <text class="sidebar-title">{{ item.label }}</text>
              </view>
              <text v-if="item.dirtyCount > 0" class="nav-dirty-badge">{{ item.dirtyCount }}</text>
            </view>
            <text class="sidebar-summary">{{ item.summary }}</text>
          </view>
        </view>

        <!-- 右侧/主内容独立滚动区 -->
        <scroll-view scroll-y class="workspace-scroll">
          <view class="workspace-inner" :class="{ 'has-dirty-bar': showDirtyBar }">
            <!-- 首次加载或未拉取成功时在后端依赖分区给出清晰状态引导 -->
            <template v-if="isBackendSection && !isMock && !hasLoadedOnce">
              <AppStatusState
                v-if="isLoadingSettings"
                kind="loading"
                title="正在加载服务器引擎配置"
                description="同步模型目录、生成参数与记忆检索配置。"
              />
              <view v-else-if="connectionState === 'error'" class="error-state-wrap">
                <AppStatusState
                  kind="error"
                  title="无法读取服务器引擎配置"
                  :description="connectionError || '请检查服务器连接地址与访问密钥后重试。'"
                  action-label="重新连接"
                  @action="retryLoadSettings"
                />
                <view
                  class="error-secondary-btn"
                  role="button"
                  aria-label="检查连接设置"
                  tabindex="0"
                  @tap="activeSection = 'connection'"
                  @keydown.enter.prevent="activeSection = 'connection'"
                  @keydown.space.prevent="activeSection = 'connection'"
                >
                  检查连接与密钥设置
                </view>
              </view>
            </template>

            <!-- 分区内容：外层包 view 控制显隐以兼容各端自定义组件 -->
            <template v-else>
              <view v-show="activeSection === 'models'" class="section-pane">
                <ModelConfiguration
                  :settings="draftSettings"
                  :dirty-keys="dirtyKeySet"
                  @change="patchDraftSettings"
                />
              </view>

              <view v-show="activeSection === 'generation'" class="section-pane">
                <GenerationParamsPanel
                  :settings="draftSettings"
                  :dirty-keys="dirtyKeySet"
                  @change="patchDraftSettings"
                  @reset-section="resetDraftSection('generation')"
                />
              </view>

              <view v-show="activeSection === 'memory'" class="section-pane">
                <MemoryWorldPanel
                  :settings="draftSettings"
                  :dirty-keys="dirtyKeySet"
                  @change="patchDraftSettings"
                  @reset-section="resetDraftSection('memory')"
                  @open-lorebooks="goToLorebooks"
                />
              </view>

              <view v-show="activeSection === 'appearance'" class="section-pane">
                <AppearancePanel />
              </view>

              <view v-show="activeSection === 'connection'" class="section-pane">
                <ConnectionPanel
                  :is-mock="isMock"
                  :is-offline="isOffline"
                  :connection-state="connectionState"
                  :connection-error="connectionError"
                  :base-url="currentBaseUrl"
                  :api-key-configured="apiKeyConfigured"
                  :last-synced-at="lastSyncedAt"
                  @test-connection="retryLoadSettings"
                  @refresh-network="refreshNetworkStatus"
                  @open-url-modal="openUrlModal"
                  @open-key-modal="openKeyModal"
                  @reset-mock-db="handleResetDatabase"
                />
              </view>
            </template>
          </view>
        </scroll-view>
      </view>
    </view>

    <!-- 未保存浮动保存栏 -->
    <view v-if="showDirtyBar" class="dirty-bar-container">
      <view class="dirty-bar">
        <view class="dirty-bar-copy">
          <view class="dirty-bar-dot"></view>
          <text class="dirty-bar-text">有 {{ dirtyKeys.length }} 项配置未保存</text>
        </view>
        <view class="dirty-bar-actions">
          <view
            class="dirty-btn discard"
            role="button"
            aria-label="放弃未保存更改"
            tabindex="0"
            @tap="!isSavingSettings && discardDraftSettings()"
            @keydown.enter.prevent="!isSavingSettings && discardDraftSettings()"
            @keydown.space.prevent="!isSavingSettings && discardDraftSettings()"
          >
            放弃
          </view>
          <view
            class="dirty-btn save"
            :class="{ 'is-busy': isSavingSettings }"
            role="button"
            aria-label="保存生效"
            tabindex="0"
            @tap="!isSavingSettings && saveDraftSettings()"
            @keydown.enter.prevent="!isSavingSettings && saveDraftSettings()"
            @keydown.space.prevent="!isSavingSettings && saveDraftSettings()"
          >
            {{ isSavingSettings ? "保存中…" : "保存生效" }}
          </view>
        </view>
      </view>
    </view>

    <!-- API 密钥配置模态框 -->
    <ApiKeyModal
      :isOpen="isKeyModalOpen"
      :value="apiKeyInput"
      @close="closeKeyModal"
      @save="saveApiKey"
    />

    <!-- API 连接地址配置模态框 -->
    <ServerUrlModal
      :isOpen="isUrlModalOpen"
      :value="currentBaseUrl"
      @close="closeUrlModal"
      @save="saveBaseUrl"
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
    <TabBar activeTab="settings" />
  </view>
</template>

<script setup lang="ts">
import { ref, computed, onUnmounted } from "vue";
import { onShow, onHide } from "@dcloudio/uni-app";
import TabBar from "@/components/common/TabBar.vue";
import AppPageHeader from "@/components/common/AppPageHeader.vue";
import AppSoftGlow from "@/components/common/AppSoftGlow.vue";
import AppStatusState from "@/components/common/AppStatusState.vue";
import AppConfirmModal from "@/components/common/AppConfirmModal.vue";
import { useConfirmDialog } from "@/composables/useConfirmDialog";
import { USE_MOCK, getSavedBaseUrl, setSavedBaseUrl, setSavedApiKey } from "@/api/config";
import { getSettings, updateSettings, DEFAULT_SETTINGS, type AppSettings } from "@/api/settings";
import { useChatSettingsStore } from "@/store/chatSettingsStore";
import {
  COLOR_THEME_OPTIONS,
  FONT_FAMILY_OPTIONS,
} from "@/utils/chatDisplay";
import { effectiveGeneration } from "@/utils/generation";
import { EMPTY_GENERATION } from "@/types/generation";
import {
  buildSettingsPatch,
  cloneAppSettings,
  countDirtyBySection,
  diffEngineSettings,
  resetSectionDefaults,
  type SettingsSection,
} from "@/utils/settingsDraft";

import ModelConfiguration from "./ModelConfiguration.vue";
import GenerationParamsPanel from "./GenerationParamsPanel.vue";
import MemoryWorldPanel from "./MemoryWorldPanel.vue";
import AppearancePanel from "./AppearancePanel.vue";
import ConnectionPanel from "./ConnectionPanel.vue";
import ApiKeyModal from "./ApiKeyModal.vue";
import ServerUrlModal from "./ServerUrlModal.vue";

const chatSettingsStore = useChatSettingsStore();
const { confirmState, confirm, handleConfirm, handleCancel, resetConfirm } = useConfirmDialog();
let isAndroid = false;
// #ifdef APP-PLUS
isAndroid = uni.getSystemInfoSync().platform === "android";
// #endif
const isMock = ref(USE_MOCK);
const activeSection = ref<SettingsSection>("models");

const isLoadingSettings = ref(false);
const isSavingSettings = ref(false);
const hasLoadedOnce = ref(false);
const connectionState = ref<"idle" | "checking" | "connected" | "error">("idle");
const connectionError = ref("");
const lastSyncedAt = ref("");
const isOffline = ref(false);
let loadVersion = 0;

const savedSettings = ref<AppSettings>(cloneAppSettings(DEFAULT_SETTINGS));
const draftSettings = ref<AppSettings>(cloneAppSettings(DEFAULT_SETTINGS));

const dirtyKeys = computed(() => diffEngineSettings(savedSettings.value, draftSettings.value));
const dirtyKeySet = computed(() => new Set<string>(dirtyKeys.value as string[]));
const dirtyCounts = computed(() => countDirtyBySection(dirtyKeys.value));
const showDirtyBar = computed(() => !isMock.value && dirtyKeys.value.length > 0);

const isBackendSection = computed(
  () =>
    activeSection.value === "models" ||
    activeSection.value === "generation" ||
    activeSection.value === "memory",
);

const effectiveDefaultModel = computed(() =>
  effectiveGeneration(draftSettings.value, EMPTY_GENERATION),
);

const defaultModelSummary = computed(() => {
  if (!isMock.value && !hasLoadedOnce.value && connectionState.value === "checking") {
    return "模型加载中…";
  }
  const model = effectiveDefaultModel.value;
  if (!model.id) return "未选择默认模型";
  return `${model.label} · ${model.thinking ? "思考开启" : "思考关闭"}`;
});

const appearanceSummary = computed(() => {
  const prefs = chatSettingsStore.readingPrefs;
  const themeLabel = COLOR_THEME_OPTIONS.find((i) => i.value === prefs.colorTheme)?.label || "跟随系统";
  const familyLabel = FONT_FAMILY_OPTIONS.find((i) => i.value === prefs.fontFamily)?.label || "无衬线";
  return `${themeLabel} · ${familyLabel}`;
});

const statusDotTone = computed(() => {
  if (isMock.value) return "mock";
  if (connectionState.value === "connected") return "ready";
  if (connectionState.value === "error") return "error";
  if (connectionState.value === "checking") return "checking";
  return "idle";
});

const connectionSummaryText = computed(() => {
  if (isMock.value) return "Mock 本地模式";
  if (connectionState.value === "connected") return "API 已连接";
  if (connectionState.value === "checking") return "正在检测连接…";
  if (connectionState.value === "error") return "连接失败 · 点击排查";
  return "API 模式 · 待检测";
});

const navItems = computed(() => [
  {
    key: "models" as SettingsSection,
    label: "模型配置",
    shortLabel: "模型",
    icon: "/static/icons/settings_database.svg",
    summary: defaultModelSummary.value,
    dirtyCount: dirtyCounts.value.models,
  },
  {
    key: "generation" as SettingsSection,
    label: "生成与采样",
    shortLabel: "生成",
    icon: "/static/icons/settings_sliders.svg",
    summary: `温度 ${draftSettings.value.temperature.toFixed(1)} · 上下文 ${draftSettings.value.context_history_limit}`,
    dirtyCount: dirtyCounts.value.generation,
  },
  {
    key: "memory" as SettingsSection,
    label: "记忆与世界",
    shortLabel: "记忆",
    icon: "/static/icons/modal_book_gray.svg",
    summary: `召回 ${draftSettings.value.retrieval_top_k} 条 · 预算 ${draftSettings.value.lorebook_token_budget}`,
    dirtyCount: dirtyCounts.value.memory,
  },
  {
    key: "appearance" as SettingsSection,
    label: "外观与阅读",
    shortLabel: "外观",
    icon: "/static/icons/settings_font.svg",
    summary: appearanceSummary.value,
    dirtyCount: 0,
  },
  {
    key: "connection" as SettingsSection,
    label: "连接与系统",
    shortLabel: "连接",
    icon: "/static/icons/settings_globe.svg",
    summary: connectionSummaryText.value,
    dirtyCount: 0,
  },
]);

function formatSyncTime(): string {
  const now = new Date();
  const pad = (n: number) => (n < 10 ? `0${n}` : String(n));
  return `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
}

function extractErrorDetail(err: unknown, fallback: string): string {
  const raw = err instanceof Error ? err.message : fallback;
  const braceIndex = raw.indexOf("{");
  if (braceIndex >= 0) {
    try {
      const parsed = JSON.parse(raw.slice(braceIndex));
      if (typeof parsed?.detail === "string" && parsed.detail.trim()) {
        return parsed.detail;
      }
    } catch {
      // 保留原始文本
    }
  }
  return raw || fallback;
}

const refreshNetworkStatus = () => {
  uni.getNetworkType({
    success: (result) => {
      isOffline.value = result.networkType === "none";
    },
  });
};

const handleNetworkStatusChange = (result: UniApp.OnNetworkStatusChangeSuccess) => {
  isOffline.value = !result.isConnected;
};

refreshNetworkStatus();
uni.onNetworkStatusChange(handleNetworkStatusChange);
onUnmounted(() => {
  uni.offNetworkStatusChange(handleNetworkStatusChange);
});

async function loadServerSettings(options: { forceResetDraft?: boolean; silent?: boolean } = {}) {
  if (USE_MOCK) return;
  const version = ++loadVersion;
  isLoadingSettings.value = true;
  connectionState.value = "checking";
  connectionError.value = "";
  try {
    const res = await getSettings();
    if (version !== loadVersion) return;
    const hadDirty = dirtyKeys.value.length > 0;
    savedSettings.value = cloneAppSettings(res);
    if (options.forceResetDraft || !hadDirty) {
      draftSettings.value = cloneAppSettings(res);
    }
    hasLoadedOnce.value = true;
    connectionState.value = "connected";
    lastSyncedAt.value = formatSyncTime();
  } catch (e) {
    if (version !== loadVersion) return;
    connectionState.value = "error";
    connectionError.value = extractErrorDetail(e, "请检查服务器地址、端口及访问密钥。");
    if (!options.silent) {
      uni.showToast({ title: "加载引擎配置失败", icon: "none" });
    }
  } finally {
    if (version === loadVersion) {
      isLoadingSettings.value = false;
    }
  }
}

onShow(() => {
  // #ifndef H5
  uni.hideTabBar({ animation: false });
  // #endif
  void loadServerSettings({ silent: hasLoadedOnce.value });
});

onHide(() => {
  resetConfirm();
});

function retryLoadSettings() {
  void loadServerSettings({ forceResetDraft: dirtyKeys.value.length === 0 });
  void chatSettingsStore.refreshModels();
}

function patchDraftSettings(patch: Partial<AppSettings>) {
  draftSettings.value = cloneAppSettings({
    ...draftSettings.value,
    ...patch,
  });
}

function resetDraftSection(section: "generation" | "memory") {
  draftSettings.value = resetSectionDefaults(draftSettings.value, section);
  uni.showToast({ title: "已恢复本区默认草稿，保存后生效", icon: "none" });
}

function discardDraftSettings() {
  draftSettings.value = cloneAppSettings(savedSettings.value);
  uni.showToast({ title: "已放弃未保存修改", icon: "none" });
}

async function saveDraftSettings() {
  if (isMock.value || isSavingSettings.value) return;
  const patch = buildSettingsPatch(savedSettings.value, draftSettings.value);
  if (Object.keys(patch).length === 0) {
    await confirm({
      title: "请先完善模型选择",
      content: "对话、翻译、记忆与语音模型的 ID 不能为空，请检查后重试。",
      confirmText: "知道了",
      showCancel: false,
    });
    return;
  }

  isSavingSettings.value = true;
  try {
    uni.showLoading({ title: "正在保存..." });
    await updateSettings(patch);
    const latest = await getSettings();
    savedSettings.value = cloneAppSettings(latest);
    draftSettings.value = cloneAppSettings(latest);
    hasLoadedOnce.value = true;
    connectionState.value = "connected";
    connectionError.value = "";
    lastSyncedAt.value = formatSyncTime();
    void chatSettingsStore.refreshModels();
    uni.hideLoading();
    uni.showToast({ title: "引擎设置已保存", icon: "success" });
  } catch (e) {
    uni.hideLoading();
    const detail = extractErrorDetail(e, "请检查连接或模型配置后重试。");
    await confirm({
      title: "引擎设置未保存",
      content: detail,
      confirmText: "知道了",
      showCancel: false,
    });
    console.error("Failed to save settings", e);
  } finally {
    isSavingSettings.value = false;
  }
}

// API 访问密钥配置管理逻辑
const isKeyModalOpen = ref(false);
const apiKeyInput = ref("");
const apiKeyConfigured = ref(!!uni.getStorageSync("api_access_key"));

const openKeyModal = () => {
  apiKeyInput.value = uni.getStorageSync("api_access_key") || "";
  isKeyModalOpen.value = true;
};

const closeKeyModal = () => {
  isKeyModalOpen.value = false;
  apiKeyInput.value = "";
};

const saveApiKey = (val: string) => {
  try {
    uni.setStorageSync("api_access_key", val);
    setSavedApiKey(val);
    apiKeyConfigured.value = !!val;
    uni.showToast({ title: "密钥保存成功", icon: "success" });
    hasLoadedOnce.value = false;
    void loadServerSettings({ forceResetDraft: true });
    void chatSettingsStore.refreshModels();
  } catch {
    uni.showToast({ title: "保存失败", icon: "none" });
  } finally {
    closeKeyModal();
  }
};

// 服务器连接地址配置管理逻辑
const currentBaseUrl = ref(getSavedBaseUrl());
const isUrlModalOpen = ref(false);

const openUrlModal = () => {
  isUrlModalOpen.value = true;
};

const closeUrlModal = () => {
  isUrlModalOpen.value = false;
};

const saveBaseUrl = (url: string) => {
  try {
    setSavedBaseUrl(url);
    currentBaseUrl.value = url;
    uni.showToast({ title: "连接地址保存成功", icon: "success" });
    hasLoadedOnce.value = false;
    void loadServerSettings({ forceResetDraft: true });
    void chatSettingsStore.refreshModels();
  } catch {
    uni.showToast({ title: "保存失败", icon: "none" });
  } finally {
    closeUrlModal();
  }
};

const handleResetDatabase = async () => {
  const confirmed = await confirm({
    title: "重置本地数据",
    content: "确定要重置本地数据库吗？所有新创建的角色和会话记录将被清空，并恢复为初始默认示例数据。",
    confirmText: "确定重置",
    tone: "danger",
  });
  if (!confirmed) return;
  try {
    uni.removeStorageSync("ai_roleplay_mock_db");
    uni.showToast({ title: "重置成功", icon: "success", duration: 1500 });
  } catch {
    uni.showToast({ title: "重置失败", icon: "none" });
  }
};

const goToLorebooks = () => {
  uni.navigateTo({
    url: "/pages/settings/lorebooks/index",
  });
};
</script>

<style scoped src="./index.css"></style>
