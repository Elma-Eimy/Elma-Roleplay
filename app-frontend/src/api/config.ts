/**
 * api/config.ts
 * 统一的 API 全局配置 — 从环境变量读取或默认回退到本地开发服务器。
 */

import { notifyServerChange } from "../utils/connectionEvents";
import type { CharacterDetail } from "../types/characters";
import type { GroupSessionDetail, GroupRound } from "../types/groupSessions";
import type { MemoryChunk } from "../types/memories";
import type { Message } from "../types/messages";
import type { SessionDetail } from "../types/sessions";
import type { LorebookDetail } from "./lorebooks";

declare const __GROUP_PREVIEW__: boolean;

function groupPreviewOrigin(): string | null {
  // #ifdef H5
  if (typeof __GROUP_PREVIEW__ !== "undefined" && __GROUP_PREVIEW__) return window.location.origin;
  // #endif
  return null;
}

// 动态获取及保存 API 基础 URL 逻辑，方便在部署时 runtime 修改端口及地址
export function getSavedBaseUrl(): string {
  const preview = groupPreviewOrigin();
  if (preview) return preview;
  try {
    const saved = uni.getStorageSync("api_base_url");
    if (saved) return saved;
  } catch (e) {}
  return import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
}

export function getBaseUrl(): string {
  return getSavedBaseUrl();
}

export function setSavedBaseUrl(newUrl: string) {
  if (groupPreviewOrigin()) throw new Error("隔离预览固定使用当前地址");
  const previousUrl = getSavedBaseUrl().replace(/\/+$/, "");
  const trimmedUrl = newUrl.replace(/\/+$/, "");
  try {
    uni.setStorageSync("api_base_url", trimmedUrl);
  } catch (e) {
    console.error("Failed to save base URL", e);
    throw e;
  }
  if (trimmedUrl !== previousUrl) notifyServerChange();
}

export const DEFAULT_HEADERS: Record<string, string> = {
  "Content-Type": "application/json",
};

let cachedApiKey: string | null = null;

export function setSavedApiKey(newKey: string) {
  cachedApiKey = newKey;
}

export function getSavedApiKey(): string {
  if (groupPreviewOrigin()) return "";
  if (cachedApiKey === null) {
    try {
      cachedApiKey = uni.getStorageSync("api_access_key") || "";
    } catch (e) {
      console.error("Failed to read api_access_key", e);
      cachedApiKey = "";
    }
  }
  return cachedApiKey;
}

/** 动态获取请求头的辅助函数，若配置了认证密钥则会自动携带 */
export function getHeaders(customHeaders: Record<string, string> = {}): Record<string, string> {
  const headers: Record<string, string> = {
    ...customHeaders,
  };
  if (groupPreviewOrigin()) {
    for (const name of Object.keys(headers)) {
      if (name.toLowerCase() === "x-api-key") delete headers[name];
    }
    return headers;
  }
  
  if (cachedApiKey === null) {
    try {
      cachedApiKey = uni.getStorageSync("api_access_key") || "";
    } catch (e) {
      console.error("Failed to read api_access_key", e);
      cachedApiKey = ""; // Prevents infinite retry on storage failures
    }
  }
  
  if (cachedApiKey) {
    headers["X-API-Key"] = cachedApiKey;
  }
  
  return headers;
}

/** 是否在离线 Mock 模拟模式下运行应用的开关 */
export const USE_MOCK = false;

const MOCK_DB_KEY = "ai_roleplay_mock_db";

export interface MockCharacterExtensions extends Record<string, unknown> {
  lorebook_ids?: number[];
  alternate_greetings?: string[];
}

export interface MockCharacterRecord extends CharacterDetail {
  extensions?: MockCharacterExtensions;
}

export interface MockSessionRecord extends SessionDetail {
  character_id?: number;
  fork_message_id?: number | null;
}

export interface MockDatabase {
  characters: MockCharacterRecord[];
  sessions: MockSessionRecord[];
  messages: Record<number, Message[]>; // 会话ID -> 消息数组映射 (sessionId -> Message[])
  memories?: Record<number, MemoryChunk[]>;
  lorebooks?: LorebookDetail[];
  groupSessions?: GroupSessionDetail[];
  groupRounds?: Record<number, GroupRound[]>;
}

