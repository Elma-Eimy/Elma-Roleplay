"""后台接受、检查点续接、候选隔离与持久预算；仅临时库和假模型。"""
from tests.support.group.background import GroupBackgroundFixture, Model
import asyncio
import json
import unittest
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4
from unittest.mock import patch
from core.models import GroupRound, GroupRoundCandidate, GroupRoundOperation, GroupContentItem, GroupDirectorStep
from core.locking import is_session_locked, stop_group_executions
from application.group_runtime import group_runtime
from services.conversation.group import background_service as background, checkpoint_service as checkpoints
from services.conversation.group import operation_service as operations, generation_service as generation
from services.conversation.group.query_service import get_group_request
from services.conversation.session_access import SessionKindConflict
from scripts.group_chat_prototype.worker import _response


class GroupBackgroundTests(GroupBackgroundFixture, unittest.TestCase):
    def test_activity_exposes_only_the_currently_dispatched_speaker(self):
        sid, ids = self.group()

        async def scenario(owner):
            director_entered, director_release = asyncio.Event(), asyncio.Event()
            role_entered, role_release = asyncio.Event(), asyncio.Event()
            model = Model(ids)

            async def wait(stage, parameters):
                if stage == "next_action" and not model.saved:
                    director_entered.set()
                    await director_release.wait()
                if stage == "role_generation":
                    role_entered.set()
                    await role_release.wait()
                return await model(stage, parameters)

            request_id = str(uuid4())
            seen, revision = self.observed(sid)
            await background.submit_group_operation(sid, request_id, "send", revision, self.db,
                runtime=owner, call_model=wait, **seen, user_content="hello", model="fixture")

            def active():
                with self.sessions() as reader:
                    return get_group_request(sid, request_id, reader)["current"]["active_operation"]

            try:
                await asyncio.wait_for(director_entered.wait(), 5)
                self.assertIsNone(active()["speaking_persona_id"])
                director_release.set()
                await asyncio.wait_for(role_entered.wait(), 5)
                self.assertEqual(ids[0], active()["speaking_persona_id"])
            finally:
                director_release.set()
                role_release.set()
                await self.drain(owner)
            self.assertIsNone(active())

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_send_succeeds_and_commits_budget_audit_and_operation(self):
        sid, ids = self.group()
        model = Model(ids)
        async def scenario(owner):
            receipt = await self.submit(sid, owner, model)
            self.assertEqual("queued", receipt["status"])
            await self.drain(owner)
            candidate = self.candidate(receipt)
            self.assertEqual(("awaiting_confirmation", "done"), (candidate.status, candidate.checkpoint))
            operation = self.db.get(GroupRoundOperation, receipt["operation_id"])
            self.assertEqual(("succeeded", 3), (operation.status, operation.call_count))
            self.assertEqual(["user_visibility", "next_action", "utterance_visibility", "finish"],
                [row.stage for row in self.db.query(GroupDirectorStep).order_by(GroupDirectorStep.step_index)])
            self.assertFalse(is_session_locked(sid))
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_every_failed_stage_resumes_only_unfinished_steps(self):
        for stage, checkpoint in (("next_action", "next_action"), ("role_generation", "role_generation")):
            with self.subTest(stage=stage):
                sid, ids = self.group()
                async def scenario(owner):
                    receipt = await self.submit(sid, owner, Model(ids, fail=stage))
                    await self.drain(owner)
                    candidate = self.candidate(receipt)
                    self.assertEqual(("failed", checkpoint), (candidate.status, candidate.checkpoint))
                    model = Model(ids)
                    resumed = await self.submit(sid, owner, model, "resume", target_candidate_id=candidate.id,
                                                target_candidate_revision=candidate.revision)
                    await self.drain(owner)
                    self.assertEqual(candidate.id, resumed["accepted"]["candidate_id"])
                    self.assertEqual("done", self.candidate(resumed).checkpoint)
                    stages = [name for name, _ in model.calls]
                    self.assertNotIn("user_visibility", stages)
                    if checkpoint == "role_generation":
                        self.assertEqual("role_generation", stages[0])
                    self.assertEqual(1, self.db.query(GroupContentItem).filter_by(candidate_id=candidate.id, kind="utterance").count())
                with group_runtime(self.engine) as owner:
                    asyncio.run(scenario(owner))

    def test_regeneration_keeps_old_selection_until_success_and_excludes_old_content(self):
        sid, ids = self.group()
        async def scenario(owner):
            first = await self.submit(sid, owner, Model(ids, text="OLD_CANDIDATE_SECRET"))
            await self.drain(owner)
            old_id = first["accepted"]["candidate_id"]
            model = Model(ids, fail="role_generation")
            second = await self.submit(sid, owner, model, "regenerate")
            await self.drain(owner)
            round_ = self.db.get(GroupRound, first["accepted"]["round_id"])
            self.assertEqual(old_id, round_.selected_candidate_id)
            for _, parameters in model.calls:
                self.assertNotIn("OLD_CANDIDATE_SECRET", json.dumps(parameters["messages"]))
            candidate = self.candidate(second)
            resumed = await self.submit(sid, owner, Model(ids), "resume", target_candidate_id=candidate.id,
                                        target_candidate_revision=candidate.revision)
            await self.drain(owner)
            self.assertEqual(resumed["accepted"]["candidate_id"], self.db.get(GroupRound, round_.id).selected_candidate_id)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))
    def test_saved_prefix_is_not_replayed_and_finish_resume_uses_zero_calls(self):
        for maximum in (1, 3):
            sid, ids = self.group()
            async def scenario(owner):
                model = Model(ids, steps=1 if maximum == 1 else 3)
                if maximum == 1:
                    with patch.object(checkpoints, "finish", side_effect=RuntimeError("finish failed")):
                        receipt = await self.submit(sid, owner, model, max_steps=maximum)
                        await self.drain(owner)
                else:
                    async def fail_after_first(stage, parameters):
                        if stage == "next_action" and model.saved:
                            raise RuntimeError("next failed")
                        return await model(stage, parameters)
                    receipt = await self.submit(sid, owner, fail_after_first, max_steps=maximum)
                    await self.drain(owner)
                candidate = self.candidate(receipt)
                self.assertEqual("finish" if maximum == 1 else "next_action", candidate.checkpoint)
                self.assertEqual(1, self.db.query(GroupContentItem).filter_by(candidate_id=candidate.id, kind="utterance").count())
                after = Model(ids, steps=0)
                resumed = await self.submit(sid, owner, after, "resume", target_candidate_id=candidate.id,
                                           target_candidate_revision=candidate.revision)
                await self.drain(owner)
                self.assertEqual([] if maximum == 1 else ["next_action"], [stage for stage, _ in after.calls])
                self.assertEqual("done", self.candidate(resumed).checkpoint)
                self.assertEqual(2, sum(row.affection_change or 0 for row in self.db.query(GroupContentItem).filter_by(candidate_id=candidate.id)))
                self.assertEqual(0 if maximum == 1 else 1, self.db.get(GroupRoundOperation, resumed["operation_id"]).call_count)
            with group_runtime(self.engine) as owner:
                asyncio.run(scenario(owner))

    def test_corrupt_or_legacy_prefix_and_changed_provider_reject_before_acceptance(self):
        from core.config import settings
        from core.models import GroupUnitVisibility
        sid, ids = self.group()
        async def scenario(owner):
            receipt = await self.submit(sid, owner, Model(ids, fail="role_generation"))
            await self.drain(owner)
            candidate = self.candidate(receipt)
            kwargs = dict(target_candidate_id=candidate.id, target_candidate_revision=candidate.revision)
            with patch.object(settings, "CHAT_BASE_URL", "https://different.invalid/v1"):
                with self.assertRaises(ValueError):
                    await self.submit(sid, owner, Model(ids), "resume", **kwargs)
            original = candidate.call_snapshot_json
            candidate.call_snapshot_json = None
            self.db.commit()
            with self.assertRaises(ValueError):
                await self.submit(sid, owner, Model(ids), "resume", **kwargs)
            candidate.call_snapshot_json = original
            self.db.query(GroupUnitVisibility).filter_by(recipient_persona_id=ids[0]).delete()
            self.db.commit()
            with self.assertRaises(SessionKindConflict):
                await self.submit(sid, owner, Model(ids), "resume", **kwargs)
            await self.drain(owner)
            self.assertEqual(1, self.db.query(GroupRoundOperation).filter_by(session_id=sid).count())
            self.assertEqual("failed", self.candidate(receipt).status)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_disconnect_before_acceptance_does_not_cancel_background_or_borrow_request_db(self):
        import threading
        sid, ids = self.group()
        entered, release = threading.Event(), threading.Event()
        original = operations._accept
        worker_dbs = []
        def hold(*args, **kwargs):
            worker_dbs.append(args[5])
            entered.set()
            release.wait(5)
            return original(*args, **kwargs)
        async def scenario(owner):
            with patch.object(operations, "_accept", side_effect=hold):
                caller = asyncio.create_task(self.submit(sid, owner, Model(ids)))
                self.assertTrue(await asyncio.to_thread(entered.wait, 5))
                caller.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await caller
                self.assertNotEqual(id(self.db), id(worker_dbs[0]))
                self.db.close()
                release.set()
                await self.drain(owner)
                self.assertEqual("succeeded", self.db.query(GroupRoundOperation).filter_by(session_id=sid).one().status)
                self.assertFalse(is_session_locked(sid))
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_shutdown_before_execution_and_during_model_always_cleans_registration(self):
        sid, ids = self.group()
        async def scenario(owner):
            entered = asyncio.Event()
            async def wait_model(stage, parameters):
                entered.set()
                await asyncio.Event().wait()
            receipt = await self.submit(sid, owner, wait_model)
            await entered.wait()
            await stop_group_executions(owner)
            self.db.expire_all()
            self.assertEqual("failed", self.db.get(GroupRoundOperation, receipt["operation_id"]).status)
            self.assertEqual("cancelled", self.candidate(receipt).error_code)
            self.assertFalse(is_session_locked(sid))
            self.assertFalse(owner.tasks)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))
        sid2, ids2 = self.group()
        async def before_start(owner):
            request = asyncio.create_task(self.submit(sid2, owner, Model(ids2)))
            # 让 submit 登记 Worker，但在其首次运行前停止。
            await asyncio.sleep(0)
            await stop_group_executions(owner)
            with self.assertRaises(SessionKindConflict):
                await request
            self.assertFalse(owner.tasks)
        with group_runtime(self.engine) as owner:
            asyncio.run(before_start(owner))

    def test_final_commit_wins_over_cancellation(self):
        sid, ids = self.group()
        original = checkpoints.finish
        async def scenario(owner):
            loop = asyncio.get_running_loop()
            def commit_and_cancel(scope, *args):
                result = original(scope, *args)
                loop.call_soon_threadsafe(scope.execution.task.cancel)
                return result
            with patch.object(checkpoints, "finish", side_effect=commit_and_cancel):
                receipt = await self.submit(sid, owner, Model(ids))
                await self.drain(owner)
            self.assertEqual("succeeded", self.db.get(GroupRoundOperation, receipt["operation_id"]).status)
            self.assertEqual("awaiting_confirmation", self.candidate(receipt).status)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_late_candidate_revision_does_not_borrow_revision_or_leave_operation_running(self):
        sid, ids = self.group()
        async def scenario(owner):
            async def race(stage, parameters):
                if stage == "role_generation":
                    with self.sessions() as other:
                        candidate = other.query(GroupRoundCandidate).filter_by(session_id=sid).one()
                        candidate.revision += 10
                        other.commit()
                return await model(stage, parameters)
            model = Model(ids)
            receipt = await self.submit(sid, owner, race)
            await self.drain(owner)
            self.assertEqual("version_conflict", self.db.get(GroupRoundOperation, receipt["operation_id"]).error_code)
            self.assertEqual(12, self.candidate(receipt).revision)
            self.assertEqual(0, self.db.query(GroupContentItem).filter_by(candidate_id=receipt["accepted"]["candidate_id"], kind="utterance").count())
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_duplicate_active_receipt_does_not_dispatch_more_calls_or_extend_deadline(self):
        sid, ids = self.group()
        request_id = str(uuid4())
        async def scenario(owner):
            entered, release = asyncio.Event(), asyncio.Event()
            model = Model(ids)
            async def wait(stage, parameters):
                if stage == "next_action" and not model.saved:
                    entered.set()
                    await release.wait()
                if stage == 'role_generation':
                    model.calls.append((stage, parameters))
                    model.saved += 1
                    return _response('<reply>NEW_REPLY</reply><status emotion="平静" affection_change="2"/>')
                return await model(stage, parameters)
            seen, revision = self.observed(sid)
            receipt = await background.submit_group_operation(sid, request_id, "send", revision, self.db,
                runtime=owner, call_model=wait, **seen, user_content="hello", model="fixture")
            await entered.wait()
            self.db.expire_all()
            operation = self.db.get(GroupRoundOperation, receipt["operation_id"])
            deadline, count = operation.deadline_at, operation.call_count
            duplicate = await background.submit_group_operation(sid, request_id, "send", revision, self.db,
                runtime=owner, call_model=wait, **seen, user_content="hello", model="fixture")
            self.assertEqual(receipt["operation_id"], duplicate["operation_id"])
            self.assertEqual(1, len(owner.tasks))
            self.assertEqual((deadline, count), (operation.deadline_at, operation.call_count))
            release.set()
            await self.drain(owner)
            self.assertEqual(3, self.db.get(GroupRoundOperation, receipt["operation_id"]).call_count)
            self.assertEqual(0, sum(stage == 'role_experience_review' for stage, _ in model.calls))
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))
    def test_cancelled_database_commits_preserve_accepted_round_and_saved_utterance(self):
        for phase in ("accept", "save"):
            sid, ids = self.group()
            async def scenario(owner):
                loop = asyncio.get_running_loop()
                if phase == "accept":
                    original = operations._accept
                    def commit_and_cancel(*args, **kwargs):
                        result = original(*args, **kwargs)
                        worker = next(iter(owner.executions))
                        loop.call_soon_threadsafe(worker.cancel)
                        return result
                    module, name = operations, "_accept"
                else:
                    original = generation._save
                    def commit_and_cancel(*args, **kwargs):
                        result = original(*args, **kwargs)
                        loop.call_soon_threadsafe(kwargs["scope"].execution.task.cancel)
                        return result
                    module, name = generation, "_save"
                with patch.object(module, name, side_effect=commit_and_cancel):
                    receipt = await self.submit(sid, owner, Model(ids), max_steps=1)
                    await self.drain(owner)
                candidate = self.candidate(receipt)
                self.assertEqual("failed", candidate.status)
                self.assertEqual("user_visibility" if phase == "accept" else "next_action", candidate.checkpoint)
                self.assertEqual(0 if phase == "accept" else 1,
                    self.db.query(GroupContentItem).filter_by(candidate_id=candidate.id, kind="utterance").count())
                after = Model(ids, steps=0 if phase == "save" else 1)
                await self.submit(sid, owner, after, "resume", target_candidate_id=candidate.id,
                                  target_candidate_revision=candidate.revision)
                await self.drain(owner)
                self.assertEqual(["next_action"] if phase == "save" else ["next_action", "role_generation", "next_action"],
                                 [stage for stage, _ in after.calls])
            with group_runtime(self.engine) as owner:
                asyncio.run(scenario(owner))

    def test_scope_cannot_be_forged_borrowed_or_used_by_legacy_writer(self):
        from dataclasses import replace
        from services.conversation.group import history_service as history
        sid, ids = self.group()
        async def scenario(owner):
            model = Model(ids)
            captured = []
            async def inspect(stage, parameters):
                execution = owner.executions[asyncio.current_task()]
                scope = execution.target_scope
                captured.append(scope)
                with self.sessions() as db:
                    candidate = db.get(GroupRoundCandidate, scope.candidate_id)
                    revision = candidate.revision
                    self.assertFalse(db.connection().connection.driver_connection.in_transaction)
                    with self.assertRaises(SessionKindConflict):
                        history._writable(sid, candidate.id, revision, db)
                    async def borrow():
                        with self.assertRaises(RuntimeError):
                            await generation._database(checkpoints.progress, scope, revision, db)
                        with self.assertRaises(SessionKindConflict):
                            checkpoints.target(scope, sid, candidate.id, revision, db)
                    await asyncio.create_task(borrow())
                    with self.assertRaises(RuntimeError):
                        await generation._database(checkpoints.progress, replace(scope), revision, db)
                return await model(stage, parameters)
            receipt = await self.submit(sid, owner, inspect)
            await self.drain(owner)
            self.assertEqual("done", self.candidate(receipt).checkpoint)
            with self.assertRaises(RuntimeError):
                await generation._database(checkpoints.progress, captured[0], self.candidate(receipt).revision, self.db)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_connection_start_failure_has_failed_receipt_and_no_calls(self):
        from contextlib import asynccontextmanager
        sid, ids = self.group()
        @asynccontextmanager
        async def broken(*args, **kwargs):
            raise RuntimeError("client startup")
            yield
        async def scenario(owner):
            with patch.object(background, "group_model_session", broken):
                receipt = await self.submit(sid, owner, None)
                await self.drain(owner)
            operation = self.db.get(GroupRoundOperation, receipt["operation_id"])
            self.assertEqual(("failed", 0), (operation.status, operation.call_count))
            self.assertEqual("failed", self.candidate(receipt).status)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_dispatch_consumes_durable_budget_before_call_and_does_not_refund(self):
        sid, ids = self.group()
        async def scenario(owner):
            model = Model(ids)
            async def limit(stage, parameters):
                with self.sessions() as db:
                    operation = db.query(GroupRoundOperation).filter_by(session_id=sid, status="running").one()
                    self.assertEqual(len(model.calls)+1, operation.call_count)
                    operation.call_limit = 1
                    db.commit()
                return await model(stage, parameters)
            receipt = await self.submit(sid, owner, limit)
            await self.drain(owner)
            self.assertEqual(["next_action"], [stage for stage, _ in model.calls])
            candidate = self.candidate(receipt)
            self.assertEqual(("failed", "resource_paused"), (candidate.status, candidate.error_code))
            operation = self.db.get(GroupRoundOperation, receipt["operation_id"])
            self.assertEqual(1, operation.call_count)
            self.assertEqual("failed", operation.status)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_next_send_confirms_selected_success_even_with_failed_sibling(self):
        sid, ids = self.group()
        async def scenario(owner):
            first = await self.submit(sid, owner, Model(ids))
            await self.drain(owner)
            await self.submit(sid, owner, Model(ids, fail="role_generation"), "regenerate")
            await self.drain(owner)
            await self.submit(sid, owner, Model(ids, fail="next_action"))
            await self.drain(owner)
            round_ = self.db.get(GroupRound, first["accepted"]["round_id"])
            self.assertIsNotNone(round_.confirmed_at)
            self.assertEqual(first["accepted"]["candidate_id"], round_.selected_candidate_id)
            self.assertEqual("awaiting_confirmation", self.candidate(first).status)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))
    def test_resume_freezes_parameters_but_allows_same_provider_key_rotation(self):
        from core.config import settings
        from services.conversation.group.call_snapshot import restore_group_calls
        sid, ids = self.group()
        async def scenario(owner):
            receipt = await self.submit(sid, owner, Model(ids, fail="role_generation"), max_steps=3)
            await self.drain(owner)
            candidate = self.candidate(receipt)
            saved = json.loads(candidate.call_snapshot_json)
            with patch.multiple(settings, CHAT_API_KEY="rotated-test-key", LLM_MAX_TOKENS=98765,
                    LLM_MODEL_PROFILES=[{"id": "fixture", "adapter": "reasoning"}], LLM_TIMEOUT=999):
                snapshot, _ = restore_group_calls(candidate, set(ids))
                self.assertEqual("rotated-test-key", snapshot.connection.api_key)
                after = Model(ids)
                resumed = await self.submit(sid, owner, after, "resume", target_candidate_id=candidate.id,
                                            target_candidate_revision=candidate.revision)
                await self.drain(owner)
                for _, parameters in after.calls:
                    self.assertEqual(saved["director"]["max_tokens"], parameters["max_tokens"])
                    self.assertLessEqual(parameters["timeout"], saved["call_timeout"])
                self.assertEqual("done", self.candidate(resumed).checkpoint)
                self.assertNotIn("rotated-test-key", self.candidate(resumed).call_snapshot_json)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_restart_converges_unfinished_sibling_without_changing_successful_selection(self):
        from application.group_runtime import fail_interrupted_group_candidates
        from services.conversation.group.call_snapshot import capture_group_calls
        sid, ids = self.group()
        async def scenario(owner):
            first = await self.submit(sid, owner, Model(ids))
            await self.drain(owner)
            seen, revision = self.observed(sid)
            # 模拟已接受后进程退出；不创建后台任务，不自动派发模型。
            snapshot = capture_group_calls(sid, self.db, model="fixture")
            queued = await operations.accept_group_operation(sid, str(uuid4()), "regenerate", revision, self.db,
                **seen, model="fixture", call_snapshot=snapshot)
            fail_interrupted_group_candidates(owner)
            fail_interrupted_group_candidates(owner)
            self.db.expire_all()
            self.assertEqual("process_interrupted", self.db.get(GroupRoundOperation, queued["operation_id"]).error_code)
            self.assertEqual("failed", self.candidate(queued).status)
            self.assertEqual(first["accepted"]["candidate_id"], self.db.get(GroupRound, first["accepted"]["round_id"]).selected_candidate_id)
            self.assertFalse(owner.tasks)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_expired_budget_commit_prevents_model_dispatch_without_refunding_consumption(self):
        sid, ids = self.group()
        model = Model(ids)
        async def scenario(owner):
            with self.delayed_budget_clock(301):
                receipt = await self.submit(sid, owner, model)
                await self.drain(owner)
            self.assertEqual([], model.calls)
            operation = self.db.get(GroupRoundOperation, receipt["operation_id"])
            self.assertEqual(("failed", 1), (operation.status, operation.call_count))
            self.assertEqual("resource_paused", self.candidate(receipt).error_code)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_budget_commit_time_reduces_actual_provider_timeout(self):
        sid, ids = self.group()
        model = Model(ids, steps=0)
        async def scenario(owner):
            with self.delayed_budget_clock(299):
                receipt = await self.submit(sid, owner, model)
                await self.drain(owner)
            self.assertEqual("done", self.candidate(receipt).checkpoint)
            self.assertEqual(1, len(model.calls))
            for _, parameters in model.calls:
                self.assertGreater(parameters["timeout"], 0)
                self.assertLessEqual(parameters["timeout"], 1)
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_late_response_is_rejected_against_the_persistent_deadline(self):
        sid, ids = self.group()
        model = Model(ids)
        async def scenario(owner):
            with self.delayed_budget_clock(299) as clock:
                async def late(stage, parameters):
                    response = await model(stage, parameters)
                    clock.now += timedelta(seconds=2)
                    return response
                receipt = await self.submit(sid, owner, late)
                await self.drain(owner)
            candidate = self.candidate(receipt)
            self.assertEqual(("failed", "timeout", "next_action"),
                             (candidate.status, candidate.error_code, candidate.checkpoint))
            self.assertEqual(1, len(model.calls))
            self.assertEqual(1, self.db.get(GroupRoundOperation, receipt["operation_id"]).call_count)
            self.assertEqual(1, self.db.query(GroupDirectorStep).filter_by(candidate_id=candidate.id).count())
        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))

    def test_independent_director_snapshot_captures_validates_and_restores_separate_model(self):
        from core.config import settings
        from services.conversation.group.call_snapshot import (
            capture_group_calls,
            persist_group_calls,
            restore_group_calls,
            validate_group_call_selection,
        )
        sid, ids = self.group()
        profiles = [{"id": "dir-custom", "adapter": "compatible", "thinking": "toggle", "efforts": ["low", "high"]}]
        with patch.object(settings, "LLM_MODEL_PROFILES", profiles), \
             patch.object(settings, "LLM_GROUP_DIRECTOR_MODEL", "dir-custom"), \
             patch.object(settings, "LLM_GROUP_DIRECTOR_THINKING_MODE", "disabled"), \
             patch.object(settings, "LLM_GROUP_DIRECTOR_REASONING_EFFORT", None):
            snapshot = capture_group_calls(sid, self.db, model="fixture")
            self.assertTrue(snapshot.independent_director)
            self.assertEqual("dir-custom", json.loads(snapshot.director_json)["model"])
            for _, member_json in snapshot.members:
                self.assertEqual("fixture", json.loads(member_json)["model"])
            encoded, _ = persist_group_calls(snapshot, 6, set(ids))
            validate_group_call_selection(encoded, model="fixture", thinking_mode=None, reasoning_effort=None)
            with self.assertRaises(Exception):
                validate_group_call_selection(encoded, model="ordinary-model", thinking_mode=None, reasoning_effort=None)

            async def scenario(owner):
                model = Model(ids, steps=1)
                seen, revision = self.observed(sid)
                receipt = await background.submit_group_operation(
                    sid, str(uuid4()), "send", revision, self.db, runtime=owner, call_model=model,
                    **seen, user_content="hello", model="fixture",
                )
                await self.drain(owner)
                candidate = self.candidate(receipt)
                restored, max_steps = restore_group_calls(candidate, set(ids))
                self.assertTrue(restored.independent_director)
                self.assertEqual("dir-custom", json.loads(restored.director_json)["model"])
                self.assertEqual(4, max_steps)
                director_calls = [params["model"] for stage, params in model.calls if stage == "next_action"]
                role_calls = [params["model"] for stage, params in model.calls if stage == "role_generation"]
                self.assertTrue(director_calls and all(name == "dir-custom" for name in director_calls))
                self.assertTrue(role_calls and all(name == "fixture" for name in role_calls))

            with group_runtime(self.engine) as owner:
                asyncio.run(scenario(owner))

    def test_cancel_group_operation_stops_worker_releases_lock_and_preserves_prefix(self):
        sid, ids = self.group()

        async def scenario(owner):
            entered, release = asyncio.Event(), asyncio.Event()
            model = Model(ids, steps=2)

            async def interruptible(stage, parameters):
                if stage == "next_action" and model.saved >= 1:
                    entered.set()
                    await release.wait()
                return await model(stage, parameters)

            receipt = await self.submit(sid, owner, interruptible, max_steps=3)
            await entered.wait()
            cancelled = await background.cancel_group_operation(sid, receipt["operation_id"], self.db, runtime=owner)
            self.assertTrue(cancelled["cancel_requested"])
            self.assertEqual("failed", cancelled["status"])
            self.assertEqual("cancelled", cancelled["error_code"])
            await self.drain(owner)
            self.assertFalse(is_session_locked(sid))
            candidate = self.candidate(receipt)
            self.assertEqual("failed", candidate.status)
            self.assertEqual("cancelled", candidate.error_code)
            self.assertEqual(1, self.db.query(GroupContentItem).filter_by(candidate_id=candidate.id, kind="utterance").count())
            self.assertTrue(cancelled["candidate"]["can_resume"])

            again = await background.cancel_group_operation(sid, receipt["operation_id"], self.db, runtime=owner)
            self.assertFalse(again["cancel_requested"])
            self.assertEqual("cancelled", again["error_code"])

        with group_runtime(self.engine) as owner:
            asyncio.run(scenario(owner))
