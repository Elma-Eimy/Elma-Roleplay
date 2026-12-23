<template>
  <view class="panel-stack">
    <!-- 1. 故事画片实时阅读预览 -->
    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">阅读效果预览</text>
        </view>
        <text
          class="section-text-btn"
          role="button"
          aria-label="恢复外观与阅读默认"
          tabindex="0"
          @tap="chatSettingsStore.resetReadingPrefs()"
          @keydown.enter.prevent="chatSettingsStore.resetReadingPrefs()"
          @keydown.space.prevent="chatSettingsStore.resetReadingPrefs()"
        >
          恢复默认
        </text>
      </view>

      <view
        class="reading-preview"
        :class="[
          `font-${prefs.fontScale}`,
          `spacing-${prefs.lineSpacing}`,
          `family-${prefs.fontFamily}`,
          `style-${prefs.bubbleStyle}`,
        ]"
      >
        <text class="preview-kicker atelier-mono">CHAPTER · 实时预览</text>
        <view class="preview-ai-wrap">
          <text class="preview-speaker">远山月</text>
          <view class="preview-ai-bubble">
            <text class="preview-text">夜雨刚歇，檐下还悬着微凉的水珠。你推开木门时，案上的茶正好温着。</text>
          </view>
        </view>
        <view class="preview-user-wrap">
          <view class="preview-user-bubble">
            <text class="preview-text">久等了，外头风有点大。</text>
          </view>
        </view>
      </view>
    </view>

    <!-- 2. 可视化主题色板选择 -->
    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">界面色调</text>
        </view>
        <text class="section-hint-text">仅保存在本机</text>
      </view>

      <view class="theme-swatch-grid">
        <view
          v-for="item in themeSwatches"
          :key="item.value"
          class="theme-swatch-card"
          :class="{ 'is-active': prefs.colorTheme === item.value }"
          role="button"
          :aria-label="item.label"
          :aria-pressed="prefs.colorTheme === item.value"
          tabindex="0"
          @tap="updatePref('colorTheme', item.value)"
          @keydown.enter.prevent="updatePref('colorTheme', item.value)"
          @keydown.space.prevent="updatePref('colorTheme', item.value)"
        >
          <view class="swatch-orb" :class="`is-${item.value}`">
            <view class="swatch-orb-accent"></view>
          </view>
          <text class="swatch-label">{{ item.label }}</text>
          <text class="swatch-sub">{{ item.sub }}</text>
        </view>
      </view>
    </view>

    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">四季风物</text>
        </view>
        <text class="section-hint-text">{{ seasonHint }}</text>
      </view>
      <view class="season-options">
        <button v-for="item in SEASONS" :key="item.value" class="season-option"
          :class="{ selected: prefs.season === item.value }" :aria-pressed="prefs.season === item.value"
          @tap="updatePref('season', item.value)">
          <image class="season-art" :src="`/static/seasons/${item.value}.svg`" mode="aspectFit" />
          <text>{{ item.label }}</text>
        </button>
      </view>
      <view class="season-controls">
        <button class="season-choice" :class="{ selected: prefs.season === 'auto' }"
          :aria-pressed="prefs.season === 'auto'" @tap="updatePref('season', 'auto')">随月份</button>
        <button class="season-choice" :class="{ selected: prefs.season === 'off' }"
          :aria-pressed="prefs.season === 'off'" @tap="updatePref('season', 'off')">关闭背景</button>
        <button class="season-choice motion-choice" :class="{ selected: prefs.seasonMotion && activeScene }"
          :disabled="!activeScene" :aria-pressed="!!activeScene && prefs.seasonMotion"
          @tap="chatSettingsStore.updateReadingPrefs({ seasonMotion: !prefs.seasonMotion })">
          {{ activeScene?.effect || '飘动' }}{{ activeScene && prefs.seasonMotion ? ' · 开' : ' · 关' }}
        </button>
      </view>
      <text class="season-note">立绘模式保留原图。系统开启「减少动态效果」时只显示静态背景。</text>
    </view>

    <!-- 3. 排版细节分组卡 -->
    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">字体与排版</text>
        </view>
      </view>

      <view class="panel-card">
        <view class="param-list">
          <view v-for="group in typographyGroups" :key="group.key" class="param-row">
            <view class="param-copy">
              <text class="param-name">{{ group.label }}</text>
              <text v-if="group.desc" class="param-desc">{{ group.desc }}</text>
            </view>
            <view class="appearance-pills">
              <view
                v-for="item in group.options"
                :key="item.value"
                class="appearance-pill"
                :class="{ 'is-active': prefs[group.key] === item.value }"
                role="button"
                :aria-pressed="prefs[group.key] === item.value"
                tabindex="0"
                @tap="updatePref(group.key, item.value)"
                @keydown.enter.prevent="updatePref(group.key, item.value)"
                @keydown.space.prevent="updatePref(group.key, item.value)"
              >
                {{ item.label }}
              </view>
            </view>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useChatSettingsStore } from "@/store/chatSettingsStore";
