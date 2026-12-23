<template>
  <view
    class="page-container app-motion-enter"
    :style="hasCustomPalette ? paletteStyle : undefined"
    :class="[
      `font-${chatSettingsStore.readingPrefs.fontScale}`,
      `family-${chatSettingsStore.readingPrefs.fontFamily || 'sans'}`,
      `spacing-${chatSettingsStore.readingPrefs.lineSpacing}`,
      `style-${chatSettingsStore.readingPrefs.bubbleStyle}`,
      `theme-${chatSettingsStore.readingPrefs.colorTheme}`,
      `app-theme-${chatSettingsStore.readingPrefs.colorTheme}`,
      {
        'is-android': isAndroid,
        'is-immersive': isImmersive && !isSplitStage,
        'is-split-stage': isSplitStage,
        'is-portrait-only': isImmersive && isPortraitOnly,
        'has-character-palette': hasCustomPalette,
      },
    ]"
  >
    <SeasonScene v-if="!isImmersive" quiet />
    <ChatSceneBackground :src="characterBackgroundUrl" :immersive="isImmersive && !isSplitStage" :wide="isWideScreen" @unavailable="onPortraitUnavailable" />

    <!-- App 端流式传输通信桥梁 (仅 APP-PLUS 环境下有效) -->
    <!-- #ifdef APP-PLUS -->
    <ChatStreamBridge :request="localStreamRequest" @message="onBridgeMessage" />
    <!-- #endif -->
    <ChatPortraitStage
      v-if="isSplitStage"
      :src="characterBackgroundUrl"
      :title="personaStore.characterName || '未选角色'"
      :subtitle="personaStore.currentMood || '在线'"
      :affection-score="personaStore.currentPersona ? personaStore.affectionScore : undefined"
      can-expand
      @unavailable="onPortraitUnavailable"
      @expand="isPortraitOnly = true"
    />

    <!-- 立绘独占欣赏模式：隐藏顶部栏与对话区，点击任意处恢复 -->
    <view
      v-if="isImmersive && isPortraitOnly"
      class="portrait-only-overlay"
      @tap="isPortraitOnly = false"
    >
      <view class="portrait-exit-pill">
        <text class="portrait-exit-text">返回对话</text>
      </view>
    </view>

    <view class="chat-stage-right">
      <ChatHeader
        :character-name="personaStore.characterName"
        :current-mood="personaStore.currentMood"
        :affection-score="personaStore.currentPersona ? personaStore.affectionScore : undefined"
        :avatar-url="characterAvatarUrl"
        :is-android="isAndroid"
        :is-faded="isHeaderFaded"
        :show-portrait-toggle="isImmersive && !isSplitStage"
        :show-keepsake="currentSessionId !== null && !isInitLoading"
        :keepsake-count="keepsakes.length"
        @back="goBack"
        @open-status="isStatusPanelOpen = true"
        @open-keepsake="isKeepsakeOpen = true"
        @toggle-portrait-view="isPortraitOnly = true"
      />

    <view class="chat-workspace">
      <view class="chat-conversation">
        <ChatMessageList
          :messages="chatStore.messages"
          :avatar-url="characterAvatarUrl"
          :character-name="personaStore.characterName"
          :user-nickname="personaStore.userNickname"
          :is-busy="chatStore.isLoading"
          :active-audio-message-id="activeAudioMessageId"
          :scroll-top="scrollTop"
          :scroll-into-view-id="scrollIntoViewId"
          :scroll-with-animation="scrollWithAnimation"
          :show-jump-button="!isPinnedToBottom && chatStore.messages.length > 0"
          :has-unread="hasUnreadBelow"
          :maintain-scroll-position="maintainScrollPosition"
          @load-more="onLoadMore"
          @longpress-message="onMessageLongPress"
          @retry-failed="onRetryFailed"
          @copy-message="copyMessageContent"
          @regenerate-message="regenerateLatestReply"
          @play-tts="playMessageTTS"
          @switch-candidate="onSwitchCandidate"
          @scroll-metrics="onScrollMetrics"
          @jump-to-bottom="onJumpToBottom"
        />

        <ChatComposer
          v-model="inputText"
          :use-reasoning="chatSettingsStore.useReasoning"
          :model-summary="chatSettingsStore.modelSummary"
          :is-focused="isInputFocused"
          :is-android="isAndroid"
          :keyboard-height="keyboardHeight"
          :wrapper-style="inputWrapperStyle"
          :is-generating="chatStore.isLoading"
          :character-name="personaStore.characterName"
          @open-model-settings="isModelSettingsOpen = true"
          @focus-change="isInputFocused = $event"
          @line-change="scrollToBottom"
          @send="onSend"
        />
      </view>
    </view>
    </view>

    <StoryKeepsakeSheet v-if="isKeepsakeOpen" :cards="keepsakes" :character-name="personaStore.characterName"
      :avatar-url="characterAvatarUrl" :palette-id="paletteId" :has-custom-palette="hasCustomPalette"
      @close="isKeepsakeOpen = false" @palette="selectPalette" @clear-palette="clearPalette"
      @rename="renameKeepsake" @remove="removeKeepsake" />
    <GenerationSettingsSheet :is-open="isModelSettingsOpen" @close="isModelSettingsOpen = false" />

    <EditMessageModal
      v-model="editMessageContent"
      :is-open="editingMessageId !== null"
      :is-android="isAndroid"
      :is-saving="isSavingEdit"
      :error="editError"
      @cancel="cancelEdit"
      @save="saveEdit"
    />

    <AppActionSheet
      :is-open="actionSheetMessage !== null"
      :items="actionSheetItems"
      :is-android="isAndroid"
      title="消息操作"
      @select="selectActionSheetItem"
      @close="closeActionSheet"
    />

    <AppActionSheet
      :is-open="branchActionTarget !== null"
      :items="branchActionItems"
      :is-android="isAndroid"
      :title="branchActionTarget?.title || '分支操作'"
      @select="onBranchActionSelect"
      @close="branchActionTarget = null"
    />

    <RenameSessionModal
      :is-open="renamingBranchTarget !== null"
      :title="renamingBranchTarget?.title || ''"
      heading="重命名分支"
      placeholder="请输入新标题..."
      :saving="isRenamingBranch"
      @close="renamingBranchTarget = null"
      @save="submitBranchRename"
    />

    <AppConfirmModal
      :is-open="pendingConfirm !== null || confirmState.isOpen"
      :title="pendingConfirm ? pendingConfirm.title : confirmState.title"
      :content="pendingConfirm ? pendingConfirm.content : confirmState.content"
      :confirm-text="pendingConfirm ? pendingConfirm.confirmText : confirmState.confirmText"
      :cancel-text="pendingConfirm ? '取消' : confirmState.cancelText"
      :show-cancel="pendingConfirm ? true : confirmState.showCancel"
      :tone="pendingConfirm ? pendingConfirm.tone : confirmState.tone"
      :is-android="isAndroid"
      @confirm="onChatConfirm"
      @cancel="onChatCancel"
    />

    <!-- 记忆与微观认知状态右侧抽屉面板 -->
    <SingleChatDrawer
      v-if="isStatusPanelOpen"
      :isOpen="isStatusPanelOpen"
      :sessionId="currentSessionId"
      :background-mode="backgroundMode"
      @close="isStatusPanelOpen = false"
      @update:background-mode="updateBackgroundMode"
      @portrait-changed="refreshPortrait"
      @delete-session="deleteCurrentSession"
      @open-branch-tree="openBranchTree"
      @open-memory-view="isStatusPanelOpen = false; isMemoryPanelOpen = true"
      @open-prompt-preview="openPromptPreview"
    />

    <!-- 向量记忆管理弹窗 -->
    <MemoryManagerModal
      v-if="isMemoryPanelOpen"
      :isOpen="isMemoryPanelOpen"
      :sessionId="currentSessionId"
      @close="isMemoryPanelOpen = false"
    />

    <!-- 平行时空分支树全屏遮罩面板 -->
    <BranchTreePanel
      v-if="isBranchTreeOpen"
      :isOpen="isBranchTreeOpen"
      :isLoading="isBranchTreeLoading"
      :sessions="sessionsList"
      :currentSessionId="currentSessionId"
      @close="isBranchTreeOpen = false"
      @tap-node="switchSession"
      @longpress-node="handleTreeNodeLongpress"
      @branch-node="handleTreeNodeBranch"
    />

    <!-- 新建分支故事对话框 -->
    <NewSessionModal
      v-if="isNewBranchModalOpen"
      :isOpen="isNewBranchModalOpen"
      :show-greetings="activeParentSessionId === null"
      :first-mes="personaStore.activeCharacter?.first_mes"
      :alternate-greetings="(personaStore.activeCharacter?.extensions?.alternate_greetings as string[] | undefined)"
      :character-id="personaStore.activeCharacter?.id"
      :character-name="personaStore.characterName"
      @close="isNewBranchModalOpen = false"
      @confirm="startNewBranch"
    />

    <!-- 提示词预览弹窗 -->
    <PromptPreviewModal
      v-if="isPromptPreviewOpen"
      :isOpen="isPromptPreviewOpen"
      :messages="compiledPromptMessages"
      :tokenEstimate="compiledPromptTokenEstimate"
      @close="isPromptPreviewOpen = false"
    />
  </view>
