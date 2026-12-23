<template>
  <view
    v-if="message"
    class="chat-bubble-wrapper"
    :class="{
      'is-user': isUser,
      'is-ai-continuation': !isUser && !showAvatar,
      'is-entering': animateEntry,
      'has-speaker-accent': !isUser && !!speakerAccent,
    }"
    :style="speakerAccentStyle"
  >
    <AvatarImage
      v-if="!isUser && showAvatar"
      class="avatar"
      :src="avatarUrl"
    />
    <view v-else-if="!isUser" class="avatar-spacer"></view>

    <view class="bubble-content-area">
      <!-- AI 姓名标签 -->
      <view v-if="!isUser && showName" class="name-row">
        <view v-if="speakerAccent" class="name-dot"></view>
        <text class="name-tag">{{ characterName }}</text>
      </view>

      <!-- 消息气泡 -->
      <view
        class="bubble"
        :class="[isUser ? 'user-bubble' : 'ai-bubble']"
        @touchstart="handleTouchStart"
        @touchend="handleTouchEnd"
        @tap="toggleMetaReveal"
        @longpress.stop="handleLongPress"
        @contextmenu.prevent.stop="handleLongPress"
      >

        <!-- AI 的深度思考过程容器 -->
        <ChatThoughtBlock
          v-if="!isUser && hasThought"
          :thought="parsedContent.thought"
          :rendered-thought="renderedThought"
          :is-streaming="message.status === 'streaming'"
          :has-reply="!!parsedContent.reply"
        />

        <!-- 渲染为 Markdown 的 AI 回复内容 -->
        <rich-text
          v-if="!isUser"
          class="markdown-content"
          :nodes="renderedMarkdown"
        />

        <!-- 用户的纯文本内容 -->
        <text v-else class="plain-text">{{ message.content }}</text>

        <!-- 状态指示器（发送中、流式输出中） -->
        <view v-if="message.status === 'sending'" class="status-indicator">
          <view class="dot-typing"></view>
        </view>
        <!-- 流式传输指示器：内容为空时显示思考动画（AI 正在思考），正在生成时显示闪烁光标 -->
        <view v-if="message.status === 'streaming'" class="streaming-indicator">
          <view v-if="!message.content" class="ai-thinking">
            <view class="ai-dot"></view>
            <view class="ai-dot delay-1"></view>
            <view class="ai-dot delay-2"></view>
          </view>
          <view v-else class="cursor-blink"></view>
        </view>
        <view v-if="message.status === 'error'" class="error-row">
          <text class="error-text">发送失败</text>
          <text
            v-if="isUser && (message.id ?? 0) < 0"
            class="retry-link"
            @tap.stop="emit('retry-failed', message)"
          >编辑后重发</text>
        </view>

      </view>

      <!-- AI 候选版本切换器 (Swipe Multi-Replies) -->
      <view
        v-if="!readOnly && !isUser && message.candidates && message.candidates.length > 1"
        class="candidate-pager"
        :class="{ 'is-disabled': isCandidateSwitchLocked }"
        @longpress.stop=""
        @contextmenu.prevent.stop=""
      >
        <view class="pager-btn prev" @tap.stop="switchCandidateVersion(-1)">
          <text class="pager-arrow">‹</text>
        </view>
        <text class="pager-text">{{ (message.active_index ?? 0) + 1 }} / {{ message.candidates.length }}</text>
        <view class="pager-btn next" @tap.stop="switchCandidateVersion(1)">
          <text class="pager-arrow">›</text>
        </view>
      </view>

      <!-- 最新回复常驻操作条 -->
      <ChatActionBar
        v-if="!readOnly && !isUser && isLatestAssistant && message.status === 'done'"
        :items="latestActionItems"
        subtle
        @select="onActionBarSelect"
      />

      <!-- 元数据信息（情绪标签、好感度变动与所使用的模型、语音播报） -->
      <view v-if="!isUser && isMetaVisible" class="meta-area">
        <!-- 语音播报按钮（最新回复已由操作条承载） -->
        <view
          v-if="!readOnly && message.status === 'done' && !isLatestAssistant"
          class="meta-tag tts-btn"
          :class="{ 'is-playing': isPlayingAudio }"
          @tap="playTTS"
        >
          <view v-if="isPlayingAudio" class="waveform">
            <view class="wave-bar bar-1"></view>
            <view class="wave-bar bar-2"></view>
            <view class="wave-bar bar-3"></view>
          </view>
          <image v-else class="tts-icon" src="/static/icons/tts_play.svg" mode="aspectFit" />
          <text class="tts-text">{{ isPlayingAudio ? '播放中' : '朗读' }}</text>
        </view>
        <view v-if="message.emotion_tag" class="meta-tag emotion">
          {{ message.emotion_tag }}
        </view>
        <view v-if="message.affection_change" class="meta-tag affection" :class="{ positive: message.affection_change > 0, negative: message.affection_change < 0 }">
          <text>{{ message.affection_change > 0 ? '+' : '' }}{{ message.affection_change }}</text>
          <image class="affection-heart-icon-bubble" :src="message.affection_change >= 0 ? '/static/icons/meta_heart.svg' : '/static/icons/meta_heart_broken.svg'" mode="aspectFit" />
          <text
            v-if="showAffectionPop"
            class="affection-pop"
            :class="{ negative: message.affection_change < 0 }"
          >{{ message.affection_change > 0 ? '+' : '' }}{{ message.affection_change }} ♥</text>
        </view>
        <view v-if="isMetaRevealed && message.model_used" class="meta-tag model-used">
          {{ message.model_used }}
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref, computed, watch, onUnmounted } from "vue";
import ChatActionBar, { type ChatActionBarItem } from "./ChatActionBar.vue";
import ChatThoughtBlock from "./ChatThoughtBlock.vue";
import { renderChatMarkdown as renderMarkdown } from "@/utils/markdown";
import { createBoundedCache } from "@/utils/chatDisplay";
import {
  parseBubbleContent,
  replaceBubblePlaceholders,
  stripStatusTags,
  stripThoughtTags,
} from "@/utils/chatBubbleContent";
import AvatarImage from "@/components/common/AvatarImage.vue";

