"""后台拥有接受事务、独立 Session 与执行权；请求取消只停止等待回执。"""
import asyncio
import logging
import time
from sqlalchemy.orm import Session
from core.config import settings
from core.locking import group_execution, require_group_runtime
from core.models import GroupRoundCandidate, GroupRoundOperation
from . import operation_service as operations, guards, query_service as queries
from . import generation_service as generation, checkpoint_service as checkpoints
from .call_snapshot import capture_group_calls, restore_group_calls
from .round_service import _execute_round, GroupRoundBudget
from .execution_scope import bind_target
from .stream_hub import get_group_stream_hub
from services.conversation.session_access import group_session_operation, SessionKindConflict
from services.infrastructure.llm_provider import group_model_session
from services.infrastructure.prompt_cache import (
    apply_claude_cache_control,
    is_cache_control_unsupported_error,
)
from services.infrastructure.token_usage import (
    extract_usage,
    is_stream_options_unsupported_error,
    record_llm_usage,
    track_async_stream,
)

logger = logging.getLogger(__name__)


@group_session_operation
async def submit_group_operation(session_id, client_request_id, kind, expected_group_revision, db,
                                 *, runtime, call_model=None, **options):
    guards.require_group(session_id, db)
    guards.require_clean_transaction(db)
    engine = db.get_bind()
    require_group_runtime(runtime, engine)
    if kind not in ("send", "regenerate", "resume"):
        raise guards.GroupSessionValidationError("后台入口只处理生成操作")
    request_id, request, fingerprint = operations._command(client_request_id, kind, expected_group_revision, **options)
    previous = operations._existing(session_id, request_id, fingerprint, db)
    if previous is not None:
        return previous
    if not runtime.accepting:
        raise SessionKindConflict("应用正在关闭")
    accepted = asyncio.get_running_loop().create_future()
    task = asyncio.create_task(_work(session_id, request_id, request, fingerprint, engine, runtime, accepted, call_model))
    # 创建与登记之间没有 await；关闭也能看到尚未取得执行权的任务。
    runtime.tasks.add(task)
    def completed(work):
        runtime.tasks.discard(work)
        if not accepted.done():
            accepted.set_result((False, SessionKindConflict("后台任务在接受前已停止")))
        if not work.cancelled():
            work.exception()
    task.add_done_callback(completed)
    ok, result = await asyncio.shield(accepted)
    if not ok:
        raise result
    return result


