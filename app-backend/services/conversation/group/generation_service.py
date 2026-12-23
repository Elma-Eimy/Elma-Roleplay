"""持有会话执行权完成一次群聊发言，复用单聊 XML 解析并原子保存。"""
import asyncio
import inspect
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from types import SimpleNamespace

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import text

from core.locking import group_execution, require_group_execution, require_group_runtime
from . import history_service as history
from .session_service import _begin_write
from . import guards
from . import candidate_state as candidate_state
from .execution_scope import GroupTargetScope
from .context_service import build_member_context
from .session_service import GroupSessionValidationError
from services.conversation.role_state_schema import merge_state, encode_state, has_relationship_change
from services.conversation.session_access import group_session_operation, SessionKindConflict
from services.infrastructure.llm_provider import get_llm_provider
from .unit_protocol import UnitPlan

logger = logging.getLogger(__name__)

class _MemberMessages(list):
    """仅恢复编译时的本地断点，序列化给模型时仍为原消息数组。"""

    def __init__(self, messages, breakpoints):
        super().__init__(messages)
        self.cache_breakpoints = breakpoints


class GroupGenerationError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__("群聊发言未完成：" + code)


@dataclass(frozen=True)
class ProposedGroupUtterance:
    speaker_persona_id: int
    content: str


class _DatabaseCancelled(asyncio.CancelledError):
    def __init__(self, result):
        self.result = result
        self.committed_revision = None


async def _database(operation, *args, **kwargs):
    scope = kwargs.get("scope") or next((arg for arg in args if isinstance(arg, GroupTargetScope)), None)
    if scope is not None:
        require_group_execution(scope.execution, scope.session_id, scope.execution.owner.engine)
        if getattr(scope.execution, "target_scope", None) is not scope:
            raise RuntimeError("持久目标作用域不属于当前执行")
    work = asyncio.create_task(run_in_threadpool(partial(operation, *args, **kwargs)))
    cancelled = False
    while True:
        try:
            result = await asyncio.shield(work)
            break
        except asyncio.CancelledError:
            if work.cancelled():
                raise
            cancelled = True
        except Exception:
            # 已接受的取消优先；线程结束仍须被等待，不能变成可重试的生成错误。
            if cancelled:
                raise _DatabaseCancelled(None) from None
            raise
    if cancelled:
        raise _DatabaseCancelled(result)
    return result


def _parse(raw, context):
    from services.conversation.reply_parser import extract_xml_block
    if not isinstance(raw, str):
        raise GroupGenerationError('invalid_output')
    if isinstance(raw, str) and raw.lstrip().startswith('{'):
        try:
            retired = json.loads(raw)
        except ValueError:
            retired = None
        if isinstance(retired, dict) and {'units', 'status'} <= retired.keys():
            raise GroupGenerationError('invalid_output')
    parsed = extract_xml_block(raw)
    if not parsed['reply'].strip():
        raise GroupGenerationError('invalid_output')
    patch = parsed.get('role_state_patch')
    if patch and set(patch.get('characters', {})) - {context.speaker_name}:
        logger.warning("state_update result=foreign_actor")
        parsed["affection_change"] = 0
        patch = None
    if patch:
        state = json.loads(context.state_json)
        merge_state(state, patch)
        if parsed['affection_change'] and not has_relationship_change(state, patch):
            parsed['affection_change'] = 0
    return (parsed['reply'], parsed['emotion_tag'], max(-5, min(5, parsed['affection_change'])),
            encode_state(patch) if patch else None)


def _save(session_id, candidate_id, persona_id, revision, result, visible_to, db, runtime, *, model=None, scope=None):
    require_group_runtime(runtime, db.get_bind())
    body, emotion, affection, patch = result[:4]
    plan = visible_to if isinstance(visible_to, UnitPlan) else None
    if plan:
        visible_to = tuple(sorted(set.intersection(*(set(ids) for ids in plan.audiences))))
    return history._append(session_id, candidate_id, persona_id, body, visible_to, revision, db,
        emotion_tag=emotion, affection_change=affection, role_state_patch=patch, unit_plan=plan, model=model, scope=scope)