export interface ChatSpeakerAccent {
  light: string;
  dark: string;
  soft: string;
}

export interface ChatBubbleMessage {
  id?: number;
  role: "user" | "assistant" | "system";
  content: string;
  reasoning_content?: string | null;
  emotion_tag?: string | null;
  affection_change?: number | null;
  model_used?: string | null;
  status?: "sending" | "streaming" | "done" | "error";
  candidates?: { id: number; content?: string }[];
  active_index?: number;
}

const STREAM_MARKDOWN_RENDER_DELAY = 48;
// 已完成消息的 Markdown 渲染结果按内容键缓存，避免翻页或重排时重复解析。
const markdownCache = createBoundedCache<string>(240);

const props = withDefaults(
  defineProps<{
    message: ChatBubbleMessage;
    avatarUrl?: string;
    characterName?: string;
    showName?: boolean;
    showAvatar?: boolean;
    isLatestAssistant?: boolean;
    animateEntry?: boolean;
    readOnly?: boolean;
    isBusy?: boolean;
    isPlayingAudio?: boolean;
    userNickname?: string;
    speakerAccent?: ChatSpeakerAccent | null;
  }>(),
  {
    avatarUrl: "",
    characterName: "",
    showName: false,
    showAvatar: true,
    isLatestAssistant: false,
    animateEntry: false,
    readOnly: false,
    isBusy: false,
    isPlayingAudio: false,
    userNickname: "",
    speakerAccent: null,
  }
);

const speakerAccentStyle = computed(() => {
  if (!props.speakerAccent || props.message?.role === "user") return undefined;
  return {
    "--speaker-accent": props.speakerAccent.light,
    "--speaker-accent-dark": props.speakerAccent.dark,
    "--speaker-accent-soft": props.speakerAccent.soft,
  };
});

const emit = defineEmits<{
  (e: "longpress-message", message: ChatBubbleMessage): void;
  (e: "retry-failed", message: ChatBubbleMessage): void;
  (e: "copy-message", message: ChatBubbleMessage): void;
  (e: "regenerate-message"): void;
  (e: "play-tts", message: ChatBubbleMessage): void;
  (e: "switch-candidate", payload: { messageId: number; candidateId: number }): void;
}>();

