"""群聊只读 SSE 实时事件流、尾部安全截断、中途快照与取消/超时清理测试。"""
import asyncio
import json
from types import SimpleNamespace
import unittest
from uuid import uuid4

from application.group_runtime import group_runtime
from core.locking import is_session_locked
from core.models import GroupContentItem, GroupRoundOperation
from services.conversation.group import background_service as background
from services.conversation.group.stream_hub import get_group_stream_hub
from tests.support.group.background import GroupBackgroundFixture, Model


class _FakeAsyncStream:
    def __init__(self, chunks, *, hold_after=None, gate=None):
        self._chunks = list(chunks)
        self._index = 0
        self._hold_after = hold_after
        self._gate = gate
        self.closed = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._hold_after is not None and self._index == self._hold_after and self._gate is not None:
            await self._gate.wait()
        if self._index >= len(self._chunks):
            raise StopAsyncIteration
        item = self._chunks[self._index]
        self._index += 1
        return item

    async def close(self):
        self.closed = True


def _chunk(content=None, reasoning=None, finish_reason=None):
    delta = SimpleNamespace(content=content, reasoning_content=reasoning)
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=finish_reason)])


class GroupStreamingTests(GroupBackgroundFixture, unittest.TestCase):
    def test_streaming_role_utterance_delivers_relay_events_and_hides_xml_and_reasoning(self):
        sid, ids = self.group()

        async def scenario(owner):
            base = Model(ids, steps=2)
            xml_one = '<reply>这是第一段足够长用来穿过二十四字符保护窗口的完整台词内容。</reply><status emotion="开心" affection_change="2"/><state_update>{"scene":"走廊"}</state_update>'
            xml_two = '<reply>这是第二位成员接茬回应并且同样超过二十四个字符的台词正文。</reply><status emotion="平静" affection_change="1"/>'
            turn_streams = [
                _FakeAsyncStream([
                    _chunk(reasoning="先分析一下当前局势。"),
                    *[_chunk(content=xml_one[i:i + 4]) for i in range(0, len(xml_one), 4)],
                    _chunk(finish_reason="stop"),
                ]),
                _FakeAsyncStream([
                    _chunk(reasoning="顺着刚才的话接下去。"),
                    *[_chunk(content=xml_two[i:i + 5]) for i in range(0, len(xml_two), 5)],
                    _chunk(finish_reason="stop"),
                ]),
            ]
            stream_idx = 0

            async def streaming_model(stage, parameters):
                nonlocal stream_idx
                if stage == "role_generation":
                    base.calls.append((stage, parameters))
                    base.saved += 1
                    stream = turn_streams[stream_idx]
                    stream_idx += 1
                    return stream
                return await base(stage, parameters)

            request_id = str(uuid4())
            receipt = await self.submit(sid, owner, streaming_model, request_id=request_id)
            hub = get_group_stream_hub(owner)
            snapshot, queue, unsubscribe = hub.subscribe(sid, request_id)
            events = [snapshot]
            try:
                if queue is not None:
                    while True:
                        ev = await asyncio.wait_for(queue.get(), 5.0)
                        if ev is None:
                            break
                        events.append(ev)
            finally:
                unsubscribe()
            await self.drain(owner)

            self.assertEqual("done", events[-1]["event"])
            self.assertEqual("succeeded", events[-1]["status"])
            self.assertEqual("wait_user", events[-1]["finish_reason"])
            speakers = [ev["speaker_persona_id"] for ev in events if ev["event"] == "speaker_start"]
            self.assertEqual(list(ids), speakers)
            saved_events = [ev for ev in events if ev["event"] == "utterance_saved"]
            self.assertEqual(2, len(saved_events))

            # 每位成员流出的 chunk 拼接应与落库纯正文一致，且不包含 XML 标签。
            for pid, saved_ev in zip(ids, saved_events):
                chunk_text = "".join(
                    ev["chunk"]
                    for ev in events
                    if ev["event"] == "chunk" and ev["speaker_persona_id"] == pid
                )
                self.assertEqual(saved_ev["utterance"]["content"], chunk_text)
                self.assertNotIn("<reply>", chunk_text)
                self.assertNotIn("<status", chunk_text)
                self.assertNotIn("<state_update", chunk_text)

            reasoning_events = [ev["reasoning_chunk"] for ev in events if ev["event"] == "reasoning_chunk"]
            self.assertEqual(["先分析一下当前局势。", "顺着刚才的话接下去。"], reasoning_events)

            rows = self.db.query(GroupContentItem).filter_by(
                candidate_id=receipt["accepted"]["candidate_id"], kind="utterance"
            ).order_by(GroupContentItem.sequence).all()
            self.assertEqual(2, len(rows))
            self.assertEqual("这是第一段足够长用来穿过二十四字符保护窗口的完整台词内容。", rows[0].content)
            self.assertEqual("这是第二位成员接茬回应并且同样超过二十四个字符的台词正文。", rows[1].content)
            self.assertTrue(all(s.closed for s in turn_streams))

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_late_subscriber_receives_snapshot_with_partial_live_prefix_and_saved_prefix(self):
        sid, ids = self.group()

        async def scenario(owner):
            base = Model(ids, steps=2)
            first_saved = asyncio.Event()
            mid_second = asyncio.Event()
            release_second = asyncio.Event()

            xml_one = "<reply>第一位成员的完整发言内容，先落库保存。</reply><status emotion=\"平静\" affection_change=\"1\"/>"
            part_two = "<reply>第二位成员已经先说出了很长一段足够越过二十四个字符安全窗的前缀内容"
            tail_two = "，接着补完剩余台词。</reply><status emotion=\"开心\" affection_change=\"1\"/>"

            class _GatedSecondStream:
                def __init__(self):
                    self.step = 0
                    self.closed = False

                def __aiter__(self):
                    return self

                async def __anext__(self):
                    if self.step == 0:
                        self.step = 1
                        return _chunk(reasoning="正在思考接话。")
                    if self.step == 1:
                        self.step = 2
                        return _chunk(content=part_two)
                    if self.step == 2:
                        self.step = 3
                        mid_second.set()
                        await release_second.wait()
                        return _chunk(content=tail_two, finish_reason="stop")
                    raise StopAsyncIteration

                async def close(self):
                    self.closed = True

            call_no = 0

            async def model(stage, parameters):
                nonlocal call_no
                if stage == "role_generation":
                    call_no += 1
                    base.calls.append((stage, parameters))
                    base.saved += 1
                    if call_no == 1:
                        return _FakeAsyncStream([_chunk(content=xml_one, finish_reason="stop")])
                    first_saved.set()
                    return _GatedSecondStream()
                return await base(stage, parameters)

            request_id = str(uuid4())
            await self.submit(sid, owner, model, request_id=request_id)
            await asyncio.wait_for(first_saved.wait(), 5.0)
            await asyncio.wait_for(mid_second.wait(), 5.0)

            hub = get_group_stream_hub(owner)
            snapshot, queue, unsubscribe = hub.subscribe(sid, request_id)
            try:
                self.assertEqual("snapshot", snapshot["event"])
                self.assertEqual("speaking", snapshot["stage"])
                self.assertEqual(1, len(snapshot["saved_utterances"]))
                self.assertIsNotNone(snapshot["live_utterance"])
                self.assertEqual(ids[1], snapshot["live_utterance"]["speaker_persona_id"])
                self.assertTrue(len(snapshot["live_utterance"]["content"]) > 0)
                self.assertEqual("正在思考接话。", snapshot["live_utterance"]["reasoning"])

                release_second.set()
                events = []
                while True:
                    ev = await asyncio.wait_for(queue.get(), 5.0)
                    if ev is None:
                        break
                    events.append(ev)
            finally:
                unsubscribe()
            await self.drain(owner)
            self.assertEqual("done", events[-1]["event"])
            self.assertEqual("succeeded", events[-1]["status"])

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_cancel_mid_stream_closes_upstream_stream_and_publishes_aborted_and_done(self):
        sid, ids = self.group()

        async def scenario(owner):
            base = Model(ids, steps=2)
            entered_second = asyncio.Event()
            never_finish = asyncio.Event()
            gated_stream = _FakeAsyncStream(
                [_chunk(content="<reply>被打断前说了一部分超过二十四字的内容用来触发流式显示"), _chunk(content="后续未完")],
                hold_after=1,
                gate=never_finish,
            )
            call_no = 0

            async def model(stage, parameters):
                nonlocal call_no
                if stage == "role_generation":
                    call_no += 1
                    base.calls.append((stage, parameters))
                    base.saved += 1
                    if call_no == 1:
                        return _FakeAsyncStream([_chunk(content='<reply>第一条已完成发言</reply><status emotion="平静" affection_change="1"/>', finish_reason="stop")])
                    entered_second.set()
                    return gated_stream
                return await base(stage, parameters)

            request_id = str(uuid4())
            receipt = await self.submit(sid, owner, model, request_id=request_id)
            hub = get_group_stream_hub(owner)
            snapshot, queue, unsubscribe = hub.subscribe(sid, request_id)
            await asyncio.wait_for(entered_second.wait(), 5.0)
            await asyncio.sleep(0.05)

            cancelled = await background.cancel_group_operation(sid, receipt["operation_id"], self.db, runtime=owner)
            self.assertEqual("failed", cancelled["status"])
            self.assertEqual("cancelled", cancelled["error_code"])

            events = [snapshot]
            try:
                while queue is not None:
                    ev = await asyncio.wait_for(queue.get(), 5.0)
                    if ev is None:
                        break
                    events.append(ev)
            finally:
                unsubscribe()

            self.assertTrue(gated_stream.closed)
            self.assertFalse(is_session_locked(sid))
            self.assertTrue(any(ev["event"] == "utterance_aborted" for ev in events))
            self.assertEqual("done", events[-1]["event"])
            self.assertEqual("failed", events[-1]["status"])
            self.assertEqual("cancelled", events[-1]["error_code"])

            rows = self.db.query(GroupContentItem).filter_by(
                candidate_id=receipt["accepted"]["candidate_id"], kind="utterance"
            ).all()
            self.assertEqual(1, len(rows))
            self.assertEqual("第一条已完成发言", rows[0].content)

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_stream_chunk_timeout_aborts_and_closes_upstream_stream(self):
        sid, ids = self.group()

        async def scenario(owner):
            base = Model(ids, steps=1)
            never_finish = asyncio.Event()
            stalled_stream = _FakeAsyncStream(
                [_chunk(content="<reply>开场一句"), _chunk(content="永远等不到的结尾")],
                hold_after=1,
                gate=never_finish,
            )

            async def model(stage, parameters):
                if stage == "role_generation":
                    base.calls.append((stage, parameters))
                    base.saved += 1
                    return stalled_stream
                return await base(stage, parameters)

            request_id = str(uuid4())
            with self.settings_timeout(0.08):
                receipt = await self.submit(sid, owner, model, request_id=request_id)
                hub = get_group_stream_hub(owner)
                _, queue, unsubscribe = hub.subscribe(sid, request_id)
                events = []
                try:
                    while queue is not None:
                        ev = await asyncio.wait_for(queue.get(), 5.0)
                        if ev is None:
                            break
                        events.append(ev)
                finally:
                    unsubscribe()
                await self.drain(owner)

            self.assertTrue(stalled_stream.closed)
            self.assertTrue(any(ev["event"] == "utterance_aborted" and ev["reason"] == "timeout" for ev in events))
            self.assertEqual("done", events[-1]["event"])
            self.assertEqual("failed", events[-1]["status"])
            self.assertEqual("timeout", events[-1]["error_code"])
            op = self.db.get(GroupRoundOperation, receipt["operation_id"])
            self.assertEqual(("failed", "timeout"), (op.status, op.error_code))

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_slow_consumer_gets_fallback_without_blocking_background_worker(self):
        sid, ids = self.group()

        async def scenario(owner):
            base = Model(ids, steps=1)
            xml = "<reply>" + ("长句" * 160) + "</reply><status emotion=\"平静\" affection_change=\"1\"/>"
            pieces = [_chunk(content=xml[i:i + 1]) for i in range(len(xml))]
            pieces.append(_chunk(finish_reason="stop"))
            entered = asyncio.Event()
            release = asyncio.Event()

            async def model(stage, parameters):
                if stage == "role_generation":
                    base.calls.append((stage, parameters))
                    base.saved += 1
                    entered.set()
                    await release.wait()
                    return _FakeAsyncStream(pieces)
                return await base(stage, parameters)

            request_id = str(uuid4())
            receipt = await self.submit(sid, owner, model, request_id=request_id)
            await asyncio.wait_for(entered.wait(), 5.0)
            hub = get_group_stream_hub(owner)
            _, slow_queue, unsubscribe = hub.subscribe(sid, request_id)
            release.set()
            await self.drain(owner)
            drained = []
            try:
                while not slow_queue.empty():
                    item = slow_queue.get_nowait()
                    if item is not None:
                        drained.append(item)
            finally:
                unsubscribe()

            op = self.db.get(GroupRoundOperation, receipt["operation_id"])
            self.assertEqual("succeeded", op.status)
            self.assertEqual("fallback", drained[-1]["event"])
            self.assertEqual("slow_consumer", drained[-1]["reason"])

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def settings_timeout(self, seconds):
        from contextlib import contextmanager
        from unittest.mock import patch
        from services.conversation.group import call_snapshot

        @contextmanager
        def _ctx():
            with patch.object(call_snapshot.settings, "LLM_TIMEOUT", seconds):
                yield

        return _ctx()


if __name__ == "__main__":
    unittest.main(verbosity=2)