</template>

<script setup lang="ts">
// #ifdef APP-PLUS
import ChatStreamBridge from "@/components/chat/ChatStreamBridge.vue";
// #endif
import { ref, computed, watch } from "vue";
import { onLoad, onUnload, onShow, onHide, onResize } from "@dcloudio/uni-app";
import { useChatStore } from "@/store/chatStore";
import { usePersonaStore } from "@/store/personaStore";
import { useChatSettingsStore } from "@/store/chatSettingsStore";
import { 
  createSession, 
  deleteSession, 
  getAllSessions,
  updateSessionTitle, 
  getCompiledPrompt
} from "@/api/sessions";
import SeasonScene from "@/components/common/SeasonScene.vue";
import ChatSceneBackground from "@/components/chat/ChatSceneBackground.vue";
import ChatPortraitStage from "@/components/chat/ChatPortraitStage.vue";
import ChatHeader from "@/components/chat/ChatHeader.vue";
import ChatMessageList from "@/components/chat/ChatMessageList.vue";
import GenerationSettingsSheet from "@/components/chat/GenerationSettingsSheet.vue";
import ChatComposer from "@/components/chat/ChatComposer.vue";
import EditMessageModal from "@/components/chat/EditMessageModal.vue";
import SingleChatDrawer from "@/components/chat/SingleChatDrawer.vue";
import MemoryManagerModal from "@/components/chat/MemoryManagerModal.vue";
import PromptPreviewModal from "@/components/chat/PromptPreviewModal.vue";
import BranchTreePanel from "@/components/chat/BranchTreePanel.vue";
import NewSessionModal from "@/components/common/NewSessionModal.vue";
import AppActionSheet, { type ActionSheetItem } from "@/components/common/AppActionSheet.vue";
import AppConfirmModal from "@/components/common/AppConfirmModal.vue";
import RenameSessionModal from "@/components/common/RenameSessionModal.vue";
import { useConfirmDialog } from "@/composables/useConfirmDialog";
import { getAvatarUrl, DEFAULT_AVATAR_URL } from "@/api/characters";
import { shouldFadeHeaderOnScroll, type ScrollMetrics } from "@/utils/chatDisplay";
import { useChatScroll } from "@/composables/useChatScroll";
import { useChatStreamBridge } from "@/composables/useChatStreamBridge";
import { useAudioPlayer } from "@/composables/useAudioPlayer";
import { useChatMessageActions } from "@/composables/useChatMessageActions";
import StoryKeepsakeSheet from "@/components/chat/StoryKeepsakeSheet.vue";
import { useStoryKeepsakes } from "@/composables/useStoryKeepsakes";
import { usePortraitSelection } from "@/composables/usePortraitSelection";
import { getBaseUrl } from "@/api/config";
import { loadChatDraft, saveChatDraft, clearChatDraft } from "@/utils/chatDrafts";
import type { TokenEstimate } from "@/api/sessions";
import type { BranchSession, BranchTreeSession } from "@/types/chat";
import type { ChatMessage } from "@/store/chatStore";