def _fail(session_id, candidate_id, revision, db, runtime, code):
    require_group_runtime(runtime, db.get_bind())
    try:
        _begin_write(db)
        _, candidate = guards.require_writable_candidate(session_id, candidate_id, revision, db)
        candidate_state.fail(candidate, code)
        group = guards.require_group(session_id, db)
        group.group_revision += 1
        group.updated_at = datetime.utcnow()
        committed_revision = candidate.revision
        db.commit()
        return committed_revision
    except (SessionKindConflict, guards.GroupSessionNotFound):
        db.rollback()
        # 外部已经结束、删除或推进候选时，旧请求不改写新状态。
    except BaseException:
        db.rollback()
        raise


@group_session_operation
async def generate_group_utterance(session_id, candidate_id, speaker_persona_id, expected_revision,
                                   db, *, runtime, decide_visibility, model=None):
    guards.require_group(session_id, db)
    guards.require_clean_transaction(db)
    require_group_runtime(runtime, db.get_bind())
    guards.positive(speaker_persona_id, "发言成员")
    async with group_execution(session_id, db.get_bind(), runtime) as execution:
        return await _generate_with_execution(session_id, candidate_id, speaker_persona_id, expected_revision,
            db, execution=execution, decide_visibility=decide_visibility, model=model)


def _error_reason(exc):
    if isinstance(exc, asyncio.CancelledError):
        return "cancelled"
    if isinstance(exc, TimeoutError):
        return "timeout"
    code = getattr(exc, "code", None)
    return code if isinstance(code, str) and code else "execution_failed"


async def _consume_role_response(response, *, deadline=None, on_chunk=None, on_reasoning=None):
    if not hasattr(response, "__aiter__"):
        return response, None
    from services.conversation.reply_parser import extract_stream_reply_prefix

    iterator = response.__aiter__()
    accumulated_text = ""
    emitted_reply = ""
    finish_reason = None
    stream_guard_chars = 24
    try:
        while True:
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                try:
                    chunk = await asyncio.wait_for(iterator.__anext__(), timeout=remaining)
                except asyncio.TimeoutError:
                    raise TimeoutError from None
            else:
                chunk = await iterator.__anext__()
            choices = getattr(chunk, "choices", None)
            if not choices:
                continue
            choice = choices[0]
            chunk_finish = getattr(choice, "finish_reason", None)
            if chunk_finish:
                finish_reason = chunk_finish
            delta = getattr(choice, "delta", None)
            if delta is None:
                continue
            reasoning_delta = getattr(delta, "reasoning_content", None) or ""
            if reasoning_delta and on_reasoning is not None:
                on_reasoning(reasoning_delta)
            content_delta = getattr(delta, "content", None) or ""
            if not content_delta:
                continue
            accumulated_text += content_delta
            parsed_so_far = extract_stream_reply_prefix(accumulated_text)
            safe_length = max(0, len(parsed_so_far) - stream_guard_chars)
            if parsed_so_far.startswith(emitted_reply) and safe_length > len(emitted_reply):
                piece = parsed_so_far[len(emitted_reply):safe_length]
                emitted_reply += piece
                if on_chunk is not None:
                    on_chunk(piece)
    except StopAsyncIteration:
        pass
    finally:
        close_fn = getattr(response, "aclose", None) or getattr(response, "close", None)
        if callable(close_fn):
            try:
                closed = close_fn()
                if inspect.isawaitable(closed):
                    await closed
            except Exception:
                pass
    normalized = SimpleNamespace(choices=[SimpleNamespace(finish_reason=finish_reason,
                                                          message=SimpleNamespace(content=accumulated_text))])
    return normalized, emitted_reply


