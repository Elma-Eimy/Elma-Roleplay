<template>
  <view class="keepsake-mask" @tap="emit('close')">
    <view class="keepsake-sheet" role="dialog" aria-label="故事回忆册" @tap.stop>
      <view class="sheet-top">
        <view>
          <text class="eyebrow">{{ current ? '重读片段' : '故事回忆册' }}　·　{{ current ? entries.length : cards.length }} 张</text>
          <text class="sheet-title">{{ characterName || '角色' }}</text>
        </view>
        <button class="close-button" aria-label="关闭回忆册" @tap="emit('close')">×</button>
      </view>
      <template v-if="current">
        <scroll-view :key="current.id" scroll-y class="keepsake-scroll">
          <view class="reader-page">
            <view class="reader-stamp">{{ formatDate(current.savedAt) }}　·　{{ current.speaker }}</view>
            <text class="reader-title">{{ current.title }}</text>
            <view class="reader-rule"></view>
            <text class="reader-content" selectable>{{ showOriginal ? current.content : readingText }}</text>
          </view>
        </scroll-view>
        <view class="reader-navigation">
          <button class="card-action" :disabled="position === 0" @tap="move(-1)">‹ 上一张</button>
          <text>{{ position + 1 }} / {{ entries.length }}</text>
          <button class="card-action" :disabled="position + 1 === entries.length" @tap="move(1)">下一张 ›</button>
        </view>
        <view class="reader-options">
          <button class="reader-button" @tap="selectedId = null">返回目录</button>
          <button v-if="current.content !== readingText" class="reader-button" @tap="showOriginal = !showOriginal">{{ showOriginal ? '阅读排版' : '显示原文' }}</button>
          <button v-if="entries.length > 1" class="reader-button" @tap="shuffle">随机一张</button>
        </view>
      </template>
      <scroll-view v-else scroll-y class="keepsake-scroll">
        <view class="palette-section">
          <view class="palette-heading">
            <view class="palette-heading-left">
              <text>角色配色</text>
              <text class="palette-hint">同步至档案和画册</text>
            </view>
            <button
              v-if="hasCustomPalette"
              class="palette-reset-btn"
              aria-label="取消角色专属配色，恢复跟随主题"
              @tap="emit('clear-palette')"
            >跟随主题</button>
          </view>
          <view class="palette-list">
            <button v-for="item in STORY_PALETTES" :key="item.id" class="palette-option"
              :class="{ selected: isPaletteSelected(item.id) }" :aria-pressed="isPaletteSelected(item.id)" :aria-label="item.name"
              :style="{ '--swatch': item.color, '--swatch-soft': item.soft }" @tap="emit('palette', item.id)">
              <view class="palette-swatch"><text v-if="isPaletteSelected(item.id)">✓</text></view>
              <text class="palette-name">{{ item.name }}</text>
            </button>
          </view>
        </view>
        <view v-if="cards.length" class="search-line">
          <input v-model="query" class="search-input" aria-label="搜索回忆" placeholder="搜索标题、发言人或原文" confirm-type="search" />
          <button v-if="query" class="card-action" @tap="query = ''">清空</button>
          <button v-if="entries.length" class="reader-button" @tap="shuffle">{{ entries.length > 1 ? '随机一张' : '重读' }}</button>
        </view>
        <view class="collection-heading"><text>珍藏片段</text><text>{{ cards.length ? '点标题可改名 · ' : '' }}{{ entries.length }} 张</text></view>
        <view v-if="!cards.length" class="empty-keepsakes">
          <view class="empty-mark">❝</view>
          <text class="empty-title">把心动的句子留在这里</text>
          <text class="empty-description">长按一条已完成的消息，选择「收藏这一刻」。</text>
          <view class="empty-rule"></view>
          <text class="empty-footnote">一次相遇，一页回忆。</text>
        </view>
        <view v-else-if="!entries.length" class="empty-keepsakes">
          <text class="empty-title">没有找到匹配的片段</text>
          <text class="empty-description">试试发言人的名字，或一小段原文。</text>
        </view>
        <view v-else class="keepsake-list">
          <view v-for="entry in entries" :key="entry.card.id" class="keepsake-card">
            <text class="card-watermark" aria-hidden="true">”</text>
            <view class="card-meta">
              <view class="card-speaker-wrap">
                <AvatarImage v-if="avatarUrl && avatarUrl !== DEFAULT_AVATAR_URL && entry.card.speaker === characterName" class="card-avatar" :src="avatarUrl" />
                <view v-else class="card-avatar-fallback">
                  <text class="card-avatar-initial">{{ (entry.card.speaker || characterName || '角').slice(0, 1) }}</text>
                </view>
                <text class="card-speaker">{{ entry.card.speaker }}</text>
                <text class="card-index-pill">NO.{{ String(entry.number).padStart(2, '0') }}</text>
              </view>
              <text class="card-stamp">{{ formatDate(entry.card.savedAt) || '珍藏' }}</text>
            </view>
            <input class="card-title" :value="entry.card.title" maxlength="40" aria-label="回忆标题"
              @blur="renameTitle(entry.card.id, $event)" @confirm="renameTitle(entry.card.id, $event)" />
            <text class="card-content" selectable>{{ storyReadingText(entry.card.content) }}</text>
            <view class="card-footer">
              <button class="card-action" @tap="selectedId = entry.card.id">翻开这页 →</button>
              <button class="card-action remove-action" aria-label="移除这张回忆卡" @tap="emit('remove', entry.card.id)">移除</button>
            </view>
          </view>
        </view>
      </scroll-view>
      <text class="storage-note">仅保存在本机 · 当前故事独立收藏 · 保留收藏时原文</text>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { storyReadingText } from "@/utils/chatBubbleContent";
