<template>
  <view class="page-container app-motion-enter" :class="`app-theme-${chatSettingsStore.readingPrefs.colorTheme || 'system'}`">
    <AppPageHeader
      title="设置"
      eyebrow="PREFERENCES"
      subtitle="让故事按你的方式运行"
    />

    <scroll-view scroll-y class="settings-scroll">
      <view class="settings-list">
        <view class="settings-hero">
          <text class="hero-description">从分类入口调整体验。主页面只保留当前状态，需要时再展开具体参数。</text>
          <view class="hero-status-row">
            <view class="hero-status">
              <view class="status-dot" :class="{ 'is-mock': isMock }"></view>
              <text>{{ isMock ? 'Mock 本地模式' : 'API 模式 · 未检测连接' }}</text>
            </view>
            <view class="hero-status">
              <view class="status-dot" :class="{ 'is-ready': apiKeyConfigured || isMock }"></view>
              <text>{{ apiKeyConfigured ? '密钥已配置' : (isMock ? '本地免密' : '密钥未配置') }}</text>
            </view>
          </view>
        </view>

        <view class="category-grid">
          <view
            class="category-card"
            :class="{ 'is-active': activeCategory === 'appearance' }"
            role="button"
            aria-label="外观与沉浸"
            :aria-expanded="activeCategory === 'appearance'"
            tabindex="0"
            @tap="toggleCategory('appearance')"
            @keydown.enter.prevent="toggleCategory('appearance')"
            @keydown.space.prevent="toggleCategory('appearance')"
          >
            <view class="category-icon-wrap mint">
              <image class="category-icon" src="/static/icons/settings_font.svg" mode="aspectFit" />
            </view>
            <text class="category-name">外观与沉浸</text>
            <text class="category-status">{{ appearanceSummary }}</text>
          </view>

          <view
            class="category-card"
            :class="{ 'is-active': activeCategory === 'engine' }"
            role="button"
            aria-label="模型与生成"
            :aria-expanded="activeCategory === 'engine'"
            tabindex="0"
            @tap="toggleCategory('engine')"
            @keydown.enter.prevent="toggleCategory('engine')"
            @keydown.space.prevent="toggleCategory('engine')"
          >
            <view class="category-icon-wrap blue">
              <image class="category-icon" src="/static/icons/settings_database.svg" mode="aspectFit" />
            </view>
            <text class="category-name">模型与生成</text>
            <text class="category-status">温度 {{ engineSettings.temperature.toFixed(1) }}</text>
          </view>

          <view
            class="category-card"
            :class="{ 'is-active': activeCategory === 'memory' }"
            role="button"
            aria-label="记忆与世界"
            :aria-expanded="activeCategory === 'memory'"
            tabindex="0"
            @tap="toggleCategory('memory')"
            @keydown.enter.prevent="toggleCategory('memory')"
            @keydown.space.prevent="toggleCategory('memory')"
          >
            <view class="category-icon-wrap gold">
              <image class="category-icon" src="/static/icons/modal_book_gray.svg" mode="aspectFit" />
            </view>
            <text class="category-name">记忆与世界</text>
            <text class="category-status">管理世界书库</text>
          </view>

          <view
            class="category-card"
            :class="{ 'is-active': activeCategory === 'connection' }"
            role="button"
            aria-label="连接与安全"
            :aria-expanded="activeCategory === 'connection'"
            tabindex="0"
            @tap="toggleCategory('connection')"
            @keydown.enter.prevent="toggleCategory('connection')"
            @keydown.space.prevent="toggleCategory('connection')"
          >
            <view class="category-icon-wrap lilac">
              <image class="category-icon" src="/static/icons/settings_globe.svg" mode="aspectFit" />
            </view>
            <text class="category-name">连接与安全</text>
            <text class="category-status">{{ isMock ? 'Mock 本地' : 'API 模式' }}</text>
          </view>

          <view
            v-if="isMock"
            class="category-card category-card-wide"
            :class="{ 'is-active': activeCategory === 'data' }"
            role="button"
            aria-label="数据管理"
            :aria-expanded="activeCategory === 'data'"
            tabindex="0"
            @tap="toggleCategory('data')"
            @keydown.enter.prevent="toggleCategory('data')"
            @keydown.space.prevent="toggleCategory('data')"
          >
            <view class="category-icon-wrap neutral">
              <image class="category-icon" src="/static/icons/drawer_trash.svg" mode="aspectFit" />
            </view>
            <view class="category-wide-copy">
              <text class="category-name">数据管理</text>
              <text class="category-status">本地 Mock 数据与恢复操作</text>
            </view>
            <image class="category-chevron" src="/static/icons/settings_chevron.svg" mode="aspectFit" />
          </view>
        </view>

        <view v-show="activeCategory" class="category-detail">
          <view class="detail-header">
            <view class="detail-heading-copy">
              <text class="detail-eyebrow">当前分类</text>
              <text class="detail-title">{{ activeCategoryTitle }}</text>
            </view>
            <view
              class="detail-close"
              role="button"
              aria-label="收起设置分类"
              tabindex="0"
              @tap="activeCategory = null"
              @keydown.enter.prevent="activeCategory = null"
              @keydown.space.prevent="activeCategory = null"
            >×</view>
          </view>

          <view v-show="activeCategory === 'appearance'" class="setting-group">
            <view class="appearance-row">
              <view class="appearance-row-copy">
                <text class="setting-name">界面色调</text>
                <text class="setting-desc">控制全站日间宣纸与夜间深松林外观</text>
              </view>
              <view class="appearance-pills">
                <view
                  v-for="item in COLOR_THEME_OPTIONS"
                  :key="item.value"
                  class="appearance-pill"
                  :class="{ 'is-active': chatSettingsStore.readingPrefs.colorTheme === item.value }"
                  role="button"
                  :aria-pressed="chatSettingsStore.readingPrefs.colorTheme === item.value"
                  tabindex="0"
                  @tap="chatSettingsStore.updateReadingPrefs({ colorTheme: item.value })"
                  @keydown.enter.prevent="chatSettingsStore.updateReadingPrefs({ colorTheme: item.value })"
                  @keydown.space.prevent="chatSettingsStore.updateReadingPrefs({ colorTheme: item.value })"
                >{{ item.label }}</view>
              </view>
            </view>
            <view class="appearance-row">
              <view class="appearance-row-copy">
                <text class="setting-name">阅读字体</text>
                <text class="setting-desc">切换现代无衬线或小说书卷衬线体</text>
              </view>
              <view class="appearance-pills">
                <view
                  v-for="item in FONT_FAMILY_OPTIONS"
                  :key="item.value"
                  class="appearance-pill"
                  :class="{ 'is-active': chatSettingsStore.readingPrefs.fontFamily === item.value }"
                  role="button"
                  :aria-pressed="chatSettingsStore.readingPrefs.fontFamily === item.value"
                  tabindex="0"
                  @tap="chatSettingsStore.updateReadingPrefs({ fontFamily: item.value })"
                  @keydown.enter.prevent="chatSettingsStore.updateReadingPrefs({ fontFamily: item.value })"
                  @keydown.space.prevent="chatSettingsStore.updateReadingPrefs({ fontFamily: item.value })"
                >{{ item.label }}</view>
              </view>
            </view>
            <view class="appearance-row">
              <text class="setting-name">聊天字号</text>
              <view class="appearance-pills">
                <view
                  v-for="item in FONT_SCALE_OPTIONS"
                  :key="item.value"
                  class="appearance-pill"
                  :class="{ 'is-active': chatSettingsStore.readingPrefs.fontScale === item.value }"
                  role="button"
                  :aria-pressed="chatSettingsStore.readingPrefs.fontScale === item.value"
                  tabindex="0"
                  @tap="chatSettingsStore.updateReadingPrefs({ fontScale: item.value })"
                  @keydown.enter.prevent="chatSettingsStore.updateReadingPrefs({ fontScale: item.value })"
                  @keydown.space.prevent="chatSettingsStore.updateReadingPrefs({ fontScale: item.value })"
                >{{ item.label }}</view>
              </view>
            </view>
            <view class="appearance-row">
              <text class="setting-name">行距</text>
              <view class="appearance-pills">
                <view
                  v-for="item in LINE_SPACING_OPTIONS"
                  :key="item.value"
                  class="appearance-pill"
                  :class="{ 'is-active': chatSettingsStore.readingPrefs.lineSpacing === item.value }"
                  role="button"
                  :aria-pressed="chatSettingsStore.readingPrefs.lineSpacing === item.value"
                  tabindex="0"
                  @tap="chatSettingsStore.updateReadingPrefs({ lineSpacing: item.value })"
                  @keydown.enter.prevent="chatSettingsStore.updateReadingPrefs({ lineSpacing: item.value })"
                  @keydown.space.prevent="chatSettingsStore.updateReadingPrefs({ lineSpacing: item.value })"
                >{{ item.label }}</view>
              </view>
            </view>
            <view class="appearance-row">
              <text class="setting-name">排版模式</text>
              <view class="appearance-pills">
                <view
                  v-for="item in BUBBLE_STYLE_OPTIONS"
                  :key="item.value"
                  class="appearance-pill"
                  :class="{ 'is-active': chatSettingsStore.readingPrefs.bubbleStyle === item.value }"
                  role="button"
                  :aria-pressed="chatSettingsStore.readingPrefs.bubbleStyle === item.value"
                  tabindex="0"
                  @tap="chatSettingsStore.updateReadingPrefs({ bubbleStyle: item.value })"
                  @keydown.enter.prevent="chatSettingsStore.updateReadingPrefs({ bubbleStyle: item.value })"
                  @keydown.space.prevent="chatSettingsStore.updateReadingPrefs({ bubbleStyle: item.value })"
                >{{ item.label }}</view>
              </view>
            </view>
          </view>

          <view v-show="activeCategory === 'engine'" class="setting-group">
            <text class="group-desc">参数会影响对话生成与记忆检索，修改后请在本区底部保存。</text>
            <EngineSettingsCard
              :settings="engineSettings"
              :isLoading="isLoadingSettings"
              @save="saveEngineSettings"
            />
          </view>

          <view v-show="activeCategory === 'memory'" class="setting-group">
            <view
              class="setting-item"
              role="button"
              aria-label="独立世界书库"
              tabindex="0"
              @tap="goToLorebooks"
              @keydown.enter.prevent="goToLorebooks"
              @keydown.space.prevent="goToLorebooks"
            >
              <view class="setting-item-left">
                <image class="item-icon" src="/static/icons/modal_book_gray.svg" mode="aspectFit" />
                <view class="setting-info">
                  <text class="setting-name">独立世界书库</text>
                  <text class="setting-desc">导入、编辑并管理公共世界设定集</text>
                </view>
              </view>
              <image class="chevron" src="/static/icons/settings_chevron.svg" mode="aspectFit" />
            </view>
          </view>

          <view v-show="activeCategory === 'connection'" class="setting-group">
            <AppStatusState
              v-if="isOffline"
              kind="offline"
              title="当前处于离线状态"
              description="本地内容仍可使用，恢复网络后再连接服务器。"
              action-label="重新检查"
              compact
              @action="refreshNetworkStatus"
            />
            <view class="setting-item">
              <view class="setting-item-left">
                <image class="item-icon" src="/static/icons/settings_database.svg" mode="aspectFit" />
                <view class="setting-info">
                  <text class="setting-name">运行模式</text>
                  <text class="setting-desc">当前应用使用的数据来源</text>
                </view>
              </view>
              <text class="status-tag" :class="{ 'is-mock': isMock }">{{ isMock ? 'Mock 本地' : 'API 模式' }}</text>
            </view>
            <view
              class="setting-item"
              role="button"
              aria-label="服务器连接地址"
              tabindex="0"
              @tap="openUrlModal"
              @keydown.enter.prevent="openUrlModal"
              @keydown.space.prevent="openUrlModal"
            >
              <view class="setting-item-left">
                <image class="item-icon" src="/static/icons/settings_globe.svg" mode="aspectFit" />
                <view class="setting-info">
                  <text class="setting-name">服务器连接地址</text>
                  <text class="setting-desc">{{ currentBaseUrl }}</text>
                </view>
              </view>
              <image class="chevron" src="/static/icons/settings_chevron.svg" mode="aspectFit" />
            </view>
            <view
              class="setting-item"
              role="button"
              aria-label="API 访问密钥"
              tabindex="0"
              @tap="openKeyModal"
              @keydown.enter.prevent="openKeyModal"
              @keydown.space.prevent="openKeyModal"
            >
              <view class="setting-item-left">
                <image class="item-icon" src="/static/icons/settings_key.svg" mode="aspectFit" />
                <view class="setting-info">
                  <text class="setting-name">API 访问密钥</text>
                  <text class="setting-desc">{{ apiKeyConfigured ? '已配置安全密钥' : '未配置密钥（本地免密）' }}</text>
                </view>
              </view>
              <image class="chevron" src="/static/icons/settings_chevron.svg" mode="aspectFit" />
            </view>
          </view>

          <view v-show="activeCategory === 'data'" class="danger-zone">
            <text class="danger-zone-label">危险操作</text>
            <view
              class="setting-item danger-item"
              role="button"
              aria-label="重置本地 Mock 数据库"
              tabindex="0"
              @tap="handleResetDatabase"
              @keydown.enter.prevent="handleResetDatabase"
              @keydown.space.prevent="handleResetDatabase"
            >
              <view class="setting-item-left">
                <image class="item-icon danger-icon" src="/static/icons/drawer_trash.svg" mode="aspectFit" />
                <view class="setting-info">
                  <text class="setting-name danger-text">重置本地数据库</text>
                  <text class="setting-desc">清空新建角色与会话，并恢复默认 Mock 数据</text>
                </view>
              </view>
              <image class="chevron" src="/static/icons/settings_chevron.svg" mode="aspectFit" />
            </view>
          </view>
        </view>

        <view class="about-card">
          <view class="about-copy">
            <text class="about-title">AI 角色扮演</text>
            <text class="about-description">单用户私有化故事工作区</text>
          </view>
          <text class="version-text">v1.0</text>
        </view>
      </view>
    </scroll-view>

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

    <!-- 自定义底部导航栏 -->
    <TabBar activeTab="settings" />
  </view>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onUnmounted } from "vue";