// 状态存储与 Composable 挂载
const chatStore = useChatStore();
const personaStore = usePersonaStore();
const chatSettingsStore = useChatSettingsStore();
const { activeAudioMessageId, playMessageTTS } = useAudioPlayer();
const isModelSettingsOpen = ref(false);
onShow(() => { void chatSettingsStore.refreshModels(); });
const {
  scrollTop,
  scrollIntoViewId,
  scrollWithAnimation,
  keyboardHeight,
  isAndroid,
  isPinnedToBottom,
  hasUnreadBelow,
  scrollToBottom,
  pinToBottom,
  followNewContent,
  updateScrollMetrics,
  resetPinState,
  triggerPhasedScroll,
  maintainScrollPosition,
} = useChatScroll();
const {
  localStreamRequest,
  onBridgeMessage,
  resetStreamBridge,
} = useChatStreamBridge();

// 状态变量与视图状态
const currentSessionId = ref<number | null>(null);
const {
  cards: keepsakes, paletteId, hasCustomPalette, paletteStyle, isOpen: isKeepsakeOpen,
  save: saveKeepsake, rename: renameKeepsake, remove: removeKeepsake, selectPalette, clearPalette,
} = useStoryKeepsakes(currentSessionId, () => personaStore.activeCharacter?.id);
const { selection: portraitSelection, refresh: refreshPortrait, dispose: disposePortrait } = usePortraitSelection(
  () => currentSessionId.value,
  () => `${chatStore.isLoading}:${chatStore.messages.map(message => message.id).join(',')}`,
);
onShow(() => { void refreshPortrait(); });
const inputText = ref("");
const isInputFocused = ref(false);
const isWideScreen = ref(uni.getSystemInfoSync().windowWidth >= 900);
onResize(({ size }) => {
  if (size) isWideScreen.value = size.windowWidth >= 900;
});
const isStatusPanelOpen = ref(false);
const isMemoryPanelOpen = ref(false);
const isInitLoading = ref(true);
const isHistoryLoading = ref(false);
type ChatBackgroundMode = "clean" | "character";

