<template>
  <view class="group-page app-motion-enter" :class="`app-theme-${chatSettingsStore.readingPrefs?.colorTheme || 'system'}`">
    <AppSoftGlow />
    <AppPageHeader title="创建群聊" eyebrow="NEW GROUP" subtitle="为这次相遇选择共同的起点" show-back />
    <scroll-view class="group-scroll" scroll-y>
      <view class="group-content">
        <view class="group-card">
          <text class="group-heading">故事起点</text>
          <text class="group-label">群聊标题</text>
          <input v-model="title" class="group-input" maxlength="50" placeholder="例如：雨夜的边境酒馆" :disabled="locked" aria-label="群聊标题" />
          <text class="group-label">你的昵称</text>
          <input v-model="nickname" class="group-input" maxlength="50" :disabled="locked" aria-label="你的昵称" />
          <text class="group-label">共同设定（选填）</text>
          <textarea v-model="sharedSetting" class="group-textarea" :maxlength="20000" :disabled="locked" placeholder="描述大家此刻共同身处的场景与背景" aria-label="共同设定" />
        </view>

        <view class="group-card">
          <view class="group-row"><text class="group-heading">选择角色</text><text class="group-caption">已选 {{ members.length }}/5</text></view>
          <text class="group-copy">选择 2–5 名角色，同一张角色卡不能重复加入。</text>
          <view v-if="characters.length > 0" class="character-search-box">
            <input
              v-model="searchQuery"
              class="character-search-input"
              type="text"
              confirm-type="search"
              :disabled="locked"
              placeholder="搜索角色名、作者或简介…"
            />
            <view
              v-if="searchQuery"
              class="character-search-clear"
              role="button"
              aria-label="清空搜索"
              @tap="searchQuery = ''"
            >
              <text>×</text>
            </view>
          </view>
          <AppStatusState v-if="loadingCharacters && !characters.length" kind="loading" title="正在读取角色" />
          <AppStatusState v-else-if="characterError && !characters.length" kind="error" title="角色读取失败" :description="characterError" action-label="重新加载" @action="reloadCharacters" />
          <AppStatusState v-else-if="!characters.length" kind="empty" title="还没有角色" description="先到角色库创建角色，再回来邀请他们加入。" />
          <template v-else>
            <view
              v-for="character in filteredCharacters"
              :key="character.id"
              class="character-option"
              :class="{ selected: selected(character.id) }"
              role="checkbox"
              :aria-checked="selected(character.id)"
              :aria-disabled="locked"
              @tap="state.toggleCharacter(character)"
            >
              <AvatarImage class="group-avatar" :src="getAvatarUrl(character.avatar_path || '', 'sm')" />
              <view class="character-copy">
                <view class="character-name-row">
                  <text class="group-label">{{ character.name }}</text>
                  <text v-if="character.creator" class="character-creator">· {{ character.creator }}</text>
                </view>
                <text class="character-description">{{ plainCardText(character.description) || '从角色卡设定开始' }}</text>
              </view>
              <text class="selection-mark">{{ selected(character.id) ? '✓' : '＋' }}</text>
            </view>
            <view v-if="!filteredCharacters.length" class="character-search-empty">
              <text class="group-copy">没有找到与“{{ searchQuery.trim() }}”匹配的角色</text>
              <view class="group-action" role="button" @tap="searchQuery = ''">清空搜索</view>
            </view>
          </template>
          <text v-if="characterError && characters.length" class="group-error">{{ characterError }}</text>
          <view v-if="hasMoreCharacters" class="group-action" role="button" :aria-disabled="loadingCharacters || locked" @tap="moreCharacters">{{ loadingCharacters ? '正在读取…' : '加载更多角色' }}</view>
        </view>

        <view v-for="(member, idx) in members" :key="member.character.id" class="group-card">
          <view class="group-row member-card-head">
            <view class="member-title-wrap">
              <text class="member-slot-pill">成员 {{ idx + 1 }}</text>
              <text class="group-heading">{{ member.character.name }}的起点</text>
            </view>
            <view class="member-head-actions">
              <button
                class="member-order-btn"
                :disabled="locked || idx === 0"
                aria-label="上移成员"
                @tap="state.moveMember(idx, -1)"
              >↑</button>
              <button
                class="member-order-btn"
                :disabled="locked || idx === members.length - 1"
                aria-label="下移成员"
                @tap="state.moveMember(idx, 1)"
              >↓</button>
              <view class="group-action group-danger" role="button" :aria-disabled="locked" @tap="state.toggleCharacter(member.character)">移除</view>
            </view>
          </view>
          <picker :range="modeLabels" :value="member.mode === 'card' ? 0 : 1" :disabled="locked" @change="changeMode(member.character.id, $event)">
            <view class="group-picker">{{ member.mode === 'card' ? '从原卡开始' : '导入单聊快照' }}　⌄</view>
          </picker>
          <template v-if="member.mode === 'card'">
            <text class="group-copy">保留原卡设定，不导入私人对话与记忆。开场白对全体成员可见，保存后固定；请检查人物、场景和私密描写。</text>
            <text v-if="member.loadingGreeting" class="group-copy">正在读取开场…</text>
            <template v-if="member.greetingLoaded">
              <picker :range="member.greetings" range-key="title" :value="member.greetingIndex" :disabled="locked" @change="state.selectGreeting(member, Number($event.detail.value))">
                <view class="group-picker">{{ member.greetings[member.greetingIndex]?.title || '默认开场' }}　⌄</view>
              </picker>
              <textarea v-model="member.greetingContent" class="group-textarea" :maxlength="20000" :disabled="locked" placeholder="预览并编辑开场；清空可跳过" :aria-label="member.character.name + '的公开开场'" />
            </template>
            <text v-if="member.greetingError" class="group-error">{{ member.greetingError }}</text>
            <button v-if="member.greetingError" class="group-action" :disabled="locked || member.loadingGreeting" @tap="state.loadGreetings(member)">重新读取开场</button>
          </template>
          <template v-else>
            <text class="group-copy">导入当前已保存状态与记忆，不插入开场白，等待你的第一条消息。原单聊后续变化不会影响群聊起点。</text>
            <text v-if="member.loadingSources" class="group-copy">正在读取来源故事…</text>
            <picker v-if="member.sources.length" :range="member.sources" range-key="title" :value="sourceIndex(member.character.id)" :disabled="locked || member.loadingSources" @change="selectSource(member.character.id, $event)">
              <view class="group-picker">{{ sourceTitle(member.character.id) }}　⌄</view>
            </picker>
            <text v-else-if="!member.loadingSources && !member.sourceError" class="group-copy">该角色还没有单聊故事，请改为从原卡开始。</text>
            <text v-if="member.sourceError" class="group-error">{{ member.sourceError }}</text>
            <view v-if="member.sourceError || member.hasMoreSources" class="group-action" role="button" :aria-disabled="locked || member.loadingSources" @tap="state.loadSources(member, member.sources.length > 0)">{{ member.sourceError ? '重新读取来源' : '加载更多来源故事' }}</view>
          </template>
        </view>
        <view class="group-notice"><text class="group-copy">{{ supportsSnapshots ? '创建后可进入故事，输入你的第一句台词或行动；共同设定与成员阵容后续仍可在群聊抽屉调整。' : '离线模式仅支持原卡起步与查看，不支持导入单聊快照或生成角色互动。' }}</text></view>
        <text v-if="error" class="group-error" role="alert">{{ error }}</text>
        <text v-else-if="validation" class="group-copy">{{ validation }}</text>
        <AppPrimaryButton label="创建群聊" loading-text="正在创建" :block="true" :loading="submitting" :disabled="locked || !!validation" @tap="state.submit" />
        <view v-if="uncertain" class="group-action" role="button" @tap="backToList">返回故事列表</view>
        <view v-if="created" class="group-action" role="button" @tap="openCreated">查看已创建的群聊</view>
      </view>
    </scroll-view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow, onHide, onUnload } from "@dcloudio/uni-app";