const latestActionItems = computed<ChatActionBarItem[]>(() => [
  { key: "regenerate", label: "重新生成", icon: "/static/icons/drawer_sync.svg", disabled: props.isBusy },
  {
    key: "tts",
    label: props.isPlayingAudio ? "播放中" : "朗读",
    icon: "/static/icons/tts_play.svg",
    waveform: props.isPlayingAudio,
    active: props.isPlayingAudio,
  },
  { key: "copy", label: "复制", icon: "/static/icons/char_list.svg" },
  { key: "more", label: "更多", isMore: true },
]);

const onActionBarSelect = (key: string) => {
  if (key === "regenerate") {
    if (!props.isBusy) emit("regenerate-message");
  } else if (key === "tts") {
    playTTS();
  } else if (key === "copy") {
    emit("copy-message", props.message);
  } else if (key === "more") {
    emit("longpress-message", props.message);
  }
};

// 元数据默认只在最新回复展示；点按其他 AI 气泡可临时展开（含模型名）。
const isMetaRevealed = ref(false);
const isMetaVisible = computed(() => props.isLatestAssistant || isMetaRevealed.value);
const toggleMetaReveal = () => {
  if (isUser.value || props.message?.status === "streaming") return;
  isMetaRevealed.value = !isMetaRevealed.value;
};

// 新回复到达时短暂浮出好感变化；减少动画模式下由全局规则压缩动画，静态标签仍保留。
const AFFECTION_POP_DURATION = 1800;
const showAffectionPop = ref(false);
let affectionPopTimer: ReturnType<typeof setTimeout> | null = null;
watch(
  () => props.message?.status,
  (status, previous) => {
    if (previous !== "streaming" || status !== "done" || !props.message?.affection_change) return;
    if (affectionPopTimer !== null) clearTimeout(affectionPopTimer);
    showAffectionPop.value = true;
    affectionPopTimer = setTimeout(() => {
      affectionPopTimer = null;
      showAffectionPop.value = false;
    }, AFFECTION_POP_DURATION);
  }
);

// 部分移动端 WebView 会为同一次长按先后派发 longpress 和 contextmenu。
// 在气泡这一层合并它们，避免重复震动和重复打开操作菜单。
const LONG_PRESS_DEDUPE_WINDOW = 1000;
let lastLongPressAt = 0;

const handleLongPress = (e?: Event) => {
  if (props.readOnly) return;
  // 阻止 H5 平台上浏览器原生的右键菜单
  if (e) e.preventDefault?.();
  // 仅允许在发送完成或发送失败的消息上执行操作
  if (props.message?.status !== 'sending' && props.message?.status !== 'streaming') {
    const now = Date.now();
    if (now - lastLongPressAt < LONG_PRESS_DEDUPE_WINDOW) return;
    lastLongPressAt = now;

    // vibrateShort（短震动）仅在原生 App 平台可用，H5 平台下直接忽略该调用
    try {
      uni.vibrateShort({
        success: function () {
            console.log('vibrate short success');
        }
      });
    } catch (_) {}
    emit("longpress-message", props.message);
  }
};

// ── Swipe Multi-Replies 逻辑 ──
const touchStartX = ref(0);
const touchStartY = ref(0);

const handleTouchStart = (e: TouchEvent) => {
  if (props.readOnly || isUser.value || !props.message?.candidates || props.message.candidates.length <= 1) return;
  touchStartX.value = e.touches[0].clientX;
  touchStartY.value = e.touches[0].clientY;
};

const handleTouchEnd = (e: TouchEvent) => {
  if (props.readOnly || isUser.value || !props.message?.candidates || props.message.candidates.length <= 1) return;
  const deltaX = e.changedTouches[0].clientX - touchStartX.value;
  const deltaY = e.changedTouches[0].clientY - touchStartY.value;

  if (Math.abs(deltaX) > 60 && Math.abs(deltaY) < 40) {
    if (deltaX > 0) {
      switchCandidateVersion(-1);
    } else {
      switchCandidateVersion(1);
    }
  }
};

const isCandidateSwitchLocked = computed(() =>
  props.isBusy || props.message?.status === "streaming"
);