const CHAT_BACKGROUND_STORAGE_PREFIX = "chat_background_mode:";
const backgroundMode = ref<ChatBackgroundMode>("character");

const getBackgroundStorageKey = (sessionId: number) =>
  `${CHAT_BACKGROUND_STORAGE_PREFIX}${sessionId}`;

const readBackgroundMode = (sessionId: number): ChatBackgroundMode => {
  try {
    return uni.getStorageSync(getBackgroundStorageKey(sessionId)) === "clean"
      ? "clean"
      : "character";
  } catch {
    return "character";
  }
};

const saveBackgroundMode = (
  sessionId: number,
  mode: ChatBackgroundMode
) => {
  try {
    uni.setStorageSync(getBackgroundStorageKey(sessionId), mode);
  } catch (error) {
    console.warn("[chat.vue] Failed to save chat background preference:", error);
  }
};

const clearBackgroundMode = (sessionId: number) => {
  try {
    uni.removeStorageSync(getBackgroundStorageKey(sessionId));
  } catch (error) {
    console.warn("[chat.vue] Failed to clear chat background preference:", error);
  }
};

const updateBackgroundMode = (mode: ChatBackgroundMode) => {
  backgroundMode.value = mode;
  if (currentSessionId.value !== null) {
    saveBackgroundMode(currentSessionId.value, mode);
  }
};

// 软键盘高度自适应控制样式
const inputWrapperStyle = computed(() => {
  if (keyboardHeight.value > 0) {
    return {
      paddingBottom: "14rpx",
    };
  }
  return {};
});

