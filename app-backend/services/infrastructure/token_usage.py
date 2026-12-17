"""大模型 Token 与 Prompt Caching 消耗采集及上下文归属工具。"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from contextvars import ContextVar
import inspect
import logging
import time
from typing import Any

from services.infrastructure.logging_context import current_task_id

logger = logging.getLogger(__name__)

TASK_TYPES = (
    "chat",
    "group_chat",
    "group_director",
    "memory",
    "compression",
    "translation",
    "tts_preprocess",
    "other",
)
_TASK_TYPE_SET = frozenset(TASK_TYPES)

_usage_context_var: ContextVar[tuple[str, int | None] | None] = ContextVar(
    "llm_usage_context",
    default=None,
)


def _normalize_task_type(task_type: str | None) -> str:
    if isinstance(task_type, str) and task_type in _TASK_TYPE_SET:
        return task_type
    return "other"


def _normalize_session_id(session_id: int | None) -> int | None:
    if type(session_id) is int and session_id > 0:
        return session_id
    return None


def _fallback_task_from_diagnostic() -> str:
    task_id = current_task_id() or ""
    if task_id.startswith("chat"):
        return "chat"
    if task_id.startswith("tts-preprocess"):
        return "tts_preprocess"
    return "other"


@contextmanager
def usage_context(task_type: str, session_id: int | None = None):
    """在当前异步/同步上下文中标注 LLM 调用的任务类型与可选会话 ID。"""
    normalized_task = _normalize_task_type(task_type)
    normalized_session = _normalize_session_id(session_id)
    token = _usage_context_var.set((normalized_task, normalized_session))
    try:
        yield (normalized_task, normalized_session)
    finally:
        _usage_context_var.reset(token)


def current_usage_context() -> tuple[str, int | None]:
    """读取当前上下文的 (task_type, session_id)；未显式标注时按诊断任务回退。"""
    current = _usage_context_var.get()
    if current is not None:
        return current
    return (_fallback_task_from_diagnostic(), None)


def _read_field(container: Any, key: str, default: Any = None) -> Any:
    if container is None:
        return default
    if isinstance(container, dict):
        return container.get(key, default)
    return getattr(container, key, default)


def _non_negative_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return max(0, value)
    return None


def extract_usage(obj: Any) -> dict[str, int] | None:
    """从非流式响应或流式 chunk 中提取规范化的 Token 与缓存命中统计。"""
    usage = _read_field(obj, "usage")
    if usage is None:
        return None

    prompt_tokens = _non_negative_int(_read_field(usage, "prompt_tokens"))
    if prompt_tokens is None:
        prompt_tokens = _non_negative_int(_read_field(usage, "input_tokens"))
        # Anthropic 原生输入分三段上报。兼容端点的 prompt_tokens 已包含缓存。
        if prompt_tokens is not None:
            prompt_tokens += _non_negative_int(_read_field(usage, "cache_read_input_tokens")) or 0
            prompt_tokens += _non_negative_int(_read_field(usage, "cache_creation_input_tokens")) or 0

    completion_tokens = _non_negative_int(_read_field(usage, "completion_tokens"))
    if completion_tokens is None:
        completion_tokens = _non_negative_int(_read_field(usage, "output_tokens"))

    total_tokens = _non_negative_int(_read_field(usage, "total_tokens"))
    if prompt_tokens is None and completion_tokens is None and total_tokens is None:
        return None

    prompt_val = prompt_tokens or 0
    completion_val = completion_tokens or 0
    total_val = total_tokens if total_tokens is not None else (prompt_val + completion_val)

    # 兼容 OpenAI / Gemini / 火山 / OpenRouter / DeepSeek / Anthropic 的缓存命中字段
    cached_val = None
    for detail_key in ("prompt_tokens_details", "input_tokens_details"):
        details = _read_field(usage, detail_key)
        cached_val = _non_negative_int(_read_field(details, "cached_tokens"))
        if cached_val is not None:
            break
    if cached_val is None:
        cached_val = _non_negative_int(_read_field(usage, "prompt_cache_hit_tokens"))
    if cached_val is None:
        cached_val = _non_negative_int(_read_field(usage, "cache_read_input_tokens"))
    cached_clamped = min(prompt_val, max(0, cached_val or 0))

    reasoning_val = None
    for detail_key in ("completion_tokens_details", "output_tokens_details"):
        details = _read_field(usage, detail_key)
        reasoning_val = _non_negative_int(_read_field(details, "reasoning_tokens"))
        if reasoning_val is not None:
            break
    reasoning_clamped = max(0, reasoning_val or 0)

    return {
        "prompt_tokens": prompt_val,
        "cached_tokens": cached_clamped,
        "completion_tokens": completion_val,
        "reasoning_tokens": reasoning_clamped,
        "total_tokens": max(total_val, 0),
    }


def is_stream_options_unsupported_error(exc: BaseException) -> bool:
    """识别上游 OpenAI 兼容端点不支持 stream_options / include_usage 的 400/422 错误。"""
    status_code = getattr(exc, "status_code", None)
    if status_code not in (400, 422) and not (
        status_code is None and type(exc).__name__ in ("BadRequestError", "UnprocessableEntityError")
    ):
        return False
    message = str(exc).lower()
    return "stream_options" in message or "include_usage" in message


def record_llm_usage(
    *,
    model: str,
    usage: dict[str, int] | None,
    latency_ms: int | None = None,
    is_stream: bool = False,
    task_type: str | None = None,
    session_id: int | None = None,
    session_factory=None,
) -> bool:
    """使用独立短事务写入一条 Token 账本流水；任何存储异常均静默隔离。"""
    ctx_task, ctx_session = current_usage_context()
    resolved_task = _normalize_task_type(task_type if task_type is not None else ctx_task)
    resolved_session = _normalize_session_id(session_id if session_id is not None else ctx_session)
    model_name = (str(model or "").strip() or "unknown")[:200]
    safe_latency = max(0, int(latency_ms)) if latency_ms is not None else None

    if usage is not None:
        prompt_tokens = max(0, int(usage.get("prompt_tokens", 0)))
        cached_tokens = min(prompt_tokens, max(0, int(usage.get("cached_tokens", 0))))
        completion_tokens = max(0, int(usage.get("completion_tokens", 0)))
        reasoning_tokens = max(0, int(usage.get("reasoning_tokens", 0)))
        total_tokens = max(0, int(usage.get("total_tokens", prompt_tokens + completion_tokens)))
        usage_source = "reported"
    else:
        prompt_tokens = 0
        cached_tokens = 0
        completion_tokens = 0
        reasoning_tokens = 0
        total_tokens = 0
        usage_source = "unavailable"

    db = None
    try:
        from core.models.infra import LlmUsageLog

        if session_factory is None:
            from core.database import SessionLocal
            session_factory = SessionLocal

        db = session_factory()
        db.add(
            LlmUsageLog(
                task_type=resolved_task,
                model=model_name,
                session_id=resolved_session,
                prompt_tokens=prompt_tokens,
                cached_tokens=cached_tokens,
                completion_tokens=completion_tokens,
                reasoning_tokens=reasoning_tokens,
                total_tokens=total_tokens,
                latency_ms=safe_latency,
                is_stream=bool(is_stream),
                usage_source=usage_source,
            )
        )
        db.commit()
        return True
    except Exception as exc:
        if db is not None:
            try:
                db.rollback()
            except Exception:
                pass
        logger.debug("llm_usage_record_skipped error_type=%s", type(exc).__name__)
        return False
    finally:
        if db is not None:
            try:
                db.close()
            except Exception:
                pass


class _UsageTrackingAsyncStream:
    """透明包装异步流，在不改写下游 chunk 消费逻辑的前提下捕获尾部 usage。"""

    def __init__(
        self,
        stream: Any,
        *,
        model: str,
        started: float,
        task_type: str,
        session_id: int | None,
        session_factory=None,
    ):
        self._stream = stream
        self._iterator = stream.__aiter__()
        self._model = model
        self._started = started
        self._task_type = task_type
        self._session_id = session_id
        self._session_factory = session_factory
        self._usage: dict[str, int] | None = None
        self._recorded = False

    def __aiter__(self):
        return self

    def _build_record_kwargs(self) -> dict[str, Any]:
        return {
            "model": self._model,
            "usage": self._usage,
            "latency_ms": round((time.monotonic() - self._started) * 1000),
            "is_stream": True,
            "task_type": self._task_type,
            "session_id": self._session_id,
            "session_factory": self._session_factory,
        }

    def _flush_sync(self, *, only_if_usage: bool = False) -> None:
        if self._recorded:
            return
        self._recorded = True
        if only_if_usage and self._usage is None:
            return
        record_llm_usage(**self._build_record_kwargs())

    async def _flush(self, *, only_if_usage: bool = False) -> None:
        if self._recorded:
            return
        self._recorded = True
        if only_if_usage and self._usage is None:
            return
        kwargs = self._build_record_kwargs()
        try:
            await asyncio.to_thread(record_llm_usage, **kwargs)
        except Exception:
            record_llm_usage(**kwargs)

    async def __anext__(self):
        try:
            chunk = await self._iterator.__anext__()
        except StopAsyncIteration:
            await self._flush(only_if_usage=False)
            raise
        except BaseException:
            try:
                self._flush_sync(only_if_usage=True)
            except Exception:
                pass
            raise

        extracted = extract_usage(chunk)
        if extracted is not None:
            self._usage = extracted
        return chunk

    async def aclose(self):
        try:
            await self._flush(only_if_usage=True)
        finally:
            close_fn = getattr(self._stream, "aclose", None) or getattr(self._stream, "close", None)
            if callable(close_fn):
                result = close_fn()
                if inspect.isawaitable(result):
                    await result

    def close(self):
        try:
            self._flush_sync(only_if_usage=True)
        finally:
            close_fn = getattr(self._stream, "close", None)
            if callable(close_fn):
                return close_fn()
            return None


def track_async_stream(
    stream: Any,
    *,
    model: str,
    started: float,
    task_type: str | None = None,
    session_id: int | None = None,
    session_factory=None,
) -> _UsageTrackingAsyncStream:
    """冻结当前调用上下文并返回可透明统计流式 usage 的包装迭代器。"""
    ctx_task, ctx_session = current_usage_context()
    resolved_task = _normalize_task_type(task_type if task_type is not None else ctx_task)
    resolved_session = _normalize_session_id(session_id if session_id is not None else ctx_session)
    return _UsageTrackingAsyncStream(
        stream,
        model=model,
        started=started,
        task_type=resolved_task,
        session_id=resolved_session,
        session_factory=session_factory,
    )