import AppPageHeader from "@/components/common/AppPageHeader.vue";
import AppSoftGlow from "@/components/common/AppSoftGlow.vue";
import AppStatusState from "@/components/common/AppStatusState.vue";
import AppPrimaryButton from "@/components/common/AppPrimaryButton.vue";
import AvatarImage from "@/components/common/AvatarImage.vue";
import { getAvatarUrl } from "@/api/characters";
import { useChatSettingsStore } from "@/store/chatSettingsStore";
import { useGroupSessionCreate } from "@/composables/useGroupSessions";
import { plainCardText } from "@/utils/characterCard";

const chatSettingsStore = useChatSettingsStore();
const state = useGroupSessionCreate(group => uni.redirectTo({ url: `/pages/group/detail?sessionId=${group.session_id}` }));
const { title, nickname, sharedSetting, characters, members, loadingCharacters, hasMoreCharacters,
  characterError, submitting, error, uncertain, created, locked, validation, supportsSnapshots } = state;
const modeLabels = supportsSnapshots ? ["从原卡开始", "导入单聊快照"] : ["从原卡开始"];
const searchQuery = ref("");
const filteredCharacters = computed(() => {
  const keyword = searchQuery.value.trim().toLowerCase();
  if (!keyword) return characters.value;
  return characters.value.filter((char) => {
    const haystack = [char.name || "", char.creator || "", plainCardText(char.description || "")].join(" ").toLowerCase();
    return haystack.includes(keyword);
  });
});

