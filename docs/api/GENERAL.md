# 通用、配置与音频 API

[API 总表](../../API_TABLE.md) · [接口维护与校验](README.md)

快速定位：[服务检查](#get-) · [配置](#get-utilssettings) · [Token 账本](#get-utilsdashboardtoken-usage) · [语音](#post-utilstts) · [音频下载](#get-audiofilename)

## GET `/`
* **Response (200 OK)**:
  ```json
  {
    "status": "Core Engine is running"
  }
  ```

## POST `/upload/avatar`
* **Request**: `multipart/form-data`
  - `file`: Binary image file (PNG/JPG/JPEG/WEBP). Size is limited by `app.max_card_size_mb` in `config.yaml` (schema default: 10 MB); larger uploads return `413`.
* **Response (200 OK)**:
  ```json
  {
    "message": "Avatar uploaded successfully",
    "avatar_path": "assets/avatars/4a6b2c8d_helper.png"
  }
  ```

## GET `/assets/avatar-thumbs/{preset}/{filename}`
* Public static thumbnail endpoint (exempt from `X-API-Key` authentication, matching `/assets/avatars/{filename}`).
* Generates and caches a WebP thumbnail on first request without modifying the original file under `assets/avatars/`.
* **Path Parameters**:
  - `preset`: `sm` (max `160x160`, WebP quality `80`) or `card` (max `512x640`, WebP quality `82`). Other presets return `404`.
  - `filename`: Single-segment filename inside the managed avatar directory (rejects path traversal with `404`).
* **Response (200 OK)**: Binary `image/webp` stream. Immutable managed filenames (`card_*`, `portrait_*`, `charx_*`, `<8-hex>_*`) return `Cache-Control: public, max-age=31536000, immutable`; plain filenames return `Cache-Control: public, max-age=3600`.
* **Error Responses**: `404` when preset or file does not exist; `422` when the source file cannot be decoded as a bounded image.

## GET `/utils/settings`
* Also returns `translation_model`, `translation_thinking_mode` and `translation_reasoning_effort`, independently selectable for character reading translations. Existing translations remain unchanged; use `force: true` to refresh them. Missing task models initialize once during configuration migration, retaining the previous effective model.
* Also returns `default_chat_model`, `chat_thinking_mode`, `model_profiles` (editable `{id,label,adapter,thinking?,efforts?}` entries), `model_catalog` (read-only capabilities), `memory_model`, `memory_thinking_mode`, `memory_reasoning_effort`, `tts_preprocess_model`, `tts_thinking_mode`, `tts_reasoning_effort`, `group_director_model` (empty string inherits the group chat model), `group_director_thinking_mode` (`inherit`/`enabled`/`disabled`), and `group_director_reasoning_effort`. Null or omitted profile capability fields use adapter defaults; explicit effort lists override them. Supported effort names: `minimal`, `low`, `medium`, `high`, `xhigh`, `max`; duplicates are rejected.
* `thinking` is `toggle`, `always`, or `unsupported`. Adapters: `compatible`, `deepseek`, `reasoning`. The catalog is configured locally; it does not query providers.
* **Response (200 OK)**:
  ```json
  {
    "chat_thinking_mode": "disabled",
    "translation_thinking_mode": "disabled",
    "translation_reasoning_effort": "high",
    "default_chat_model": "your-chat-model",
    "model_profiles": [],
    "model_catalog": [
      {
        "id": "your-chat-model",
        "label": "your-chat-model",
        "adapter": "compatible",
        "thinking": "unsupported",
        "efforts": []
      }
    ],
    "translation_model": "your-chat-model",
    "memory_model": "your-chat-model",
    "memory_thinking_mode": "disabled",
    "memory_reasoning_effort": "high",
    "tts_preprocess_model": "your-chat-model",
    "tts_thinking_mode": "disabled",
    "tts_reasoning_effort": "high",
    "group_director_model": "",
    "group_director_thinking_mode": "inherit",
    "group_director_reasoning_effort": null,
    "temperature": 0.7,
    "reasoning_mode": false,
    "context_history_limit": 10,
    "compression_min_batch_messages": 12,
    "lorebook_cache_friendly": true,
    "claude_prompt_cache": true,
    "retrieval_top_k": 3,
    "retrieval_context_turns": 3,
    "retrieval_query_max_chars": 2400,
    "retrieval_min_importance": 0.3,
    "retrieval_max_distance": 1.2,
    "lorebook_scan_depth": 5,
    "lorebook_token_budget": 3000,
    "lorebook_max_recursive_passes": 3,
    "cognition_max_words": 200,
    "retrieval_half_life_turns": 50,
    "retrieval_candidate_multiplier": 3,
    "max_tokens": 4096,
    "top_p": 1.0,
    "presence_penalty": 0.0,
    "frequency_penalty": 0.0,
    "repetition_penalty": 1.0,
    "reasoning_effort": null
  }
  ```

## PUT `/utils/settings`
* `translation_model` accepts a nonblank model ID (up to 200 characters), independently of chat, memory and TTS settings.
* Accepts the additional GET fields above except read-only `model_catalog`. `default_chat_model`, `memory_model`, `tts_preprocess_model` and `translation_model` must be nonblank; `group_director_model` exceptionally accepts `""` (inherit the active group chat model). `model_profiles` requires unique profile IDs. Auxiliary modes for memory, TTS and translation use `enabled`/`disabled`, while `group_director_thinking_mode` accepts `inherit`/`enabled`/`disabled`; effort is a supported string or `null`. `reasoning_effort: null` resets the global effort to the provider default.
* `chat_thinking_mode` controls thinking independently of `default_chat_model`; `reasoning_mode` remains a boolean compatibility alias. Conflicting aliases return `400`. Nullable task efforts do not inherit chat effort. Fixed-thinking models cannot be explicitly disabled. Invalid model combinations return `400`, malformed fields return `422`.
* Updates are serialized, fully validated and atomically saved before runtime publication. Save failures return `500` and retain the old file and runtime state. The new frontend omits `reasoning_mode` when sending `chat_thinking_mode`.
* Implicit defaults for fixed-thinking models are normalized to `enabled`, so a complete GET response can be saved unchanged. Explicitly disabling such a model still returns `400`. An empty model capability `efforts` list suppresses the effort parameter, including inherited or explicitly supplied effort values.
* **Supported fields**: Only fields declared by `app-backend/schemas.py::SettingsUpdate` are accepted (including `compression_min_batch_messages` in `4–30`, `lorebook_cache_friendly`, and `claude_prompt_cache`). Retrieval scoring weights, ancestor weight, deduplication threshold, and graph thresholds are not exposed by this HTTP API; edit YAML and restart for those settings. `memory_handoff_margin` is accepted by PUT but is not currently included in the GET response.
* **Request (JSON)**: *(All fields optional)*
<!-- request-example: PUT /utils/settings -->
  ```json
  {
    "temperature": 0.5,
    "reasoning_mode": true,
    "context_history_limit": 20,
    "retrieval_top_k": 5,
    "reasoning_effort": "medium"
  }
  ```
* **Response (200 OK)**:
  ```json
  {
    "message": "Settings updated and persisted successfully",
    "updated": {
      "temperature": 0.5,
      "reasoning_mode": true,
      "context_history_limit": 20,
      "retrieval_top_k": 5,
      "reasoning_effort": "medium"
    }
  }
  ```

## GET `/utils/dashboard/token-usage`

聚合读取指定时间窗口与可选维度的 Token 消耗、Prompt Caching 命中率、按任务与按模型分布，以及最新 15 条调用流水（删除历史故事后仍保留历史账本记录，关联故事标题会回退为 `null`）。

* 缓存命中率按缓存读取量除以总输入量计算。使用 Anthropic 原生字段时，总输入包含普通输入、缓存写入和缓存读取；已有 OpenAI 兼容字段 prompt_tokens 时直接使用该总数。缓存写入计入未命中输入，不单独列出。上游未报告用量时仅统计调用和耗时。
* 查询全部历史时，range.start_date 取筛选后首条流水的本地日期，空结果取当天。汇总、峰值和分布覆盖全部匹配记录，daily_trend 最多返回最近 365 个自然日。

* **Query Parameters**:
  - `days`: 整数，`0` 表示全部历史，`1–365` 表示按本地自然日计算的最近天数，默认 `30`。
  - `end_date`: 可选，窗口结束本地日期（`YYYY-MM-DD`），不能晚于客户端当前本地日期；仅 `days > 0` 时生效，用于按固定窗口向历史滑动游标。日期过早导致当前或前一周期换算到 UTC 后越界时返回 400。
  - `tz_offset_minutes`: 客户端相对 UTC 的分钟偏移（`[-720, 840]`，例如东八区 `480`），用于将记录按本地自然日分桶，默认 `0`。
  - `task_type`: 可选，按任务类型过滤（`chat` / `group_chat` / `group_director` / `memory` / `compression` / `translation` / `tts_preprocess` / `other`）。
  - `model`: 可选，按模型 ID 精确过滤。
* **Response (200 OK)**:
  ```json
  {
    "range": {
      "days": 30,
      "start_date": "2026-11-17",
      "end_date": "2026-12-16",
      "earliest_date": "2026-11-01",
      "today": "2026-12-16",
      "tz_offset_minutes": 480,
      "task_type": null,
      "model": null
    },
    "summary": {
      "total_calls": 42,
      "reported_calls": 42,
      "prompt_tokens": 128000,
      "cached_tokens": 86400,
      "uncached_prompt_tokens": 41600,
      "completion_tokens": 19500,
      "reasoning_tokens": 4200,
      "total_tokens": 147500,
      "cache_hit_rate": 0.675,
      "avg_latency_ms": 2140,
      "active_days": 12,
      "peak_day": {
        "date": "2026-12-15",
        "total_tokens": 28400,
        "cached_tokens": 18200,
        "calls": 8
      }
    },
    "previous_summary": {
      "total_calls": 30,
      "total_tokens": 110000,
      "cached_tokens": 60500,
      "cache_hit_rate": 0.55
    },
    "daily_trend": [
      {
        "date": "2026-12-16",
        "calls": 5,
        "prompt_tokens": 15000,
        "cached_tokens": 10200,
        "uncached_prompt_tokens": 4800,
        "completion_tokens": 2300,
        "reasoning_tokens": 500,
        "total_tokens": 17300,
        "cache_hit_rate": 0.68
      }
    ],
    "by_task": [
      {
        "task_type": "chat",
        "calls": 24,
        "prompt_tokens": 84000,
        "cached_tokens": 62000,
        "completion_tokens": 12400,
        "reasoning_tokens": 3100,
        "total_tokens": 96400,
        "cache_hit_rate": 0.7381,
        "share": 0.6536
      }
    ],
    "by_model": [
      {
        "model": "your-chat-model",
        "calls": 42,
        "prompt_tokens": 128000,
        "cached_tokens": 86400,
        "completion_tokens": 19500,
        "reasoning_tokens": 4200,
        "total_tokens": 147500,
        "cache_hit_rate": 0.675,
        "avg_latency_ms": 2140,
        "share": 1.0
      }
    ],
    "recent_calls": [
      {
        "id": 101,
        "created_at": "2026-12-16T12:00:00Z",
        "task_type": "chat",
        "model": "your-chat-model",
        "session_id": 3,
        "session_title": "雨夜长谈",
        "session_kind": "single",
        "prompt_tokens": 4200,
        "cached_tokens": 3100,
        "completion_tokens": 520,
        "reasoning_tokens": 120,
        "total_tokens": 4720,
        "cache_hit_rate": 0.7381,
        "latency_ms": 1980,
        "is_stream": true,
        "usage_source": "reported"
      }
    ]
  }
  ```
* **Error Responses**: `400` when `days`, `end_date`, `tz_offset_minutes`, or `task_type` is invalid or out of range.

## POST `/utils/tts`

`message_id` 可选，用于关联数据库消息；`voice` 可选，用于指定音色；`speed` 可选，默认 `1.0`。

* **Request (JSON)**:
<!-- request-example: POST /utils/tts -->
  ```json
  {
    "message_id": 12,
    "text": "你好呀，很高兴认识你！",
    "voice": "冰糖",
    "speed": 1.0
  }
  ```
* **Response (200 OK)**:
  ```json
  {
    "audio_url": "/audio/msg_12_p2_冰糖_1.00.mp3"
  }
  ```

## GET `/audio/{filename}`
* **Response (200 OK)**: Binary audio stream (typically MP3/WAV format).
  - *Current limitation*: The download route only recognizes legacy `msg_{id}_{voice}_{speed}.mp3` names for recovery, while the TTS service now generates `msg_{id}_p2_{voice}_{speed}.mp3`. Missing versioned files therefore return `404` on direct download. Request `POST /utils/tts` with the original `message_id` and matching voice/speed to regenerate the file and use the returned URL. Plain-text hash files cannot be regenerated from the download URL alone.

---