const {
  editingMessageId,
  editMessageContent,
  editError,
  isSavingEdit,
  actionSheetMessage,
  actionSheetItems,
  pendingConfirm,
  onMessageLongPress,
  selectActionSheetItem,
  closeActionSheet,
  confirmPendingAction,
  cancelPendingConfirm,
  copyMessageContent,
  regenerateLatestReply,
  cancelEdit,
  saveEdit,
} = useChatMessageActions(currentSessionId, async () => { pinToBottom(); },
  message => saveKeepsake(message, message.role === "user" ? personaStore.userNickname || "我" : personaStore.characterName || "角色"));

let activeDraftSessionId: number | null = null;
let activeDraftServer = "";
let hydratingDraft = false;

const hydrateDraft = (sessionId: number) => {
  activeDraftSessionId = sessionId;
  activeDraftServer = getBaseUrl();
  hydratingDraft = true;
  inputText.value = loadChatDraft("single", sessionId, activeDraftServer);
  hydratingDraft = false;
};

watch(
  inputText,
  (value) => {
    if (hydratingDraft || activeDraftSessionId === null || activeDraftServer !== getBaseUrl()) return;
    saveChatDraft("single", activeDraftSessionId, value, activeDraftServer);
  },
  { flush: "sync" }
);

watch(() => chatStore.activeSessionId, (id) => {
  if (id === null) {
    currentSessionId.value = null;
    activeDraftSessionId = null;
    activeDraftServer = "";
  }
}, { flush: "sync" });

// 平行宇宙时空树的状态变量
const isBranchTreeOpen = ref(false);
const isBranchTreeLoading = ref(false);
const sessionsList = ref<BranchSession[]>([]);
const isNewBranchModalOpen = ref(false);
const activeParentSessionId = ref<number | null>(null);
const branchActionTarget = ref<BranchTreeSession | null>(null);
const renamingBranchTarget = ref<BranchTreeSession | null>(null);
const isRenamingBranch = ref(false);
const { confirmState, confirm, handleConfirm, handleCancel, resetConfirm } = useConfirmDialog();

const branchActionItems: ReadonlyArray<ActionSheetItem> = [
  { key: "rename", label: "重命名分支", icon: "/static/icons/char_pencil.svg" },
  { key: "delete", label: "删除分支", icon: "/static/icons/drawer_trash.svg", danger: true },
];

const onChatConfirm = () => {
  if (pendingConfirm.value) {
    void confirmPendingAction();
    return;
  }
  handleConfirm();
};

const onChatCancel = () => {
  if (pendingConfirm.value) {
    cancelPendingConfirm();
    return;
  }
  handleCancel();
};

onHide(() => {
  branchActionTarget.value = null;
  renamingBranchTarget.value = null;
  cancelPendingConfirm();
  resetConfirm();
});

// 提示词预览状态
const isPromptPreviewOpen = ref(false);
const compiledPromptMessages = ref<{ role: string; content: string }[]>([]);
const compiledPromptTokenEstimate = ref<TokenEstimate | null>(null);

const openPromptPreview = async () => {
  isStatusPanelOpen.value = false;
  if (currentSessionId.value === null) return;
  try {
    uni.showLoading({ title: "正在组装提示词..." });
    const res = await getCompiledPrompt(currentSessionId.value, personaStore.userNickname);
    compiledPromptMessages.value = res.messages;
    compiledPromptTokenEstimate.value = res.token_estimate || null;
    isPromptPreviewOpen.value = true;
  } catch (e) {
    console.error("Failed to load compiled prompt", e);
    uni.showToast({ title: "获取提示词失败", icon: "none" });
  } finally {
    uni.hideLoading();
  }
};

const loadSessionsList = async () => {
  if (!personaStore.activeCharacter) return;
  isBranchTreeLoading.value = true;
  try {
    const res = await getAllSessions(personaStore.activeCharacter.id);
    const decorated = res.sessions.map((session) => ({
      ...session,
      lastMessage: session.last_message?.content
        ? session.last_message.content.replace(/\s+/g, " ").trim()
        : "",
      lastMessageTime: session.last_message?.created_at || session.updated_at
    }));
    sessionsList.value = decorated;
  } catch (e) {
    console.error("Failed to load sessions for character", e);
  } finally {
    isBranchTreeLoading.value = false;
  }
};