import { onShow } from "@dcloudio/uni-app";
import TabBar from "@/components/common/TabBar.vue";
import AppPageHeader from "@/components/common/AppPageHeader.vue";
import { USE_MOCK, getSavedBaseUrl, setSavedBaseUrl, setSavedApiKey } from "@/api/config";
import { getSettings, updateSettings, DEFAULT_SETTINGS } from "@/api/settings";
import type { AppSettings } from "@/api/settings";
import { useChatSettingsStore } from "@/store/chatSettingsStore";
import {
  COLOR_THEME_OPTIONS,
  FONT_FAMILY_OPTIONS,
  FONT_SCALE_OPTIONS,
  LINE_SPACING_OPTIONS,
  BUBBLE_STYLE_OPTIONS,
} from "@/utils/chatDisplay";

// 引入拆分的子组件
import EngineSettingsCard from "./EngineSettingsCard.vue";
import ApiKeyModal from "./ApiKeyModal.vue";
import ServerUrlModal from "./ServerUrlModal.vue";
import AppStatusState from "@/components/common/AppStatusState.vue";

const chatSettingsStore = useChatSettingsStore();
const appearanceSummary = computed(() => {
  const prefs = chatSettingsStore.readingPrefs;
  const themeLabel = COLOR_THEME_OPTIONS.find(i => i.value === prefs.colorTheme)?.label || "跟随系统";
  const familyLabel = FONT_FAMILY_OPTIONS.find(i => i.value === prefs.fontFamily)?.label || "无衬线";
  return `${themeLabel} · ${familyLabel}`;
});
const isMock = ref(USE_MOCK);
const isLoadingSettings = ref(false);
const isOffline = ref(false);
type SettingsCategory = "appearance" | "engine" | "memory" | "connection" | "data";
const activeCategory = ref<SettingsCategory | null>(null);

