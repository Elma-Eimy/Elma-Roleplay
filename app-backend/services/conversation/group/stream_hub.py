"""群聊后台生成任务的只读内存事件中心，用于单条回复 SSE 实时推送与断线快照续接。"""

import asyncio
import copy
import time
from dataclasses import dataclass, field


_RETENTION_SECONDS = 60.0
_MAX_EXPIRED_CHANNELS = 64
_QUEUE_MAXSIZE = 256


def _noop():
    return None


@dataclass
class OperationStreamChannel:
    """单次后台群聊操作对应的内存广播通道。"""

    session_id: int
    request_id: str
    operation_id: int
    round_id: int
    candidate_id: int
    kind: str
    stage: str = "queued"
    call_count: int = 0
    live_utterance: dict | None = None
    saved_utterances: list[dict] = field(default_factory=list)
    terminal_event: dict | None = None
    subscribers: set[asyncio.Queue] = field(default_factory=set)
    closed_at: float | None = None


class GroupStreamHub:
    """管理同一 GroupRuntimeOwner 下所有群聊请求的只读 SSE 订阅通道。"""

    def __init__(self):
        self._channels: dict[tuple[int, str], OperationStreamChannel] = {}

    def _prune(self, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now
        expired = [
            key
            for key, ch in self._channels.items()
            if ch.closed_at is not None and not ch.subscribers and (current - ch.closed_at) >= _RETENTION_SECONDS
        ]
        if len(expired) > _MAX_EXPIRED_CHANNELS or len(self._channels) > _MAX_EXPIRED_CHANNELS * 2:
            for key in expired:
                self._channels.pop(key, None)

    def _broadcast(self, channel: OperationStreamChannel, payload: dict | None) -> None:
        if not channel.subscribers:
            return
        for queue in tuple(channel.subscribers):
            if payload is None:
                while queue.full():
                    try:
                        queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                try:
                    queue.put_nowait(None)
                except asyncio.QueueFull:
                    pass
                channel.subscribers.discard(queue)
                continue
            try:
                queue.put_nowait(copy.deepcopy(payload))
            except asyncio.QueueFull:
                # 慢消费者触发降级信号并移出广播集，不阻塞后台生成主循环。
                channel.subscribers.discard(queue)
                while queue.qsize() > max(0, _QUEUE_MAXSIZE - 2):
                    try:
                        queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                try:
                    queue.put_nowait({"event": "fallback", "reason": "slow_consumer"})
                    queue.put_nowait(None)
                except asyncio.QueueFull:
                    pass

    def open(
        self,
        session_id: int,
        request_id: str,
        *,
        operation_id: int,
        round_id: int,
        candidate_id: int,
        kind: str,
    ) -> OperationStreamChannel:
        self._prune()
        key = (session_id, request_id)
        channel = OperationStreamChannel(
            session_id=session_id,
            request_id=request_id,
            operation_id=operation_id,
            round_id=round_id,
            candidate_id=candidate_id,
            kind=kind,
        )
        self._channels[key] = channel
        return channel

    def publish_stage(
        self,
        channel: OperationStreamChannel | None,
        stage: str,
        *,
        call_count: int | None = None,
    ) -> None:
        if channel is None or channel.terminal_event is not None:
            return
        channel.stage = stage
        if call_count is not None:
            channel.call_count = call_count
        payload = {
            "event": "stage",
            "round_id": channel.round_id,
            "candidate_id": channel.candidate_id,
            "stage": stage,
        }
        if call_count is not None:
            payload["call_count"] = call_count
        self._broadcast(channel, payload)

    def publish_speaker_start(
        self,
        channel: OperationStreamChannel | None,
        *,
        sequence: int,
        speaker_persona_id: int,
        speaker_name: str,
    ) -> None:
        if channel is None or channel.terminal_event is not None:
            return
        channel.stage = "speaking"
        channel.live_utterance = {
            "round_id": channel.round_id,
            "candidate_id": channel.candidate_id,
            "sequence": sequence,
            "speaker_persona_id": speaker_persona_id,
            "speaker_name": speaker_name,
            "content": "",
            "reasoning": "",
        }
        self._broadcast(
            channel,
            {
                "event": "speaker_start",
                "round_id": channel.round_id,
                "candidate_id": channel.candidate_id,
                "sequence": sequence,
                "speaker_persona_id": speaker_persona_id,
                "speaker_name": speaker_name,
            },
        )

    def publish_chunk(self, channel: OperationStreamChannel | None, text: str) -> None:
        if channel is None or channel.terminal_event is not None or not text or channel.live_utterance is None:
            return
        channel.live_utterance["content"] += text
        self._broadcast(
            channel,
            {
                "event": "chunk",
                "round_id": channel.round_id,
                "candidate_id": channel.candidate_id,
                "sequence": channel.live_utterance["sequence"],
                "speaker_persona_id": channel.live_utterance["speaker_persona_id"],
                "chunk": text,
            },
        )

    def publish_reasoning_chunk(self, channel: OperationStreamChannel | None, text: str) -> None:
        if channel is None or channel.terminal_event is not None or not text or channel.live_utterance is None:
            return
        channel.live_utterance["reasoning"] += text
        self._broadcast(
            channel,
            {
                "event": "reasoning_chunk",
                "round_id": channel.round_id,
                "candidate_id": channel.candidate_id,
                "sequence": channel.live_utterance["sequence"],
                "speaker_persona_id": channel.live_utterance["speaker_persona_id"],
                "reasoning_chunk": text,
            },
        )

    def publish_utterance_saved(
        self,
        channel: OperationStreamChannel | None,
        utterance: dict,
        *,
        revision: int,
        emotion_tag: str | None = None,
        affection_change: int | None = None,
    ) -> None:
        if channel is None or channel.terminal_event is not None:
            return
        channel.live_utterance = None
        channel.stage = "director"
        saved_copy = copy.deepcopy(utterance)
        channel.saved_utterances.append(saved_copy)
        payload = {
            "event": "utterance_saved",
            "round_id": channel.round_id,
            "candidate_id": channel.candidate_id,
            "revision": revision,
            "utterance": saved_copy,
        }
        if emotion_tag is not None:
            payload["emotion_tag"] = emotion_tag
        if affection_change is not None:
            payload["affection_change"] = affection_change
        self._broadcast(channel, payload)

    def publish_utterance_aborted(
        self,
        channel: OperationStreamChannel | None,
        *,
        reason: str,
    ) -> None:
        if channel is None or channel.terminal_event is not None or channel.live_utterance is None:
            return
        aborted = channel.live_utterance
        channel.live_utterance = None
        self._broadcast(
            channel,
            {
                "event": "utterance_aborted",
                "round_id": channel.round_id,
                "candidate_id": channel.candidate_id,
                "sequence": aborted["sequence"],
                "speaker_persona_id": aborted["speaker_persona_id"],
                "reason": reason,
            },
        )

    def finish(
        self,
        channel: OperationStreamChannel | None,
        *,
        status: str,
        finish_reason: str | None = None,
        error_code: str | None = None,
        revision: int | None = None,
    ) -> None:
        if channel is None or channel.terminal_event is not None:
            return
        if channel.live_utterance is not None:
            self.publish_utterance_aborted(channel, reason=error_code or status)
        channel.stage = "done"
        terminal = {
            "event": "done",
            "operation_id": channel.operation_id,
            "round_id": channel.round_id,
            "candidate_id": channel.candidate_id,
            "status": status,
            "finish_reason": finish_reason,
            "error_code": error_code,
            "revision": revision,
        }
        channel.terminal_event = terminal
        channel.closed_at = time.monotonic()
        self._broadcast(channel, terminal)
        self._broadcast(channel, None)

    def subscribe(self, session_id: int, request_id: str):
        self._prune()
        channel = self._channels.get((session_id, request_id))
        if channel is None:
            return None
        if channel.terminal_event is not None:
            return copy.deepcopy(channel.terminal_event), None, _noop
        snapshot = {
            "event": "snapshot",
            "operation_id": channel.operation_id,
            "round_id": channel.round_id,
            "candidate_id": channel.candidate_id,
            "kind": channel.kind,
            "stage": channel.stage,
            "call_count": channel.call_count,
            "live_utterance": copy.deepcopy(channel.live_utterance),
            "saved_utterances": copy.deepcopy(channel.saved_utterances),
        }
        queue: asyncio.Queue = asyncio.Queue(maxsize=_QUEUE_MAXSIZE)
        channel.subscribers.add(queue)

        def unsubscribe() -> None:
            channel.subscribers.discard(queue)

        return snapshot, queue, unsubscribe

    def close_all(self) -> None:
        now = time.monotonic()
        for channel in self._channels.values():
            if channel.terminal_event is not None:
                continue
            channel.closed_at = now
            self._broadcast(channel, {"event": "fallback", "reason": "shutdown"})
            self._broadcast(channel, None)


def get_group_stream_hub(runtime) -> GroupStreamHub:
    """从 GroupRuntimeOwner 懒获取群聊流事件中心。"""
    if runtime.stream_hub is None:
        runtime.stream_hub = GroupStreamHub()
    return runtime.stream_hub
