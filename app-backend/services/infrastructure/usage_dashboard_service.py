"""大模型 Token 与 Prompt Caching 账本聚合查询服务。"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import case, func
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


def _aggregate(query, dimension=None):
    """SQLite 只返回汇总或分组结果，流水明细另行限量查询。"""
    log = LlmUsageLog
    latency = case((log.latency_ms >= 0, log.latency_ms))
    fields = [
        func.count(log.id).label("calls"),
        func.count(case((log.usage_source == "reported", 1))).label("reported_calls"),
        func.sum(log.prompt_tokens).label("prompt_tokens"),
        func.sum(log.cached_tokens).label("cached_tokens"),
        func.sum(log.completion_tokens).label("completion_tokens"),
        func.sum(log.reasoning_tokens).label("reasoning_tokens"),
        func.sum(log.total_tokens).label("total_tokens"),
        func.sum(latency).label("latency_sum"),
        func.count(latency).label("latency_count"),
    ]

    def bucket(row):
        return {key: row._mapping[key] or 0 for key in _empty_bucket()}

    if dimension is None:
        return bucket(query.with_entities(*fields).one())
    rows = query.with_entities(dimension.label("dimension"), *fields).group_by(dimension)
    return {row.dimension: bucket(row) for row in rows}


def _summarize(bucket) -> dict[str, Any]:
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
    end_date: date | None = None,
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
    today = (now + offset).date()
    if end_date is not None:
        if not isinstance(end_date, date) or isinstance(end_date, datetime):
            raise ValueError("end_date 必须为有效日期")
        if end_date > today:
            raise ValueError("end_date 不能晚于当前日期")
        if days and end_date.toordinal() < 2 * days + int(tz_offset_minutes > 0):
            raise ValueError("end_date 过早，无法计算当前及上一统计周期")

    base_query = _apply_dimension_filters(
        db.query(LlmUsageLog),
        task_type=clean_task,
        model=clean_model,
    )

    earliest_utc = base_query.with_entities(func.min(LlmUsageLog.created_at)).scalar()
    if isinstance(earliest_utc, str):
        earliest_dt = datetime.fromisoformat(earliest_utc.replace("Z", "+00:00"))
        if earliest_dt.tzinfo is not None:
            earliest_dt = earliest_dt.replace(tzinfo=None)
        earliest_date_str: str | None = (earliest_dt + offset).date().isoformat()
    elif isinstance(earliest_utc, datetime):
        earliest_date_str = (earliest_utc + offset).date().isoformat()
    else:
        earliest_date_str = None

    if days > 0:
        window_end = end_date or today
        start_date = window_end - timedelta(days=days - 1)
        start_utc = datetime.combine(start_date, time.min) - offset
        end_utc_exclusive = datetime.combine(window_end + timedelta(days=1), time.min) - offset
        current_query = base_query.filter(
            LlmUsageLog.created_at >= start_utc, LlmUsageLog.created_at < end_utc_exclusive
        )
        previous = base_query.filter(
            LlmUsageLog.created_at >= start_utc - timedelta(days=days),
            LlmUsageLog.created_at < start_utc,
        )
        prev_summary_full = _summarize(_aggregate(previous))
        previous_summary = {
            "total_calls": prev_summary_full["total_calls"],
            "total_tokens": prev_summary_full["total_tokens"],
            "cached_tokens": prev_summary_full["cached_tokens"],
            "cache_hit_rate": prev_summary_full["cache_hit_rate"],
        }
    else:
        window_end = today
        current_query = base_query
        previous_summary = None

    # 避免 SQLite 日期函数把午夜前的微秒舍入到次日。
    local_date = func.date(func.substr(LlmUsageLog.created_at, 1, 19), f"{tz_offset_minutes:+d} minutes")
    daily_buckets = {
        date.fromisoformat(day): bucket for day, bucket in _aggregate(current_query, local_date).items()
    }
    task_buckets = _aggregate(current_query, LlmUsageLog.task_type)
    model_buckets = _aggregate(current_query, LlmUsageLog.model)
    summary_core = _summarize({
        key: sum(bucket[key] for bucket in daily_buckets.values()) for key in _empty_bucket()
    })
    if days == 0:
        start_date = min(daily_buckets, default=today)

    daily_trend: list[dict[str, Any]] = []
    cursor = max(start_date, window_end - timedelta(days=_MAX_TREND_SPAN_DAYS - 1))
    while cursor <= window_end:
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

    recent_slice = (
        current_query.order_by(LlmUsageLog.created_at.desc(), LlmUsageLog.id.desc()).limit(15).all()
    )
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
            "end_date": window_end.isoformat(),
            "earliest_date": earliest_date_str,
            "today": today.isoformat(),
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
