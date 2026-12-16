"""大模型 Token 与 Prompt Caching 账本聚合查询服务。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy.orm import Session as DBSession

from core.models import LlmUsageLog, Session as StorySession
from services.infrastructure.token_usage import TASK_TYPES

_TASK_TYPE_SET = frozenset(TASK_TYPES)
_MAX_TREND_SPAN_DAYS = 365


def _cache_rate(cached_tokens: int, prompt_tokens: int) -> float:
    if prompt_tokens <= 0:
        return 0.0
    return round(min(prompt_tokens, max(0, cached_tokens)) / prompt_tokens, 4)


def _format_utc_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.isoformat() + "Z"
    return dt.isoformat()


def _apply_dimension_filters(query, *, task_type: str | None, model: str | None):
    if task_type is not None:
        query = query.filter(LlmUsageLog.task_type == task_type)
    if model is not None:
        query = query.filter(LlmUsageLog.model == model)
    return query


def _empty_bucket() -> dict[str, int]:
    return {
        "calls": 0,
        "reported_calls": 0,
        "prompt_tokens": 0,
        "cached_tokens": 0,
        "completion_tokens": 0,
        "reasoning_tokens": 0,
        "total_tokens": 0,
        "latency_sum": 0,
        "latency_count": 0,
    }


def _accumulate_bucket(bucket: dict[str, int], row: LlmUsageLog) -> None:
    bucket["calls"] += 1
    if row.usage_source == "reported":
        bucket["reported_calls"] += 1
    prompt_val = max(0, int(row.prompt_tokens or 0))
    cached_val = min(prompt_val, max(0, int(row.cached_tokens or 0)))
    completion_val = max(0, int(row.completion_tokens or 0))
    reasoning_val = max(0, int(row.reasoning_tokens or 0))
    total_val = max(0, int(row.total_tokens or 0))
    bucket["prompt_tokens"] += prompt_val
    bucket["cached_tokens"] += cached_val
    bucket["completion_tokens"] += completion_val
    bucket["reasoning_tokens"] += reasoning_val
    bucket["total_tokens"] += total_val
    if row.latency_ms is not None and row.latency_ms >= 0:
        bucket["latency_sum"] += int(row.latency_ms)
        bucket["latency_count"] += 1


def _summarize_rows(rows: list[LlmUsageLog]) -> dict[str, Any]:
    bucket = _empty_bucket()
    for row in rows:
        _accumulate_bucket(bucket, row)
    prompt_tokens = bucket["prompt_tokens"]
    cached_tokens = bucket["cached_tokens"]
    return {
        "total_calls": bucket["calls"],
        "reported_calls": bucket["reported_calls"],
        "prompt_tokens": prompt_tokens,
        "cached_tokens": cached_tokens,
        "uncached_prompt_tokens": max(0, prompt_tokens - cached_tokens),
        "completion_tokens": bucket["completion_tokens"],
        "reasoning_tokens": bucket["reasoning_tokens"],
        "total_tokens": bucket["total_tokens"],
        "cache_hit_rate": _cache_rate(cached_tokens, prompt_tokens),
        "avg_latency_ms": (
            round(bucket["latency_sum"] / bucket["latency_count"])
            if bucket["latency_count"] > 0
            else None
        ),
    }


def get_token_usage_dashboard(
    db: DBSession,
    *,
    days: int = 30,
    tz_offset_minutes: int = 0,
    task_type: str | None = None,
    model: str | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """聚合指定时间窗口与筛选条件下的 Token 消耗、缓存命中与近期流水。"""
    if isinstance(days, bool) or not isinstance(days, int) or (days != 0 and not 1 <= days <= 365):
        raise ValueError("days 必须为 0（全部）或 1 到 365 之间的整数")
    if isinstance(tz_offset_minutes, bool) or not isinstance(tz_offset_minutes, int) or not -720 <= tz_offset_minutes <= 840:
        raise ValueError("tz_offset_minutes 必须在 -720 到 840 之间")

    clean_task = task_type.strip() if isinstance(task_type, str) and task_type.strip() else None
    if clean_task is not None and clean_task not in _TASK_TYPE_SET:
        raise ValueError(f"不支持的任务类型: {clean_task}")
    clean_model = model.strip() if isinstance(model, str) and model.strip() else None

    now = now_utc or datetime.utcnow()
    offset = timedelta(minutes=tz_offset_minutes)
    end_date = (now + offset).date()

    base_query = _apply_dimension_filters(
        db.query(LlmUsageLog),
        task_type=clean_task,
        model=clean_model,
    )

    if days > 0:
        start_date = end_date - timedelta(days=days - 1)
        start_utc = datetime.combine(start_date, time.min) - offset
        end_utc_exclusive = datetime.combine(end_date + timedelta(days=1), time.min) - offset
        current_rows = (
            base_query
            .filter(LlmUsageLog.created_at >= start_utc, LlmUsageLog.created_at < end_utc_exclusive)
            .order_by(LlmUsageLog.created_at.desc(), LlmUsageLog.id.desc())
            .all()
        )
        prev_start_date = start_date - timedelta(days=days)
        prev_start_utc = datetime.combine(prev_start_date, time.min) - offset
        prev_rows = (
            base_query
            .filter(LlmUsageLog.created_at >= prev_start_utc, LlmUsageLog.created_at < start_utc)
            .all()
        )
        prev_summary_full = _summarize_rows(prev_rows)
        previous_summary = {
            "total_calls": prev_summary_full["total_calls"],
            "total_tokens": prev_summary_full["total_tokens"],
            "cached_tokens": prev_summary_full["cached_tokens"],
            "cache_hit_rate": prev_summary_full["cache_hit_rate"],
        }
    else:
        current_rows = (
            base_query
            .order_by(LlmUsageLog.created_at.desc(), LlmUsageLog.id.desc())
            .all()
        )
        if current_rows:
            earliest_date = min((row.created_at + offset).date() for row in current_rows if row.created_at is not None)
            min_allowed = end_date - timedelta(days=_MAX_TREND_SPAN_DAYS - 1)
            start_date = max(earliest_date, min_allowed)
        else:
            start_date = end_date
        previous_summary = None

    summary_core = _summarize_rows(current_rows)

    daily_buckets: dict[date, dict[str, int]] = defaultdict(_empty_bucket)
    task_buckets: dict[str, dict[str, int]] = defaultdict(_empty_bucket)
    model_buckets: dict[str, dict[str, int]] = defaultdict(_empty_bucket)

    for row in current_rows:
        if row.created_at is not None:
            local_day = (row.created_at + offset).date()
            _accumulate_bucket(daily_buckets[local_day], row)
        _accumulate_bucket(task_buckets[row.task_type or "other"], row)
        _accumulate_bucket(model_buckets[row.model or "unknown"], row)

    daily_trend: list[dict[str, Any]] = []
    cursor = start_date
    while cursor <= end_date:
        bucket = daily_buckets.get(cursor, _empty_bucket())
        prompt_tokens = bucket["prompt_tokens"]
        cached_tokens = bucket["cached_tokens"]
        daily_trend.append({
            "date": cursor.isoformat(),
            "calls": bucket["calls"],
            "prompt_tokens": prompt_tokens,
            "cached_tokens": cached_tokens,
            "uncached_prompt_tokens": max(0, prompt_tokens - cached_tokens),
            "completion_tokens": bucket["completion_tokens"],
            "reasoning_tokens": bucket["reasoning_tokens"],
            "total_tokens": bucket["total_tokens"],
            "cache_hit_rate": _cache_rate(cached_tokens, prompt_tokens),
        })
        cursor += timedelta(days=1)

    active_days = sum(1 for item in daily_buckets.values() if item["calls"] > 0)
    peak_day = None
    if daily_buckets:
        best_date, best_bucket = max(
            daily_buckets.items(),
            key=lambda entry: (entry[1]["total_tokens"], entry[1]["calls"], entry[0]),
        )
        if best_bucket["calls"] > 0:
            peak_day = {
                "date": best_date.isoformat(),
                "total_tokens": best_bucket["total_tokens"],
                "cached_tokens": best_bucket["cached_tokens"],
                "calls": best_bucket["calls"],
            }

    summary = {
        **summary_core,
        "active_days": active_days,
        "peak_day": peak_day,
    }

    grand_total = summary["total_tokens"]
    by_task = []
    for task_key, bucket in sorted(
        task_buckets.items(),
        key=lambda entry: (-entry[1]["total_tokens"], -entry[1]["calls"], entry[0]),
    ):
        prompt_tokens = bucket["prompt_tokens"]
        cached_tokens = bucket["cached_tokens"]
        by_task.append({
            "task_type": task_key,
            "calls": bucket["calls"],
            "prompt_tokens": prompt_tokens,
            "cached_tokens": cached_tokens,
            "completion_tokens": bucket["completion_tokens"],
            "reasoning_tokens": bucket["reasoning_tokens"],
            "total_tokens": bucket["total_tokens"],
            "cache_hit_rate": _cache_rate(cached_tokens, prompt_tokens),
            "share": round(bucket["total_tokens"] / grand_total, 4) if grand_total > 0 else 0.0,
        })

    by_model = []
    for model_name, bucket in sorted(
        model_buckets.items(),
        key=lambda entry: (-entry[1]["total_tokens"], -entry[1]["calls"], entry[0]),
    ):
        prompt_tokens = bucket["prompt_tokens"]
        cached_tokens = bucket["cached_tokens"]
        by_model.append({
            "model": model_name,
            "calls": bucket["calls"],
            "prompt_tokens": prompt_tokens,
            "cached_tokens": cached_tokens,
            "completion_tokens": bucket["completion_tokens"],
            "reasoning_tokens": bucket["reasoning_tokens"],
            "total_tokens": bucket["total_tokens"],
            "cache_hit_rate": _cache_rate(cached_tokens, prompt_tokens),
            "avg_latency_ms": (
                round(bucket["latency_sum"] / bucket["latency_count"])
                if bucket["latency_count"] > 0
                else None
            ),
            "share": round(bucket["total_tokens"] / grand_total, 4) if grand_total > 0 else 0.0,
        })

    recent_slice = current_rows[:15]
    session_ids = {row.session_id for row in recent_slice if row.session_id is not None}
    session_meta: dict[int, tuple[str | None, str | None]] = {}
    if session_ids:
        for sid, title, kind in (
            db.query(StorySession.id, StorySession.title, StorySession.kind)
            .filter(StorySession.id.in_(session_ids))
            .all()
        ):
            session_meta[sid] = (title, kind)

    recent_calls = []
    for row in recent_slice:
        prompt_tokens = max(0, int(row.prompt_tokens or 0))
        cached_tokens = min(prompt_tokens, max(0, int(row.cached_tokens or 0)))
        session_title, session_kind = session_meta.get(row.session_id, (None, None))
        recent_calls.append({
            "id": row.id,
            "created_at": _format_utc_iso(row.created_at),
            "task_type": row.task_type,
            "model": row.model,
            "session_id": row.session_id,
            "session_title": session_title,
            "session_kind": session_kind,
            "prompt_tokens": prompt_tokens,
            "cached_tokens": cached_tokens,
            "completion_tokens": max(0, int(row.completion_tokens or 0)),
            "reasoning_tokens": max(0, int(row.reasoning_tokens or 0)),
            "total_tokens": max(0, int(row.total_tokens or 0)),
            "cache_hit_rate": _cache_rate(cached_tokens, prompt_tokens),
            "latency_ms": row.latency_ms,
            "is_stream": bool(row.is_stream),
            "usage_source": row.usage_source,
        })

    return {
        "range": {
            "days": days,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "tz_offset_minutes": tz_offset_minutes,
            "task_type": clean_task,
            "model": clean_model,
        },
        "summary": summary,
        "previous_summary": previous_summary,
        "daily_trend": daily_trend,
        "by_task": by_task,
        "by_model": by_model,
        "recent_calls": recent_calls,
    }