const openBranchTree = async () => {
  isStatusPanelOpen.value = false;
  isBranchTreeOpen.value = true;
  await loadSessionsList();
};

const switchSession = async (session: Pick<BranchSession, "id">) => {
  isBranchTreeOpen.value = false;
  currentSessionId.value = session.id;
  hydrateDraft(session.id);
  backgroundMode.value = readBackgroundMode(session.id);
  isInitLoading.value = true;
  resetPinState();
  scrollWithAnimation.value = false;
  
  try {
    await Promise.all([
      personaStore.loadSessionDetail(session.id),
      chatStore.loadHistory(session.id)
    ]);
  } catch (err) {
    console.error("[chat.vue] switchSession Promise.all failed with error:", err);
  }
  
  setTimeout(() => {
    scrollToBottom();
    setTimeout(() => {
      scrollWithAnimation.value = true;
    }, 100);
  }, 100);
  isInitLoading.value = false;
};

const handleTreeNodeBranch = (session: Pick<BranchSession, "id">) => {
  activeParentSessionId.value = session.id;
  isNewBranchModalOpen.value = true;
};

const startNewBranch = async (payload: { title: string; greeting_index: number | null }) => {
  if (!personaStore.activeCharacter) return;
  try {
    uni.showLoading({ title: '正在开启故事...' });
    const res = await createSession({
      character_id: personaStore.activeCharacter.id,
      parent_session_id: activeParentSessionId.value,
      title: payload.title,
      greeting_index: payload.greeting_index !== null ? payload.greeting_index : undefined
    });
    if (activeParentSessionId.value !== null) {
      chatSettingsStore.inheritSession(activeParentSessionId.value, res.session_id);
      saveBackgroundMode(
        res.session_id,
        readBackgroundMode(activeParentSessionId.value)
      );
    }
    uni.hideLoading();
    isNewBranchModalOpen.value = false;
    // 闪切到新创建的平行宇宙会话
    await switchSession({ id: res.session_id });
    uni.showToast({ title: '已跳转至新平行宇宙', icon: 'success' });
  } catch (e) {
    uni.hideLoading();
    uni.showToast({ title: '开启新平行故事失败', icon: 'none' });
  }
};

const handleTreeNodeLongpress = (session: BranchTreeSession) => {
  try {
    uni.vibrateShort({ success: () => {} });
  } catch (_) {}
  branchActionTarget.value = session;
};

const onBranchActionSelect = async (key: string) => {
  const session = branchActionTarget.value;
  branchActionTarget.value = null;
  if (!session) return;

  if (key === "rename") {
    renamingBranchTarget.value = session;
    return;
  }
  if (key !== "delete") return;
  const confirmed = await confirm({
    title: "删除宇宙分支",
    content: "确定要删除此平行世界故事线吗？该人格的所有记忆将被抹去。",
    confirmText: "删除分支",
    tone: "danger",
  });
  if (!confirmed) return;
  try {
    await deleteSession(session.id);
    clearBackgroundMode(session.id);
    clearChatDraft("single", session.id);
    chatSettingsStore.removeSession(session.id);
    // 如果删除的是当前会话，需要退回到会话列表首页
    if (session.id === currentSessionId.value) {
      uni.showToast({ title: "当前会话已删除", icon: "none" });
      setTimeout(() => {
        uni.switchTab({ url: "/pages/index/index" });
      }, 1500);
    } else {
      await loadSessionsList();
      uni.showToast({ title: "删除成功", icon: "success" });
    }
  } catch (error) {
    const message = error instanceof Error ? error.message : "删除失败";
    uni.showToast({ title: message, icon: "none" });
  }
};

const submitBranchRename = async (nextTitle: string) => {
  const target = renamingBranchTarget.value;
  if (!target || isRenamingBranch.value) return;
  const trimmed = nextTitle.trim();
  if (!trimmed) return;
  isRenamingBranch.value = true;
  try {
    await updateSessionTitle(target.id, trimmed);
    renamingBranchTarget.value = null;
    await loadSessionsList();
    uni.showToast({ title: "重命名成功", icon: "success" });
  } catch {
    uni.showToast({ title: "重命名失败", icon: "none" });
  } finally {
    isRenamingBranch.value = false;
  }
};