const categoryTitles: Record<SettingsCategory, string> = {
  appearance: "外观与沉浸",
  engine: "模型与生成",
  memory: "记忆与世界",
  connection: "连接与安全",
  data: "数据管理",
};

const activeCategoryTitle = computed(() => (
  activeCategory.value ? categoryTitles[activeCategory.value] : ""
));

const toggleCategory = (category: SettingsCategory) => {
  activeCategory.value = activeCategory.value === category ? null : category;
};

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

// 引擎设置的状态变量（从后端加载的响应式副本）
const engineSettings = reactive<AppSettings>({ ...DEFAULT_SETTINGS });

// 页面显示时从后端加载自定义引擎配置
onShow(async () => {
  // #ifndef H5
  uni.hideTabBar({ animation: false });
  // #endif
  if (USE_MOCK) return; // 如果处于 mock 模式则跳过 API 加载
  isLoadingSettings.value = true;
  try {
    const res = await getSettings();
    Object.assign(engineSettings, res);
  } catch (e) {
    console.error("Failed to load settings", e);
    uni.showToast({ title: '加载引擎配置失败', icon: 'none' });
  } finally {
    isLoadingSettings.value = false;
  }
});

// 保存自定义 AI 引擎配置到后端
const saveEngineSettings = async (updatedSettings: AppSettings) => {
  try {
    uni.showLoading({ title: '正在保存...' });
    await updateSettings({ ...updatedSettings });
    // 同步本地的 engineSettings 状态
    Object.assign(engineSettings, await getSettings());
    uni.hideLoading();
    uni.showToast({ title: '引擎设置已保存', icon: 'success' });
  } catch (e) {
    uni.hideLoading();
    const raw = e instanceof Error ? e.message : "请检查连接后重试。";
    let detail = raw;
    try { detail = JSON.parse(raw.slice(raw.indexOf("{"))).detail || raw; } catch { /* 保留网络错误 */ }
    uni.showModal({ title: "引擎设置未保存", content: typeof detail === "string" ? detail : "请检查模型配置后重试。", showCancel: false });
    console.error("Failed to save settings", e);
  }
};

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
    setSavedApiKey(val); // 更新内存缓存
    apiKeyConfigured.value = !!val;
    uni.showToast({ title: "密钥保存成功", icon: "success" });
  } catch (e) {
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
  } catch (e) {
    uni.showToast({ title: "保存失败", icon: "none" });
  } finally {
    closeUrlModal();
  }
};

const handleResetDatabase = () => {
  uni.showModal({
    title: "重置本地数据",
    content: "确定要重置本地数据库吗？所有新创建的角色和会话记录将被清空，并恢复为初始默认示例数据。",
    confirmColor: "#d9655d",
    cancelColor: "#64716b",
    success: (res) => {
      if (res.confirm) {
        try {
          uni.removeStorageSync("ai_roleplay_mock_db");
          uni.showToast({ title: "重置成功", icon: "success", duration: 1500 });
        } catch (e) {
          uni.showToast({ title: "重置失败", icon: "none" });
        }
      }
    }
  });
};

const goToLorebooks = () => {
  uni.navigateTo({
    url: "/pages/settings/lorebooks/index"
  });
};
</script>

<style scoped src="./index.css"></style>