import { DEFAULT_AVATAR_URL } from "@/api/characters";
import AvatarImage from "@/components/common/AvatarImage.vue";
import { STORY_PALETTES, useKeepsakeReader } from "@/composables/useStoryKeepsakes";
import type { StoryKeepsake, StoryPaletteId } from "@/composables/useStoryKeepsakes";
const props = defineProps<{ cards: StoryKeepsake[]; characterName: string; paletteId: StoryPaletteId; hasCustomPalette?: boolean; avatarUrl?: string }>();
const emit = defineEmits<{
  (event: "close"): void;
  (event: "palette", id: StoryPaletteId): void;
  (event: "clear-palette"): void;
  (event: "rename", id: string, title: string): void;
  (event: "remove", id: string): void;
}>();
const isPaletteSelected = (id: StoryPaletteId) =>
  props.hasCustomPalette !== false && props.paletteId === id;
const { query, selectedId, entries, position, current, shuffle, move } = useKeepsakeReader(() => props.cards);
const showOriginal = ref(false);
const readingText = computed(() => storyReadingText(current.value?.content ?? ""));
watch(selectedId, () => { showOriginal.value = false; });
const renameTitle = (id: string, event: unknown) => {
  const input = event as { detail?: { value?: unknown }; target?: { value?: unknown } };
  const value = input.detail?.value ?? input.target?.value;
  if (typeof value === "string") emit("rename", id, value);
};
const formatDate = (date: string) => {
  const value = new Date(date);
  return Number.isNaN(value.getTime()) ? "" : `${value.getFullYear()}.${String(value.getMonth() + 1).padStart(2, "0")}.${String(value.getDate()).padStart(2, "0")}`;
};
</script>