// 监听输入框焦点以触底滚动
watch(isInputFocused, (focused) => {
  if (focused) {
    triggerPhasedScroll();
  }
});

onLoad(async (options) => {
  if (options && options.sessionId) {
    const sId = parseInt(options.sessionId, 10);
    currentSessionId.value = sId;
    hydrateDraft(sId);
    backgroundMode.value = readBackgroundMode(sId);
    
    isInitLoading.value = true;
    scrollWithAnimation.value = false;
    
    try {
      await Promise.all([
        personaStore.loadSessionDetail(sId),
        chatStore.loadHistory(sId)
      ]);
    } catch (err) {
      console.error("[chat.vue] Promise.all failed with error:", err);
    }
    
    // 延迟以确保组件在端侧 DOM 挂载和计算高度完毕后再置底
    setTimeout(() => {
      scrollToBottom();
      setTimeout(() => {
        scrollWithAnimation.value = true;
        isInitLoading.value = false;
      }, 100);
    }, 250);
  } else {
    console.warn("[chat.vue] onLoad triggered but options.sessionId is missing or empty!");
  }
});

onUnload(() => {
  activeDraftSessionId = null;
  activeDraftServer = '';
  branchActionTarget.value = null;
  renamingBranchTarget.value = null;
  cancelPendingConfirm();
  resetConfirm();
  disposePortrait();
  console.log("[chat.vue] onUnload page - resetting chatStore");
  chatStore.$reset();
  personaStore.cancelSessionLoad();
  resetStreamBridge();
});

const goBack = () => {
  const pages = getCurrentPages();
  if (pages.length > 1) {
    uni.navigateBack();
  } else {
    uni.switchTab({
      url: "/pages/index/index"
    });
  }
};

// 新消息到达：停留在底部时跟随，用户上翻阅读时只显示“新回复”浮标
watch(() => chatStore.messages.length, () => {
  if (isInitLoading.value || isHistoryLoading.value) return;
  followNewContent();
});

// 流式输出（含思考过程展开）时，使用节流控制置底并临时关闭动画以防卡顿
watch(
  [
    () => chatStore.streamingText,
    () => chatStore.lastAssistantMessage?.reasoning_content,
  ],
  () => {
    if (isInitLoading.value) return;
    scrollWithAnimation.value = false;
    followNewContent(true);
  }
);

// 对话彻底结束或状态变动时置底
watch(() => chatStore.isLoading, (loading) => {
  if (isInitLoading.value || isHistoryLoading.value) return;
  if (!loading) {
    scrollWithAnimation.value = true;
    followNewContent();
  }
});

const onJumpToBottom = () => {
  scrollWithAnimation.value = true;
  pinToBottom();
};

const onSwitchCandidate = async (payload: { messageId: number; candidateId: number }) => {
  const result = await chatStore.switchActiveCandidate(payload.messageId, payload.candidateId);
  if (result.status === "error") {
    uni.showToast({ title: result.message || "切换失败", icon: "none" });
  }
};

const onSend = async () => {
  const text = inputText.value.trim();
  if (!text || chatStore.isLoading || currentSessionId.value === null || chatStore.activeSessionId !== currentSessionId.value) return;

  inputText.value = "";
  clearChatDraft('single', currentSessionId.value);
  chatStore.sendChatMessage(currentSessionId.value, text);
  pinToBottom();
};

// 失败消息“编辑后重发”：只回填输入框，不自动重新提交。
const onRetryFailed = async (message: ChatMessage) => {
  if (chatStore.isLoading) {
    uni.showToast({ title: "请等待当前回复结束", icon: "none" });
    return;
  }
  const sessionId = currentSessionId.value;
  const restore = () => {
    if (sessionId === null || sessionId !== currentSessionId.value || chatStore.activeSessionId !== sessionId) return;
    const content = chatStore.discardFailedMessage(message.clientId);
    if (content === null) return;
    inputText.value = content;
  };
  const draft = inputText.value.trim();
  if (!draft || draft === message.content.trim()) {
    restore();
    return;
  }
  const confirmed = await confirm({
    title: "替换草稿",
    content: "输入框中已有内容，是否用失败的消息替换？",
    confirmText: "替换",
  });
  if (confirmed) restore();
};