const switchCandidateVersion = (direction: number) => {
  if (props.readOnly || isCandidateSwitchLocked.value || !props.message?.candidates || props.message.id === undefined) return;
  const len = props.message.candidates.length;
  const currentIdx = props.message.active_index ?? 0;
  let targetIdx = currentIdx + direction;

  if (targetIdx < 0) {
    targetIdx = len - 1;
  } else if (targetIdx >= len) {
    targetIdx = 0;
  }

  const targetCandidate = props.message.candidates[targetIdx];
  if (targetCandidate) {
    try {
      uni.vibrateShort({ success: () => {} });
    } catch (_) {}
    emit("switch-candidate", { messageId: props.message.id, candidateId: targetCandidate.id });
  }
};

const playTTS = () => {
  if (!props.readOnly && props.message?.id) {
    emit("play-tts", props.message);
  }
};

const isUser = computed(() => {
  try {
    return props.message?.role === "user";
  } catch (err) {
    console.error("[ChatBubble] isUser error:", err);
    return false;
  }
});


const hasMeta = computed(() => {
  try {
    return !!(props.message?.emotion_tag || props.message?.affection_change || props.message?.model_used);
  } catch (err) {
    console.error("[ChatBubble] hasMeta error:", err);
    return false;
  }
});

// 替换 {{char}} / {{user}} 占位符
const replacePlaceholders = (text: string) => {
  try {
    return replaceBubblePlaceholders(text, props.characterName, props.userNickname);
  } catch (err) {
    console.error("[ChatBubble] replacePlaceholders error:", err, "text:", text);
    return String(text || "");
  }
};

const parsedContent = computed(() => {
  try {
    return parseBubbleContent({
      content: props.message?.content,
      reasoningContent: props.message?.reasoning_content,
      isUser: isUser.value,
      characterName: props.characterName,
      userNickname: props.userNickname,
    });
  } catch (err) {
    console.error("[ChatBubble] parsedContent error:", err, "message:", props.message);
    const fallback = stripThoughtTags(stripStatusTags(String(props.message?.content || "")));
    return { thought: "", reply: fallback };
  }
});

const hasThought = computed(() => {
  try {
    return !!parsedContent.value.thought;
  } catch (err) {
    console.error("[ChatBubble] hasThought error:", err);
    return false;
  }
});

const renderedMarkdown = ref("");
const renderedThought = ref("");
let markdownRenderTimer: ReturnType<typeof setTimeout> | null = null;

const renderCachedMarkdown = (scope: "reply" | "thought", raw: string): string => {
  if (!raw) return "";
  if (props.message?.status !== "done") return renderMarkdown(raw);
  const key = `${scope}:${props.message.id ?? 0}:${raw}`;
  const hit = markdownCache.get(key);
  if (hit !== undefined) return hit;
  const rendered = renderMarkdown(raw);
  markdownCache.set(key, rendered);
  return rendered;
};

const updateRenderedMarkdown = () => {
  if (markdownRenderTimer !== null) {
    clearTimeout(markdownRenderTimer);
    markdownRenderTimer = null;
  }

  try {
    const replyContent = parsedContent.value.reply;
    renderedMarkdown.value =
      !isUser.value && replyContent
        ? renderCachedMarkdown("reply", String(replyContent))
        : "";

    const thoughtContent = parsedContent.value.thought;
    renderedThought.value = thoughtContent
      ? renderCachedMarkdown("thought", String(thoughtContent))
      : "";
  } catch (err) {
    console.error("[ChatBubble] renderedMarkdown error:", err, "message:", props.message);
    renderedMarkdown.value = "";
    renderedThought.value = "";
  }
};

watch(
  [
    () => parsedContent.value.reply,
    () => parsedContent.value.thought,
    () => props.message?.status,
  ],
  () => {
    if (props.message?.status === "streaming") {
      if (markdownRenderTimer === null) {
        markdownRenderTimer = setTimeout(
          updateRenderedMarkdown,
          STREAM_MARKDOWN_RENDER_DELAY
        );
      }
      return;
    }
    updateRenderedMarkdown();
  },
  { immediate: true }
);

onUnmounted(() => {
  if (markdownRenderTimer !== null) {
    clearTimeout(markdownRenderTimer);
    markdownRenderTimer = null;
  }
  if (affectionPopTimer !== null) {
    clearTimeout(affectionPopTimer);
    affectionPopTimer = null;
  }
});
</script>

<style scoped>
@import "./chatMessage.css";
@import "./chatBubble.css";
</style>
