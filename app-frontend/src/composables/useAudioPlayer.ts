import { ref } from "vue";
import { getBaseUrl, getHeaders } from "@/api/config";
import { generateTTS } from "@/api/chat";
import type { Message } from "@/types/messages";

export type AudioPlayableMessage = Pick<Message, "id" | "content" | "audio_path" | "candidates">;

// 全局单例状态，确保整个应用生命周期中只有一个播放实例与播放状态
const activeAudioMessageId = ref<number | null>(null);
let innerAudioContext: ReturnType<typeof uni.createInnerAudioContext> | null = null;
let activeDownloadTask: UniApp.DownloadTask | null = null;
let synthesizingId: number | null = null;
let playbackVersion = 0;

export function useAudioPlayer() {
  function initAudioContext() {
    if (!innerAudioContext) {
      // #ifdef APP-PLUS || H5 || MP-WEIXIN
      innerAudioContext = uni.createInnerAudioContext();
      // #endif
      if (innerAudioContext) {
        innerAudioContext.onPlay(() => {
          console.log("Audio playing...");
        });
        innerAudioContext.onEnded(() => {
          console.log("Audio finished.");
          activeAudioMessageId.value = null;
        });
        innerAudioContext.onError((err) => {
          console.error("Audio error:", err);
          activeAudioMessageId.value = null;
          uni.showToast({ title: "语音播放失败", icon: "none" });
        });
      }
    }
  }

  function stopMessageTTS(messageId?: number) {
    if (messageId !== undefined && messageId !== synthesizingId && messageId !== activeAudioMessageId.value) return;
    playbackVersion++;
    if (synthesizingId !== null) {
      synthesizingId = null;
      uni.hideLoading();
    }
    if (activeDownloadTask) {
      activeDownloadTask.abort();
      activeDownloadTask = null;
    }
    if (innerAudioContext && activeAudioMessageId.value !== null) {
      innerAudioContext.stop();
      activeAudioMessageId.value = null;
    }
  }

  async function playMessageTTS(message: AudioPlayableMessage) {
    const { id: messageId, content } = message;
    let audioUrl = message.audio_path;

    initAudioContext();
    if (!innerAudioContext) {
      uni.showToast({ title: "您的平台不支持音频播放", icon: "none" });
      return;
    }

    // 如果当前正在播放的就是这条消息，点击则是停止播放
    if (activeAudioMessageId.value === messageId || synthesizingId === messageId) {
      stopMessageTTS();
      return;
    }

    // 同一消息编辑或重新播放后仍会复用 ID，必须同时核对本次播放与原文。
    stopMessageTTS();
    const version = playbackVersion, endpoint = getBaseUrl();
    const current = () => version === playbackVersion && endpoint === getBaseUrl()
      && message.id === messageId && message.content === content;

    // 若音频文件路径不存在，则调用后端接口进行实时语音合成
    if (!audioUrl) {
      synthesizingId = messageId;
      uni.showLoading({ title: "正在合成语音..." });
      try {
        const res = await generateTTS(messageId, content).finally(() => {
          if (version === playbackVersion) {
            synthesizingId = null;
            uni.hideLoading();
          }
        });
        if (!current()) return;
        audioUrl = res.audio_url;
        if (audioUrl) {
          message.audio_path = audioUrl;
          const candidate = message.candidates?.find(c => c.id === messageId && c.content === content);
          if (candidate) candidate.audio_path = audioUrl;
        }
      } catch (e: unknown) {
        if (!current()) return;
        const errMessage = e instanceof Error ? e.message : "语音合成失败";
        uni.showToast({ title: errMessage || "语音合成失败", icon: "none" });
        return;
      }
    }

    if (audioUrl) {
      const baseUrl = endpoint.replace(/\/+$/, "");
      const isAbsoluteUrl = /^https?:\/\//i.test(audioUrl);
      const fullUrl = isAbsoluteUrl
        ? audioUrl
        : `${baseUrl}${audioUrl.startsWith("/") ? "" : "/"}${audioUrl}`;
      const requiresApiKey =
        !isAbsoluteUrl || fullUrl.startsWith(`${baseUrl}/`);
      activeAudioMessageId.value = messageId;

      // 先通过可携带认证头的下载请求获取临时文件，避免把 API Key 放入 URL。
      // 当前后端的 /audio/{filename} 必须使用 X-API-Key 请求头认证。
      activeDownloadTask = uni.downloadFile({
        url: encodeURI(fullUrl),
        header: requiresApiKey ? getHeaders() : {},
        success: (res) => {
          if (!current()) return;
          activeDownloadTask = null;
          if (res.statusCode === 200) {
            // 只有当当前活跃消息仍然是该条消息时才播放（防止下载期间切换或停止了播放）
            const audioContext = innerAudioContext;
            if (activeAudioMessageId.value === messageId && audioContext) {
              audioContext.src = res.tempFilePath;
              audioContext.play();
            }
          } else {
            console.error("Audio download status error:", res.statusCode);
            uni.showToast({ title: "音频下载失败", icon: "none" });
            if (activeAudioMessageId.value === messageId) {
              activeAudioMessageId.value = null;
            }
          }
        },
        fail: (err) => {
          if (!current()) return;
          activeDownloadTask = null;
          if (activeAudioMessageId.value !== messageId) return;
          console.error("Audio download failed:", err);
          uni.showToast({ title: "音频下载失败", icon: "none" });
          activeAudioMessageId.value = null;
        }
      });
    } else {
      uni.showToast({ title: "未获取到有效的语音文件", icon: "none" });
    }
  }

  return {
    activeAudioMessageId,
    playMessageTTS,
    stopMessageTTS,
  };
}