const characterAvatarUrl = computed(() =>
  getAvatarUrl(personaStore.activeCharacter?.avatar_path || "", "sm")
);
const characterBackgroundUrl = computed(() =>
  getAvatarUrl(portraitSelection.value?.image_path || personaStore.activeCharacter?.avatar_path || "")
);
const portraitLoadFailed = ref(false);
const hasPortrait = computed(() =>
  !!(portraitSelection.value?.image_path || personaStore.activeCharacter?.avatar_path) &&
  characterBackgroundUrl.value !== DEFAULT_AVATAR_URL &&
  !portraitLoadFailed.value
);
watch(characterBackgroundUrl, () => { portraitLoadFailed.value = false; });
const isImmersive = computed(() => backgroundMode.value === 'character' && hasPortrait.value);
const isSplitStage = computed(() => isImmersive.value && isWideScreen.value && !isPortraitOnly.value);

// 沉浸模式下阅读滚动时淡化顶部栏，上滑或回到顶部附近自动恢复；支持一键进入立绘独占模式。
const isHeaderFaded = ref(false);
const isPortraitOnly = ref(false);
let lastScrollTop = 0;
watch([isImmersive, currentSessionId], () => {
  isHeaderFaded.value = false;
  isPortraitOnly.value = false;
  lastScrollTop = 0;
});
const onScrollMetrics = (metrics: ScrollMetrics) => {
  updateScrollMetrics(metrics);
  if (isInitLoading.value || isHistoryLoading.value) {
    lastScrollTop = metrics.scrollTop;
    return;
  }
  isHeaderFaded.value = shouldFadeHeaderOnScroll({
    currentHidden: isHeaderFaded.value,
    scrollTop: metrics.scrollTop,
    previousScrollTop: lastScrollTop,
    isImmersive: isImmersive.value,
  });
  lastScrollTop = metrics.scrollTop;
};
const onPortraitUnavailable = (event: Event) => {
  const target = event.currentTarget as unknown as { dataset?: { source?: string } } | null;
  if (target?.dataset?.source === characterBackgroundUrl.value) {
    portraitLoadFailed.value = true;
  }
};



// 删除当前会话
const deleteCurrentSession = async () => {
  if (currentSessionId.value === null) return;
  const targetSessionId = currentSessionId.value;
  const confirmed = await confirm({
    title: "删除会话",
    content: "确定要删除此会话吗？所有聊天记录与记忆数据将无法找回。",
    confirmText: "删除会话",
    tone: "danger",
  });
  if (!confirmed || currentSessionId.value !== targetSessionId) return;
  try {
    uni.showLoading({ title: "正在删除..." });
    await deleteSession(targetSessionId);
    clearBackgroundMode(targetSessionId);
    clearChatDraft("single", targetSessionId);
    chatSettingsStore.removeSession(targetSessionId);
    uni.hideLoading();
    isStatusPanelOpen.value = false;
    uni.navigateBack();
  } catch (e) {
    uni.hideLoading();
    uni.showToast({ title: "删除失败，请重试", icon: "none" });
    console.error(e);
  }
};

const onLoadMore = async () => {
  if (chatStore.isLoading || chatStore.messages.length === 0) return;
  
  isHistoryLoading.value = true;
  try {
    const oldestMsg = chatStore.messages[0];
    const oldestClientId = oldestMsg ? oldestMsg.clientId : null;
    
    const hasMore = await chatStore.loadMoreHistory();
    if (hasMore && oldestClientId) {
      await maintainScrollPosition(oldestClientId);
    }
  } catch (err) {
    console.error("[chat.vue] onLoadMore failed with exception:", err);
  } finally {
    setTimeout(() => {
      isHistoryLoading.value = false;
    }, 300);
  }
};

</script>

<style scoped src="./chat.css"></style>