onShow(state.show); onHide(state.hide); onUnload(state.hide);
const selected = (id: number) => members.value.some(member => member.character.id === id);
const reloadCharacters = () => state.loadCharacters();
const moreCharacters = () => { if (!locked.value) void state.loadCharacters(true); };
const changeMode = (id: number, event: { detail: { value: string | number } }) => {
  const member = members.value.find(item => item.character.id === id);
  if (member) state.setMode(member, Number(event.detail.value) === 0 ? "card" : "single_snapshot");
};
const selectSource = (id: number, event: { detail: { value: string | number } }) => {
  if (locked.value) return;
  const member = members.value.find(item => item.character.id === id);
  if (member) member.sourceSessionId = member.sources[Number(event.detail.value)]?.id ?? null;
};
const sourceTitle = (id: number) => {
  const member = members.value.find(item => item.character.id === id);
  return member?.sources.find(source => source.id === member.sourceSessionId)?.title || "请选择来源单聊";
};
const sourceIndex = (id: number) => {
  const member = members.value.find(item => item.character.id === id);
  return Math.max(0, member?.sources.findIndex(source => source.id === member.sourceSessionId) ?? 0);
};
const backToList = () => uni.navigateBack({ fail: () => uni.switchTab({ url: "/pages/index/index" }) });
const openCreated = () => { if (created.value) uni.redirectTo({ url: `/pages/group/detail?sessionId=${created.value.session_id}` }); };
</script>

<style scoped>
@import "./group.css";
.character-search-box {
  position: relative;
  display: flex;
  align-items: center;
  margin-top: 20rpx;
}
.character-search-input {
  width: 100%;
  height: 74rpx;
  padding: 0 64rpx 0 24rpx;
  border: 1px solid var(--app-color-border-strong);
  border-radius: var(--app-radius-sm);
  background-color: var(--app-color-background);
  color: var(--app-color-text-primary);
  font-size: var(--app-font-size-body-sm);
  box-sizing: border-box;
}
.character-search-clear {
  position: absolute;
  right: 14rpx;
  width: 44rpx;
  height: 44rpx;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--app-color-surface-muted);
  color: var(--app-color-text-secondary);
  font-size: 26rpx;
  line-height: 1;
}
.character-search-empty {
  padding: 28rpx 0 8rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8rpx;
}
.character-option {
  display: flex;
  align-items: center;
  gap: 20rpx;
  padding: 20rpx 18rpx;
  margin-top: 16rpx;
  border: 1px solid var(--app-color-border);
  border-radius: var(--app-radius-sm);
  background: var(--app-color-background);
  transition: background-color var(--app-motion-fast, 160ms) ease, border-color var(--app-motion-fast, 160ms) ease, transform var(--app-motion-fast, 160ms) ease;
}
.character-option:active { transform: scale(0.99); }
.character-option.selected { background: var(--app-color-primary-soft); border-color: var(--app-color-primary); }
.character-copy { flex: 1; min-width: 0; }
.character-name-row { display: flex; align-items: baseline; gap: 8rpx; min-width: 0; margin: 0 0 8rpx; }
.character-name-row .group-label { margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex-shrink: 1; min-width: 0; }
.character-creator { flex-shrink: 0; max-width: 45%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: var(--app-font-size-caption); color: var(--app-color-text-secondary); }
.character-description { display: block; color: var(--app-color-text-secondary); font-size: var(--app-font-size-caption); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.selection-mark { color: var(--app-color-primary-strong); font-size: 34rpx; padding: 12rpx; }
.member-card-head { margin-bottom: 12rpx; }
.member-title-wrap { display: flex; align-items: center; gap: 12rpx; min-width: 0; flex: 1; }
.member-slot-pill {
  flex-shrink: 0;
  padding: 4rpx 14rpx;
  border-radius: 999rpx;
  background: var(--app-color-primary-soft);
  color: var(--app-color-primary-strong);
  font-size: 20rpx;
  font-weight: 650;
}
.member-head-actions { display: flex; align-items: center; gap: 8rpx; flex-shrink: 0; }
.member-order-btn {
  margin: 0;
  width: 56rpx;
  height: 56rpx;
  padding: 0;
  line-height: 56rpx;
  border-radius: 50%;
  border: 1px solid var(--app-color-border-strong);
  background: var(--app-color-surface-muted);
  color: var(--app-color-text-primary);
  font-size: 24rpx;
  font-weight: 650;
}
.member-order-btn::after { border: 0; }
.member-order-btn[disabled] { opacity: 0.35; }
</style>