async def _work(session_id, request_id, request, fingerprint, engine, runtime, accepted, call_model):
    with Session(engine, autoflush=False) as db:
        async with group_execution(session_id, engine, runtime) as execution:
            scope = None
            target = None
            op_key = None
            hub = None
            stream_channel = None
            try:
                snapshot = None
                if request["kind"] != "resume":
                    snapshot = await generation._database(capture_group_calls, session_id, db,
                        model=request["model"], thinking_mode=request["thinking_mode"], reasoning_effort=request["reasoning_effort"])
                cancelled = False
                try:
                    receipt, created = await generation._database(operations._accept, session_id, request_id,
                                                                  request, fingerprint, snapshot, db, True)
                except generation._DatabaseCancelled as exc:
                    if not isinstance(exc.result, tuple):
                        raise
                    receipt, created = exc.result
                    cancelled = True
                if not created:
                    accepted.set_result((True, receipt))
                    return
                op_key = (session_id, receipt["operation_id"])
                runtime.operation_tasks[op_key] = asyncio.current_task()
                scope = bind_target(execution, receipt, db)
                target = dict(round_id=scope.round_id, candidate_id=scope.candidate_id,
                              revision=receipt["accepted"]["candidate_revision"])
                hub = get_group_stream_hub(runtime)
                stream_channel = hub.open(
                    session_id,
                    request_id,
                    operation_id=receipt["operation_id"],
                    round_id=scope.round_id,
                    candidate_id=scope.candidate_id,
                    kind=request["kind"],
                )
                accepted.set_result((True, receipt))
                if cancelled:
                    raise asyncio.CancelledError
                progress = await generation._database(checkpoints.start, scope, target["revision"], db)
                if snapshot is None:
                    snapshot, _ = restore_group_calls(db.get(GroupRoundCandidate, scope.candidate_id), guards.member_ids(session_id, db))
                    db.rollback()
                budget = GroupRoundBudget(max(1, progress["remaining"]), 300, snapshot.call_timeout, director_ending=snapshot.director_ending)
                async def execute(invoke, *, compress_context=False):
                    return await _execute_round(session_id, progress["user_content"], db, execution, snapshot, budget,
                        invoke, False, 2, target=target, scope=scope, progress=progress,
                        compress_context=compress_context, user_mode=progress.get("user_mode", "message"),
                        stream_hub=hub, stream_channel=stream_channel)
                if progress["remaining"] == 0 or call_model is not None:
                    result = await execute(call_model)
                else:
                    async with group_model_session(snapshot.connection, timeout=snapshot.call_timeout) as client:
                        async def invoke(stage, parameters):
                            started = time.monotonic()
                            model_name = str(parameters.get("model") or "")
                            raw_messages = parameters.get("messages")
                            request_messages, cache_applied = (
                                apply_claude_cache_control(
                                    model_name,
                                    raw_messages,
                                    enabled=bool(getattr(settings, "LLM_CLAUDE_PROMPT_CACHE", True)),
                                )
                                if isinstance(raw_messages, list)
                                else (raw_messages, False)
                            )
                            request_params = dict(parameters)
                            if cache_applied:
                                request_params["messages"] = request_messages
                            if stage == "role_generation":
                                stream_params = {**request_params, "stream": True}
                                added_stream_options = "stream_options" not in stream_params
                                if added_stream_options:
                                    stream_params["stream_options"] = {"include_usage": True}
                                while True:
                                    try:
                                        stream = await client.chat.completions.create(**stream_params)
                                        break
                                    except Exception as exc:
                                        if added_stream_options and is_stream_options_unsupported_error(exc):
                                            stream_params.pop("stream_options", None)
                                            added_stream_options = False
                                            continue
                                        if cache_applied and is_cache_control_unsupported_error(exc):
                                            stream_params["messages"] = raw_messages
                                            cache_applied = False
                                            continue
                                        raise
                                return track_async_stream(
                                    stream,
                                    model=model_name,
                                    started=started,
                                    task_type="group_chat",
                                    session_id=session_id,
                                )
                            try:
                                response = await client.chat.completions.create(**request_params)
                            except Exception as exc:
                                if not (cache_applied and is_cache_control_unsupported_error(exc)):
                                    raise
                                fallback_params = {**request_params, "messages": raw_messages}
                                response = await client.chat.completions.create(**fallback_params)
                            try:
                                await asyncio.to_thread(
                                    record_llm_usage,
                                    model=model_name,
                                    usage=extract_usage(response),
                                    latency_ms=round((time.monotonic() - started) * 1000),
                                    is_stream=False,
                                    task_type="group_director",
                                    session_id=session_id,
                                )
                            except Exception:
                                pass
                            return response
                        result = await execute(invoke, compress_context=True)
                if isinstance(result, dict) and result.get("error_code"):
                    hub.finish(
                        stream_channel,
                        status="failed",
                        error_code=result["error_code"],
                        revision=result.get("revision"),
                    )
                else:
                    hub.finish(
                        stream_channel,
                        status="succeeded",
                        finish_reason=result.get("finish_reason") if isinstance(result, dict) else None,
                        revision=result.get("revision") if isinstance(result, dict) else None,
                    )
                return result
            except BaseException as exc:
                if scope is not None:
                    try:
                        await generation._database(checkpoints.fail, scope, target["revision"],
                            "cancelled" if isinstance(exc, asyncio.CancelledError) else "execution_failed", db)
                    except BaseException as marker_error:
                        logger.warning("后台群聊收敛未完成 error_type=%s", type(marker_error).__name__)
                if hub is not None and stream_channel is not None:
                    hub.finish(
                        stream_channel,
                        status="failed",
                        error_code="cancelled" if isinstance(exc, asyncio.CancelledError) else "execution_failed",
                        revision=target.get("revision") if target else None,
                    )
                if not accepted.done():
                    accepted.set_result((False, exc))
                if isinstance(exc, asyncio.CancelledError):
                    raise
                logger.warning("后台群聊未完成 error_type=%s", type(exc).__name__)
            finally:
                if hub is not None and stream_channel is not None:
                    hub.finish(
                        stream_channel,
                        status="failed",
                        error_code="execution_failed",
                        revision=target.get("revision") if target else None,
                    )
                if op_key is not None:
                    runtime.operation_tasks.pop(op_key, None)


@group_session_operation
async def cancel_group_operation(session_id, operation_id, db, *, runtime):
    """安全请求取消活动中的群聊生成任务，并等待后台完成检查点收敛与锁释放。"""
    guards.require_group(session_id, db)
    guards.require_clean_transaction(db)
    guards.positive(operation_id, "操作 ID")
    require_group_runtime(runtime, db.get_bind())
    operation = db.query(GroupRoundOperation).filter_by(id=operation_id, session_id=session_id).first()
    if operation is None:
        raise guards.GroupSessionNotFound("群聊操作不存在")
    request_id = operation.client_request_id
    db.rollback()

    task = runtime.operation_tasks.get((session_id, operation_id))
    cancel_requested = False
    if task is not None and not task.done():
        task.cancel()
        cancel_requested = True
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=5.0)
        except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
            pass

    detail = queries.get_group_request(session_id, request_id, db)
    return {**detail, "cancel_requested": cancel_requested}