import {
  SEASONS,
  FONT_FAMILY_OPTIONS,
  FONT_SCALE_OPTIONS,
  LINE_SPACING_OPTIONS,
  BUBBLE_STYLE_OPTIONS,
  type ChatReadingPrefs,
} from "@/utils/chatDisplay";

const chatSettingsStore = useChatSettingsStore();
const prefs = computed(() => chatSettingsStore.readingPrefs);

const activeScene = computed(() => SEASONS.find(item => item.value === chatSettingsStore.activeSeason));
const seasonHint = computed(() => activeScene.value
  ? (prefs.value.season === "auto" ? "本月 · " : "") + activeScene.value.label
  : "已关闭");

const themeSwatches: ReadonlyArray<{
  value: ChatReadingPrefs["colorTheme"];
  label: string;
  sub: string;
}> = [
  { value: "system", label: "跟随系统", sub: "自动日夜" },
  { value: "light", label: "日间宣纸", sub: "柔白浅松" },
  { value: "warm", label: "暖羊皮", sub: "柔光书页" },
  { value: "dark", label: "夜间深松林", sub: "沉静护眼" },
];

const typographyGroups: Array<{
  key: keyof ChatReadingPrefs;
  label: string;
  desc: string;
  options: ReadonlyArray<{ value: string; label: string }>;
}> = [
  {
    key: "fontFamily",
    label: "阅读字体",
    desc: "现代无衬线或小说书卷衬线体",
    options: FONT_FAMILY_OPTIONS,
  },
  {
    key: "fontScale",
    label: "聊天字号",
    desc: "",
    options: FONT_SCALE_OPTIONS,
  },
  {
    key: "lineSpacing",
    label: "行距",
    desc: "",
    options: LINE_SPACING_OPTIONS,
  },
  {
    key: "bubbleStyle",
    label: "排版模式",
    desc: "气泡适合轻快对话，小说适合沉浸长文",
    options: BUBBLE_STYLE_OPTIONS,
  },
];

function updatePref(key: keyof ChatReadingPrefs, value: string) {
  chatSettingsStore.updateReadingPrefs({ [key]: value } as Partial<ChatReadingPrefs>);
}
</script>

<style scoped>
@import "./settingsPanels.css";