<style scoped>
.keepsake-mask { position: fixed; inset: 0; z-index: 210; background: var(--app-color-mask, rgba(17, 24, 22, .48)); display: flex; align-items: flex-end; justify-content: center; }
.keepsake-sheet { width: 100%; max-width: 720px; height: 86vh; height: 86dvh; box-sizing: border-box; padding: 36rpx 32rpx calc(env(safe-area-inset-bottom, 0px) + 24rpx); border-radius: 36rpx 36rpx 0 0; background: var(--app-color-background, #f7f9f7); color: var(--app-color-text-primary, #26332e); border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08)); display: flex; flex-direction: column; overflow: hidden; }
.sheet-top, .palette-heading, .collection-heading, .card-meta, .card-footer { display: flex; justify-content: space-between; align-items: center; gap: 12rpx; }
.eyebrow { display: block; font-size: 19rpx; letter-spacing: 3rpx; color: var(--story-readable, var(--app-color-primary-strong, #427a6a)); font-weight: 600; }
.sheet-title { display: block; margin-top: 12rpx; font-size: 44rpx; font-weight: 650; letter-spacing: 2rpx; font-family: var(--app-font-serif, Georgia, serif); }
button { margin: 0; padding: 0; border-radius: 0; background: transparent; line-height: normal; }
button::after { border: 0; }
.close-button { width: 80rpx; height: 80rpx; border-radius: 50%; font-size: 42rpx; color: var(--app-color-text-secondary); background: var(--app-color-surface); display: flex; align-items: center; justify-content: center; }
.sheet-top { margin-bottom: 24rpx; }
.sheet-top > view:first-child { min-width: 0; }
.sheet-title { white-space: nowrap; text-overflow: ellipsis; overflow: hidden; }
.close-button { flex-shrink: 0; }
.palette-section { margin: 0 0 24rpx; padding: 24rpx; border: 1px solid var(--app-color-border); border-radius: 24rpx; background: var(--app-color-surface); }
.palette-heading { font-size: 25rpx; font-weight: 600; }
.palette-heading-left { display: flex; align-items: baseline; gap: 12rpx; flex-wrap: wrap; }
.palette-hint { font-size: 20rpx; color: var(--app-color-text-secondary); font-weight: 400; }
.palette-reset-btn { padding: 8rpx 18rpx; border-radius: 999rpx; background: var(--app-color-primary-soft, rgba(112, 174, 155, 0.14)); color: var(--app-color-primary-strong, #427a6a); font-size: 20rpx; font-weight: 600; flex-shrink: 0; }
.palette-list { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12rpx; margin-top: 22rpx; }
.palette-option { min-width: 0; padding: 14rpx 8rpx; border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08)); border-radius: 18rpx; background: var(--app-color-background, #f7f9f7); color: var(--app-color-text-secondary); font-size: 20rpx; display: flex; align-items: center; justify-content: center; gap: 10rpx; transition: border-color 0.16s ease, background-color 0.16s ease; }
.palette-option.selected { border-color: var(--swatch); background: var(--swatch-soft); color: var(--swatch); }
.palette-swatch { width: 34rpx; height: 34rpx; border-radius: 50%; background: var(--swatch); color: white; display: flex; align-items: center; justify-content: center; font-size: 19rpx; flex-shrink: 0; box-shadow: 0 0 0 4rpx var(--swatch-soft); }
.palette-name { font-size: 21rpx; font-weight: 600; white-space: nowrap; }
.collection-heading { font-size: 25rpx; font-weight: 600; margin-bottom: 20rpx; }
.collection-heading > text:last-child { font-size: 22rpx; color: var(--app-color-text-secondary); font-weight: 400; }
.keepsake-scroll { flex: 1; min-height: 0; height: 0; }
.keepsake-list { display: flex; flex-direction: column; gap: 24rpx; padding-bottom: 20rpx; }
.keepsake-card { position: relative; overflow: hidden; padding: 28rpx; border: 1px solid var(--app-color-border); border-top: 5rpx solid var(--story-accent, var(--app-color-primary, #70ae9b)); border-radius: 8rpx 8rpx 24rpx 24rpx; background: var(--app-color-surface); box-shadow: var(--app-shadow-soft, 0 10rpx 28rpx rgba(45, 72, 62, 0.06)); }
.card-watermark { position: absolute; right: 20rpx; bottom: 52rpx; font-size: 132rpx; line-height: 1; font-family: Georgia, serif; color: var(--story-accent, var(--app-color-primary, #70ae9b)); opacity: 0.09; pointer-events: none; user-select: none; }
.card-meta { position: relative; z-index: 1; font-size: 20rpx; color: var(--app-color-text-secondary); }
.card-speaker-wrap { display: flex; align-items: center; gap: 10rpx; min-width: 0; flex: 1; }
.card-avatar, .card-avatar-fallback { width: 36rpx; height: 36rpx; border-radius: 50%; flex-shrink: 0; border: 1px solid var(--app-color-border); overflow: hidden; }
.card-avatar-fallback { display: flex; align-items: center; justify-content: center; background: var(--app-color-primary-soft); }
.card-avatar-initial { font-size: 18rpx; font-weight: 650; color: var(--story-readable, var(--app-color-primary-strong, #427a6a)); }
.card-speaker { color: var(--app-color-text-primary); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.card-index-pill { flex-shrink: 0; padding: 2rpx 10rpx; border-radius: 999rpx; background: var(--app-color-surface-muted, #f1f5f3); color: var(--app-color-text-secondary); font-size: 18rpx; font-weight: 650; letter-spacing: 0.6rpx; }
.card-stamp { flex-shrink: 0; padding: 4rpx 12rpx; border-radius: 8rpx; border: 1px dashed var(--story-mist, var(--app-color-border-strong, rgba(112, 174, 155, 0.45))); color: var(--story-readable, var(--app-color-primary-strong, #427a6a)); font-size: 19rpx; font-weight: 600; letter-spacing: 0.4rpx; }
.card-title { position: relative; z-index: 1; margin: 20rpx 0 14rpx; height: 48rpx; font-size: 31rpx; font-weight: 650; color: var(--app-color-text-primary); }
.card-content { position: relative; z-index: 1; display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; white-space: pre-wrap; font-size: 27rpx; line-height: 1.85; color: var(--app-color-text-primary); }

.card-footer { position: relative; z-index: 1; border-top: 1px solid var(--app-color-border); margin-top: 24rpx; padding-top: 12rpx; }
.card-action { font-size: 22rpx; color: var(--story-readable, var(--app-color-primary-strong, #427a6a)); min-height: 72rpx; display: flex; align-items: center; }
.remove-action { color: var(--app-color-text-secondary); min-width: 72rpx; justify-content: flex-end; }
.empty-keepsakes { text-align: center; padding: 30rpx 12rpx; }
.empty-mark { color: var(--story-readable, var(--app-color-primary-strong, #427a6a)); font-size: 88rpx; font-family: Georgia, serif; }
.empty-title { display: block; font-size: 29rpx; font-weight: 600; }
.empty-description { display: block; font-size: 23rpx; color: var(--app-color-text-secondary); line-height: 1.8; margin-top: 16rpx; }
.empty-rule { width: 56rpx; height: 2rpx; background: var(--story-mist, var(--app-color-border-strong, rgba(112, 174, 155, 0.35))); margin: 32rpx auto 20rpx; }
.empty-footnote { color: var(--app-color-text-secondary); font-size: 21rpx; letter-spacing: 4rpx; }
.storage-note { text-align: center; padding-top: 20rpx; font-size: 19rpx; color: var(--app-color-text-secondary); }
@media (min-width: 900px) { .keepsake-mask { align-items: center; padding: 24px; } .keepsake-sheet { height: 85vh; max-height: 900px; border-radius: 24px; } }

.search-line, .reader-options, .reader-navigation {
  display: flex;
  gap: 16rpx;
  align-items: center;
  justify-content: space-between;
}
.search-line { margin-bottom: 20rpx; }
.search-input {
  flex: 1;
  min-width: 0;
  height: 76rpx;
  padding: 0 20rpx;
  background: var(--app-color-surface);
  border: 1px solid var(--app-color-border);
  border-radius: 18rpx;
  font-size: 24rpx;
}
.reader-button {
  color: var(--story-readable, var(--app-color-primary-strong));
  background: var(--app-color-primary-soft);
  padding: 0 24rpx;
  border-radius: 18rpx;
  font-size: 24rpx;
  line-height: 76rpx;
}
.reader-options .reader-button { flex: 1; }
.reader-navigation { padding: 12rpx; font-size: 24rpx; color: var(--app-color-text-secondary); }
.reader-navigation .card-action[disabled] { opacity: .4; background: transparent; }
.reader-page {
  padding: 46rpx 34rpx;
  background: var(--app-color-surface);
  border: 1px solid var(--app-color-border);
  border-top: 5rpx solid var(--story-accent, var(--app-color-primary));
  border-radius: 8rpx 8rpx 28rpx 28rpx;
  overflow-wrap: anywhere;
}
.reader-stamp { font-size: 22rpx; letter-spacing: 2rpx; color: var(--app-color-text-secondary); }
.reader-title { display: block; margin: 30rpx 0; font: 600 38rpx/1.45 var(--app-font-serif, serif); }
.reader-rule { width: 68rpx; height: 3rpx; margin-bottom: 28rpx; background: var(--story-mist, var(--app-color-primary)); }
.reader-content { white-space: pre-wrap; font: 30rpx/2 var(--app-font-serif, serif); }
@media (orientation: landscape) and (max-height: 500px) {
  .keepsake-sheet { height: 98vh; padding: 12px 18px; }
  .sheet-top { margin-bottom: 8px; }
  .sheet-title { font-size: 19px; margin-top: 0; }
  .close-button { height: 36px; width: 36px; font-size: 22px; }
  .eyebrow, .storage-note, .reader-navigation { font-size: 12px; }
  .storage-note { padding-top: 6px; }
  .reader-navigation { padding: 0; }
  .reader-navigation .card-action { min-height: 38px; font-size: 14px; }
  .reader-button { line-height: 38px; font-size: 14px; }
  .reader-page { padding: 16px; }
  .reader-content { font-size: 16px; }
  .reader-title { font-size: 20px; margin: 8px 0; }
}

</style>