function getInitialMockDB(): MockDatabase {
  const characters = [
    {
      id: 1,
      name: "AI Assistant",
      avatar_path: "",
      description: "A helpful, friendly AI ready to assist you with any task.",
      personality: "Helpful, friendly, organized",
      scenario: "A clean, modern virtual office",
      first_mes: "Hello! I am your AI assistant. How can I help you today?",
      mes_example: "{{user}}: Can you organize my list?\n{{char}}: Sure! Let me write down the points for you.",
      creator_notes: "Default helper persona",
      system_prompt_override: "",
      created_at: new Date(Date.now() - 86400000).toISOString(),
    },
    {
      id: 2,
      name: "Cyber Hacker",
      avatar_path: "",
      description: "A cynical but brilliant hacker from the year 2077.",
      personality: "Cynical, intelligent, sarcastic, cautious",
      scenario: "A dark rainy alleyway in Neon City.",
      first_mes: "Who goes there? Step out of the shadows.",
      mes_example: "{{user}}: Hello.\n{{char}}: Yeah, hi. Make it quick.",
      creator_notes: "Cyberpunk roleplay persona",
      system_prompt_override: "",
      created_at: new Date(Date.now() - 86400000).toISOString(),
    }
  ];

  const sessions = [
    {
      id: 1,
      title: "Project Zero Dawn",
      character_id: 2,
      parent_session_id: null,
      created_at: new Date(Date.now() - 3600000).toISOString(),
      updated_at: new Date().toISOString(),
      persona: {
        id: 101,
        character_id: 2,
        affection_score: 10,
        cognition_state: "The user asked for help. Cyber Hacker is cautious but helpful.",
        current_mood: "Calm",
        current_scenario_override: null
      },
      character: {
        id: 2,
        name: "Cyber Hacker",
        avatar_path: ""
      }
    },
    {
      id: 2,
      title: "Daily Tasks",
      character_id: 1,
      parent_session_id: null,
      created_at: new Date(Date.now() - 7200000).toISOString(),
      updated_at: new Date(Date.now() - 3600000).toISOString(),
      persona: {
        id: 102,
        character_id: 1,
        affection_score: 5,
        cognition_state: "The user is organizing schedule.",
        current_mood: "Happy",
        current_scenario_override: null
      },
      character: {
        id: 1,
        name: "AI Assistant",
        avatar_path: ""
      }
    }
  ];

  const messages: Record<number, Message[]> = {
    1: [
      {
        id: 1001,
        role: "assistant",
        content: "Who goes there? Step out of the shadows.",
        emotion_tag: "Calm",
        affection_change: 0,
        created_at: new Date(Date.now() - 3600000).toISOString()
      },
      {
        id: 1002,
        role: "user",
        content: "Hello. I need help accessing the Arasaka mainframe.",
        emotion_tag: null,
        affection_change: null,
        created_at: new Date(Date.now() - 3000000).toISOString()
      },
      {
        id: 1003,
        role: "assistant",
        content: "I found a backdoor in the mainframe.",
        emotion_tag: "Serious",
        affection_change: 2,
        created_at: new Date(Date.now() - 2400000).toISOString()
      }
    ],
    2: [
      {
        id: 2001,
        role: "assistant",
        content: "Hello! I am your AI assistant. How can I help you today?",
        emotion_tag: "Happy",
        affection_change: 0,
        created_at: new Date(Date.now() - 7200000).toISOString()
      },
      {
        id: 2002,
        role: "user",
        content: "Can you help me check my calendar?",
        emotion_tag: null,
        affection_change: null,
        created_at: new Date(Date.now() - 6000000).toISOString()
      },
      {
        id: 2003,
        role: "assistant",
        content: "Your schedule has been updated.",
        emotion_tag: "Efficient",
        affection_change: 1,
        created_at: new Date(Date.now() - 5400000).toISOString()
      }
    ]
  };

  return { characters, sessions, messages, lorebooks: [] };
}

/** 从 uni 缓存存储中获取或初始化 Mock 模拟数据库状态 */
export function getMockDB(): MockDatabase {
  let dbStr = "";
  try {
    dbStr = uni.getStorageSync(MOCK_DB_KEY);
  } catch (e) {
    console.error("Failed to read storage", e);
  }
  
  if (!dbStr) {
    const db = getInitialMockDB();
    setMockDB(db);
    return db;
  }
  return JSON.parse(dbStr);
}

/** 保存 Mock 模拟数据库状态到 uni 缓存存储 */
export function setMockDB(db: MockDatabase) {
  try {
    uni.setStorageSync(MOCK_DB_KEY, JSON.stringify(db));
  } catch (e) {
    console.error("Failed to write storage", e);
  }
}

/** 带有统一错误处理的通用 uni.request 请求封装 */
export async function request<T>(
  endpoint: string,
  options: RequestInit & { timeout?: number } = {}
): Promise<T> {
  const url = `${getBaseUrl()}${endpoint}`;
  const method = (options.method ?? "GET") as "GET" | "POST" | "PUT" | "DELETE";
  if (groupPreviewOrigin() && method !== "GET") throw new Error("隔离预览只允许读取");

  const headers = getHeaders({
    ...DEFAULT_HEADERS,
    ...((options.headers as Record<string, string>) ?? {}),
  });

  // GET 和 DELETE 请求通常不应包含 Content-Type 头部，否则部分移动端原生网络库会因检测到该头部而尝试发送空 body，引发错误
  if (method === "GET" || method === "DELETE") {
    delete headers["Content-Type"];
  }

  let data: UniApp.RequestOptions["data"] = undefined;
  if (options.body) {
    if (typeof options.body === "string") {
      try {
        data = JSON.parse(options.body) as UniApp.RequestOptions["data"];
      } catch (e) {
        data = options.body;
      }
    } else {
      data = options.body as UniApp.RequestOptions["data"];
    }
  }

  return new Promise((resolve, reject) => {
    const reqOptions: UniApp.RequestOptions = {
      url,
      method,
      header: headers,
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          if (res.statusCode === 204) {
            resolve(undefined as T);
            return;
          }
          let payload: unknown = res.data;
          if (typeof payload === "string") {
            const trimmed = payload.trim();
            if (trimmed) {
              try {
                payload = JSON.parse(trimmed);
              } catch {
                reject(
                  new Error(
                    `[API Error ${res.statusCode}] ${endpoint}: 服务器返回了非 JSON 响应，请检查服务器连接地址`
                  )
                );
                return;
              }
            }
          }
          if (!payload || typeof payload !== "object") {
            reject(
              new Error(
                `[API Error ${res.statusCode}] ${endpoint}: 服务器返回了无效的响应结构，请检查服务器连接地址`
              )
            );
            return;
          }
          resolve(payload as T);
        } else {
          const errMsg = typeof res.data === "string" ? res.data : JSON.stringify(res.data);
          reject(new Error(`[API Error ${res.statusCode}] ${endpoint}: ${errMsg}`));
        }
      },
      fail: (err) => {
        reject(new Error(err.errMsg || "网络连接失败"));
      }
    };

    if (options.timeout !== undefined) reqOptions.timeout = options.timeout;

    if (data !== undefined) {
      reqOptions.data = data;
    }

    uni.request(reqOptions);
  });
}