.section-hint-text {
  color: var(--app-color-text-muted, #8a9790);
  font-size: 21rpx;
}

.reading-preview {
  --preview-font-size: 28rpx;
  --preview-line-height: 1.78;
  padding: 24rpx 28rpx 26rpx;
  display: flex;
  flex-direction: column;
  gap: 16rpx;
  border-radius: 28rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background: linear-gradient(
    160deg,
    var(--app-color-surface-elevated, rgba(252, 253, 251, 0.96)) 0%,
    var(--app-color-surface-muted, #eff3f0) 100%
  );
  box-shadow: var(--app-shadow-soft, 0 8rpx 26rpx rgba(36, 58, 49, 0.05));
}

.preview-kicker {
  color: var(--app-color-text-muted, #8a9790);
  font-size: 18rpx;
  font-weight: 650;
  letter-spacing: 1.8rpx;
}

.reading-preview.font-sm { --preview-font-size: 25rpx; }
.reading-preview.font-md { --preview-font-size: 28rpx; }
.reading-preview.font-lg { --preview-font-size: 32rpx; }
.reading-preview.font-xl { --preview-font-size: 36rpx; }

.reading-preview.spacing-compact { --preview-line-height: 1.5; }
.reading-preview.spacing-comfortable { --preview-line-height: 1.78; }

.reading-preview.family-serif .preview-text {
  font-family: Georgia, "Songti SC", "Noto Serif SC", "Source Han Serif SC", "STSong", serif;
}

.preview-ai-wrap {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8rpx;
}

.preview-speaker {
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 21rpx;
  font-weight: 650;
  letter-spacing: 0.4rpx;
}

.preview-ai-bubble {
  max-width: 94%;
  padding: 16rpx 22rpx;
  border-radius: 20rpx 20rpx 20rpx 6rpx;
  border: 1px solid var(--app-color-bubble-ai-border, rgba(38, 51, 46, 0.06));
  background-color: var(--app-color-bubble-ai, rgba(255, 255, 255, 0.84));
}

.reading-preview.style-novel .preview-ai-bubble {
  max-width: 100%;
  padding: 2rpx 8rpx 2rpx 20rpx;
  border: 0;
  border-left: 4rpx solid var(--app-color-primary, #70ae9b);
  border-radius: 0;
  background-color: transparent;
}

.preview-user-wrap {
  display: flex;
  justify-content: flex-end;
}

.preview-user-bubble {
  max-width: 82%;
  padding: 14rpx 22rpx;
  border-radius: 20rpx 20rpx 6rpx 20rpx;
  border: 1px solid var(--app-color-bubble-user-border, rgba(112, 174, 155, 0.14));
  background-color: var(--app-color-bubble-user, rgba(215, 236, 228, 0.9));
}

.preview-text {
  color: var(--app-color-text-primary, #26332e);
  font-size: var(--preview-font-size);
  line-height: var(--preview-line-height);
}

/* ===== 四联可视化主题色板卡片 ===== */
.theme-swatch-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14rpx;
}

@media screen and (min-width: 560px) {
  .theme-swatch-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

.theme-swatch-card {
  padding: 20rpx 12rpx 18rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8rpx;
  border-radius: 24rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background-color: var(--app-color-surface-elevated, rgba(252, 253, 251, 0.92));
  box-shadow: var(--app-shadow-soft, 0 6rpx 20rpx rgba(36, 58, 49, 0.04));
  cursor: pointer;
  transition:
    border-color var(--app-motion-fast, 160ms) ease,
    background-color var(--app-motion-fast, 160ms) ease,
    transform var(--app-motion-fast, 160ms) ease;
}

.theme-swatch-card:active {
  transform: scale(0.98);
}

.theme-swatch-card.is-active {
  border-color: var(--app-color-primary, #70ae9b);
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14));
}

.theme-swatch-card:focus-visible {
  outline: 4rpx solid rgba(66, 122, 106, 0.28);
  outline-offset: 2rpx;
}

.swatch-orb {
  position: relative;
  width: 56rpx;
  height: 56rpx;
  border-radius: 50%;
  border: 1px solid rgba(38, 51, 46, 0.14);
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}

.swatch-orb.is-system {
  background: linear-gradient(135deg, #f7f9f7 50%, #192822 50%);
}

.swatch-orb.is-light {
  background: linear-gradient(145deg, #fbfcfa 0%, #eaf2ed 100%);
}

.swatch-orb.is-warm {
  background: linear-gradient(145deg, #fbf7ef 0%, #eadec8 100%);
  border-color: rgba(150, 114, 76, 0.28);
}

.swatch-orb.is-warm .swatch-orb-accent {
  background-color: #96724c;
  box-shadow: 0 0 0 4rpx rgba(251, 247, 239, 0.72);
}

.swatch-orb.is-dark {
  background: linear-gradient(145deg, #1b2a24 0%, #111b17 100%);
  border-color: rgba(154, 209, 191, 0.28);
}

.swatch-orb-accent {
  width: 18rpx;
  height: 18rpx;
  border-radius: 50%;
  background-color: #70ae9b;
  box-shadow: 0 0 0 4rpx rgba(255, 255, 255, 0.55);
}

.swatch-orb.is-dark .swatch-orb-accent {
  background-color: #9ad1bf;
  box-shadow: 0 0 0 4rpx rgba(20, 31, 27, 0.65);
}

.swatch-label {
  color: var(--app-color-text-primary, #26332e);
  font-size: 24rpx;
  font-weight: 640;
  white-space: nowrap;
}

.theme-swatch-card.is-active .swatch-label {
  color: var(--app-color-primary-strong, #427a6a);
}

.swatch-sub {
  color: var(--app-color-text-muted, #8a9790);
  font-size: 19rpx;
}

.appearance-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
}

.appearance-pill {
  min-width: 80rpx;
  height: 54rpx;
  padding: 0 20rpx;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 16rpx;
  border: 1px solid transparent;
  background-color: var(--app-color-surface-muted, #eff3f0);
  color: var(--app-color-text-secondary, #64716b);
  font-size: 23rpx;
  font-weight: 560;
  cursor: pointer;
  transition:
    background-color var(--app-motion-fast, 160ms) ease,
    color var(--app-motion-fast, 160ms) ease;
}

.appearance-pill.is-active {
  background-color: var(--app-color-primary-soft, rgba(112, 174, 155, 0.16));
  color: var(--app-color-primary-strong, #427a6a);
  font-weight: 680;
}

.appearance-pill:focus-visible {
  outline: 4rpx solid rgba(66, 122, 106, 0.28);
  outline-offset: 2rpx;
}

.season-options, .season-controls { display: flex; gap: 12rpx; }
.season-controls { margin-top: 16rpx; align-items: center; }
.season-option, .season-choice {
  margin: 0;
  padding: 0 0 12rpx;
  min-width: 0;
  color: var(--app-color-text-secondary);
  font-size: 24rpx;
  line-height: 1.5;
  background: var(--app-color-surface-soft);
  border: 1px solid var(--app-color-border);
  border-radius: 20rpx;
}
.season-option { flex: 1; font-family: var(--app-font-serif); font-weight: 600; }
.season-art { width: 100%; height: 82rpx; display: block; }
.season-choice { padding: 14rpx 20rpx; border-radius: 99rpx; }
.season-option::after, .season-choice::after { border: 0; }
.season-controls .motion-choice { margin-left: auto; }
.season-choice[disabled] { opacity: .55; }
.season-options .selected, .season-controls .selected {
  color: var(--app-color-primary-strong);
  background: var(--app-color-primary-soft);
  border-color: var(--app-color-primary);
}
.season-note { display: block; margin-top: 16rpx; color: var(--app-color-text-secondary); font-size: 22rpx; line-height: 1.6; }

</style>