async def _generate_with_execution(session_id, candidate_id, speaker_persona_id, expected_revision,
                                   db, *, execution, decide_visibility, model=None, call_model=None,
                                   generation_parameters_json=None, history_limit=None, fail_candidate=True, scope=None,
                                   stream_hub=None, stream_channel=None):
    require_group_execution(execution, session_id, db.get_bind())
    if scope is not None and scope.execution is not execution:
        raise RuntimeError("不能借用其他任务的持久目标")
    runtime = execution.owner
    failure_revision = expected_revision
    prepared = False
    speaker_started = False
    try:
        context = await _database(build_member_context, session_id, speaker_persona_id,
            candidate_id, expected_revision, db, model=model, generation_parameters_json=generation_parameters_json,
            history_limit=history_limit, **({"scope": scope} if scope is not None else {}))
        if context.protocol_version == 2 and not context.shared_chat:
            raise GroupSessionValidationError("旧群聊生成链路已移除，请重新生成共同群聊候选")
        prepared = True
        parameters = json.loads(context.generation_json)
        if getattr(context, "cache_breakpoints", None) is not None:
            parameters["messages"] = _MemberMessages(parameters["messages"], context.cache_breakpoints)
        if 'response_format' in parameters:
            raise GroupSessionValidationError("角色生成只支持单聊 XML，不能附加 JSON 格式参数")
        if stream_hub is not None and stream_channel is not None:
            stream_hub.publish_speaker_start(
                stream_channel,
                sequence=context.next_sequence,
                speaker_persona_id=speaker_persona_id,
                speaker_name=context.speaker_name,
            )
            speaker_started = True
        emitted_reply = None

        async def consume_stream(raw_response, call_deadline=None):
            nonlocal emitted_reply
            normalized, emitted_reply = await _consume_role_response(
                raw_response,
                deadline=call_deadline,
                on_chunk=(lambda text: stream_hub.publish_chunk(stream_channel, text))
                if stream_hub is not None and stream_channel is not None else None,
                on_reasoning=(lambda text: stream_hub.publish_reasoning_chunk(stream_channel, text))
                if stream_hub is not None and stream_channel is not None else None,
            )
            return normalized

        if call_model is None:
            raw_response = await get_llm_provider().generate_async(**parameters, _group_no_retry=True)
            response = await consume_stream(raw_response)
        elif getattr(call_model, "_accepts_stream_consumer", False):
            response = await call_model(parameters, consume_stream)
        else:
            raw_response = await call_model(parameters)
            response = await consume_stream(raw_response)
        choice = response.choices[0]
        if choice.finish_reason not in (None, "stop"):
            logger.warning("state_update result=incomplete_output")
            raise GroupGenerationError("incomplete_output")
        result = _parse(choice.message.content, context)
        if (emitted_reply is not None and stream_hub is not None and stream_channel is not None
                and result[0].startswith(emitted_reply) and len(result[0]) > len(emitted_reply)):
            stream_hub.publish_chunk(stream_channel, result[0][len(emitted_reply):])
        audience = await decide_visibility(ProposedGroupUtterance(speaker_persona_id, result[0]))
        try:
            saved = await _database(_save, session_id, candidate_id, speaker_persona_id,
                expected_revision, result, audience, db, runtime,
                **({"model": parameters.get("model")} if context.protocol_version == 2 else {}),
                **({"scope": scope} if scope is not None else {}))
        except _DatabaseCancelled as exc:
            if isinstance(exc.result, dict):
                failure_revision = exc.result["revision"]
                exc.committed_revision = failure_revision
            raise
        if stream_hub is not None and stream_channel is not None and speaker_started:
            stream_hub.publish_utterance_saved(
                stream_channel,
                {
                    "item_id": saved["item_id"],
                    "sequence": saved["sequence"],
                    "speaker_persona_id": speaker_persona_id,
                    "speaker_name": context.speaker_name,
                    "content": result[0],
                    "created_at": saved.get("created_at") or datetime.utcnow().isoformat(),
                },
                revision=saved["revision"],
                emotion_tag=result[1],
                affection_change=result[2],
            )
            speaker_started = False
        return saved
    except BaseException as exc:
        if speaker_started and stream_hub is not None and stream_channel is not None:
            stream_hub.publish_utterance_aborted(stream_channel, reason=_error_reason(exc))
        # 参数或归属校验未通过时不结束其他成员正在使用的候选。
        if isinstance(exc, _DatabaseCancelled) and not prepared:
            prepared = hasattr(exc.result, "candidate_id")
        # 整轮调用由外层统一结束候选，避免内外两次失败写入丢失提交版本。
        if fail_candidate and prepared and runtime.active:
            code = "cancelled" if isinstance(exc, asyncio.CancelledError) else (
                exc.code if isinstance(exc, GroupGenerationError) else "execution_failed")
            try:
                await _database(_fail, session_id, candidate_id, failure_revision, db, runtime, code)
            except Exception as marker_error:
                # 失败标记不可写时，仍保留原始错误/取消，不向调用方暴露数据库正文参数。
                logger.warning("群聊失败标记未保存 error_type=%s", type(marker_error).__name__)
        if isinstance(exc, (asyncio.CancelledError, SessionKindConflict, GroupSessionValidationError, GroupGenerationError)):
            raise
        raise GroupGenerationError("execution_failed") from None
