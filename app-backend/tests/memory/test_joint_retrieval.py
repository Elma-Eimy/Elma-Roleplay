"""Joint recall must find connected facts without duplicating or leaking them."""
import unittest
import json
from unittest.mock import patch

from core.models import (ChatMessage, MemoryChunk, MessageRole, MemoryConsolidation,
                         MemoryConsolidationSource, MemoryConsolidationScope)
from services.memory import joint_retrieval as joint
from services.memory.graph_evidence import content_fingerprint, snapshot_sources
from services.memory.graph_service import upsert_graph_data
from services.memory.memory_facts import normalize_temporal
from tests.support.memory import graph_rag as fixture


class JointRetrievalTests(unittest.TestCase):
    setUp = fixture.GraphRagFixture.setUp
    tearDown = fixture.GraphRagFixture.tearDown

    def fact(self, text, source="小红", target="旧城", *, persona=None, status="unknown", note=None, relation="visited"):
        persona = persona or self.parent_persona
        message = ChatMessage(session_id=persona.session_id, role=MessageRole.user,
                              content=text, is_active=True)
        self.db.add(message)
        self.db.flush()
        if persona.id == self.parent_persona.id and self.child_session.fork_message_id is None:
            self.child_session.fork_message_id = message.id
        self.db.add(ChatMessage(session_id=persona.session_id, role=MessageRole.user,
                                content="继续", is_active=True))
        memory = MemoryChunk(persona_id=persona.id, content=text, memory_type="event", importance_score=.8,
                             source_start_message_id=message.id, source_message_id=message.id,
                             temporal_status=status, temporal_note=note)
        self.db.add(memory)
        memory.source_evidence_json = json.dumps(snapshot_sources([message]))
        self.db.flush()
        upsert_graph_data(persona.id, [], [{"source": source, "target": target,
            "relation_type": relation, "description": "独立图谱措辞不应进入聊天", "importance": .9}], self.db,
            source_messages=snapshot_sources([message]), memory_bindings={0: {
                "memory_id": memory.id, "hash": content_fingerprint(text),
                "source_start": message.id, "source_end": message.id}})
        self.db.commit()
        return memory

    def recall(self, query="小红", semantic=(), persona=None, **kwargs):
        persona = persona or self.parent_persona
        with patch.object(joint.memory_manager, "retrieve_memories", return_value=list(semantic)):
            return joint.retrieve_joint_memories(persona.id, self.character.id, query, self.db, **kwargs)

    def test_repeat_requires_one_whole_group_and_cannot_cross_fork(self):
        from services.memory.memory_facts import record_repeat_evidence, verified_fact_messages
        from services.memory.session_memory_query_service import query_memory_detail

        card = self.fact("小红曾去旧城调查。")
        original = self.db.get(ChatMessage, card.source_message_id)
        repeats = []
        for text in ["小红去过哪里？", "旧城，去调查。", "谁去过旧城？", "小红，去调查。", "继续"]:
            message = ChatMessage(session_id=self.parent_session.id, role=MessageRole.user,
                                  content=text, is_active=True)
            self.db.add(message)
            repeats.append(message)
        self.db.flush()
        for group in [repeats[:2], repeats[2:4]]:
            evidence = dict(content=card.content, temporal_status="unknown", temporal_note=None,
                            source_start_message_id=group[0].id, source_message_id=group[-1].id,
                            _source_evidence=snapshot_sources(group))
            record_repeat_evidence(card, evidence)
            record_repeat_evidence(card, evidence)
        self.assertEqual(2, len(json.loads(card.source_evidence_json)["alternatives"]))
        original.content = "原文已修改"
        repeats[0].is_active = False
        self.db.commit()
        self.assertEqual(repeats[2:4], verified_fact_messages(card, self.db))
        semantic = [{"id": card.id}]
        self.assertEqual([card.id], [r["id"] for r in self.recall(semantic=semantic)])
        self.assertFalse(self.recall(semantic=semantic, persona=self.child_persona))
        detail = query_memory_detail(session_id=self.child_session.id, memory_id=card.id, db=self.db)
        self.assertEqual(("invalid", []), (detail["source_status"], detail["messages"]))
        repeats[3].is_active = False
        self.db.commit()
        self.assertFalse(self.recall(semantic=semantic))

    def test_changed_semantic_hit_cannot_present_old_trust_as_current(self):
        old = self.fact("甲信任乙，同时保管钥匙。", "甲", "乙", status="current", relation="trusts")
        new = self.fact("甲不再信任乙。", "甲", "乙", status="current", relation="distrusts")
        result = {row["id"]: row for row in self.recall("甲", semantic=[{"id": old.id}])}
        self.assertEqual("unknown", result[old.id]["temporal_status"])
        self.assertIn("部分关系已变化", result[old.id]["temporal_note"])
        self.assertEqual("current", result[new.id]["temporal_status"])
        self.assertEqual("current", old.temporal_status)

    def test_semantic_seed_finds_neighbors_without_entity_name_in_question(self):
        one = self.fact("小红曾去旧城调查。")
        two = self.fact("旧城靠近北塔。", "旧城", "北塔")
        result = self.recall("后来那里怎么样？", [{"id": one.id}])
        self.assertEqual([one.id, two.id], [row["id"] for row in result])
        self.assertEqual(["semantic", "graph"], [row["retrieval_channel"] for row in result])

    def test_named_object_filters_unrelated_graph_expansion_without_losing_paraphrases(self):
        from core.models import GraphEntity
        ticket = self.fact("林夏亲口承认伪造了船票。", "林夏", "船票", relation="admitted")
        secret = self.fact("林夏亲口承认自己是密使。", "林夏", "密使", relation="identity_of")
        other = self.fact("那张乘船凭证有疑点。", "林夏", "凭证")
        self.db.query(GraphEntity).filter_by(name="船票").one().entity_type = "object"
        self.db.commit()
        results = self.recall("当前问题：林夏亲口承认伪造了船票？", [{"id": other.id}])
        self.assertEqual([ticket.id, other.id], [row["id"] for row in results])
        self.assertNotIn(secret.content, str(results))

    def test_state_successor_can_win_a_one_card_budget_despite_different_wording(self):
        old = self.fact("阿明信任小春，也记得她喜欢茶。", "阿明", "小春", relation="trusts", status="current")
        new = self.fact("双方闹翻后，他开始怀疑对方。", "阿明", "小春", relation="distrusts", status="current")
        with patch.object(joint, "MAX_FACTS", 1):
            result = self.recall("阿明还信任小春吗？", [{"id": old.id}])
            self.assertEqual([new.id], [row["id"] for row in result])
            self.assertNotIn("evidence_links", result[0])
            result = self.recall("阿明还信任小春吗？", [{"id": old.id}], before_message_id=new.source_message_id)
            self.assertNotIn("evidence_links", result[0])
            self.assertEqual([old.id], [row["id"] for row in result])

    def test_current_question_omits_only_exact_superseded_clause_from_prompt_copy(self):
        from core.models import GraphRelation
        original = "沈遥目前不再信任阿宁；阿宁对沈遥的信任没有改变。"
        old = self.fact(original, "沈遥", "阿宁", relation="distrusts", status="current")
        self.db.query(GraphRelation).one().description = "沈遥目前不再信任阿宁。"
        self.db.commit()
        new = self.fact("沈遥已经重新信任阿宁。", "沈遥", "阿宁", relation="trusts", status="current")

        def contents(question, **kwargs):
            return {r["id"]: r["content"] for r in self.recall(question, [{"id": old.id}], **kwargs)}

        from services.conversation.prompting.compiler import build_chat_messages
        question = "现在还信任阿宁吗？她呢？"
        hits = self.recall(question, [{"id": old.id}])
        prompt = build_chat_messages(self.character, self.parent_persona, [], question, retrieved_memories=hits)
        background = prompt[-3]["content"]
        self.assertIn("第1组·后续状态", background)
        self.assertIn("第1组·其余分句", background)
        self.assertIn("双方态度分别以各自的记录为准", background)
        self.assertNotIn("按原意直接回答", background)
        self.assertNotIn("部分关系已变化", background)
        self.assertNotIn("目前不再信任", background)
        self.assertEqual(1, background.count("阿宁对沈遥的信任没有改变。"))
        current = contents("现在还信任阿宁吗？")
        self.assertEqual("阿宁对沈遥的信任没有改变。", current[old.id])
        self.assertEqual(new.content, current[new.id])
        self.assertEqual(original, old.content)
        self.assertEqual(original, contents("以前和现在还信任阿宁吗？")[old.id])
        self.assertEqual({old.id: original}, contents("现在还信任阿宁吗？", before_message_id=new.source_message_id))

    def rename(self, old, new):
        card = self.fact(f"{old}已改名为{new}。", new, "小城")
        message = self.db.get(ChatMessage, card.source_message_id)
        upsert_graph_data(self.parent_persona.id, [
            {"name": new, "entity_type": "person", "aliases": [old], "description": card.content}
        ], [], self.db, source_messages=snapshot_sources([message]), memory_bindings={0: {
            "memory_id": card.id, "hash": content_fingerprint(card.content),
            "source_start": message.id, "source_end": message.id}})
        self.db.commit()
        return card

    def test_old_name_keeps_each_visible_rename_through_topic_filter(self):
        first = self.rename("林夏", "林遥")
        second = self.rename("林遥", "沈星")
        work = self.fact("沈星担任医生。", "沈星", "市医院", relation="works_at")

        def hits(**kwargs):
            return {row["id"] for row in self.recall("林夏是医生吗？", **kwargs)}

        self.assertEqual({first.id, second.id, work.id}, hits())
        self.assertEqual({first.id}, hits(persona=self.child_persona))
        self.assertEqual({first.id}, hits(before_message_id=second.source_message_id))
        self.db.get(ChatMessage, second.source_message_id).is_active = False
        self.db.commit()
        self.assertEqual({first.id}, hits())
        self.assertEqual([first.id], [row["id"] for row in self.recall("林夏")])

    def test_shared_old_name_does_not_supply_identity_for_semantic_seed(self):
        from services.memory.graph_service import retrieve_graph_recall
        self.rename("林夏", "林遥")
        self.rename("林夏", "沈星")
        work = self.fact("沈星担任医生。", "沈星", "市医院", relation="works_at")
        graph = retrieve_graph_recall(self.parent_persona.id, "林夏是医生吗？", self.db,
                                      seed_memory_ids=[work.id])
        self.assertIn("沈星", graph.person_names)
        self.assertNotIn("林夏", graph.person_names)
        self.assertFalse(graph.identity_ids)

    def test_alias_support_survives_later_description_and_topic_filter(self):
        card = self.rename("林夏", "林遥")
        work = self.fact("林遥担任医生。", "林遥", "医生", relation="occupation")
        self.assertEqual({card.id, work.id}, {h["id"] for h in self.recall("林夏是医生吗？")})
        self.db.get(ChatMessage, card.source_message_id).is_active = False
        self.db.commit()
        remaining = self.recall("林夏是医生吗？", [{"id": card.id}])
        self.assertEqual([work.id], [item["id"] for item in remaining])
        self.assertFalse(self.recall("林夏"))

    def test_linking_skips_hidden_pairs_and_deduplicates_summary_edges(self):
        cards = [{"id": 10}, {"id": 20}]
        joint._link_evidence(cards, [(1, 2), (3, 4), (1, 3), (1, 5)], {1: 2, 3: 4},
                             {1: [10], 2: [20], 3: [10], 4: [20]})
        self.assertEqual([(1, "correction", False)], cards[0]["evidence_links"])
        self.assertEqual([(1, "correction", True)], cards[1]["evidence_links"])

    def test_grounding_stays_in_dynamic_background_and_preserves_user_text(self):
        from services.conversation.prompting.compiler import build_chat_messages
        question = "当初是哪件事？"
        messages = build_chat_messages(self.character, self.parent_persona, [], question, retrieved_memories=[])
        self.assertEqual(question, messages[-2]["content"])
        self.assertIn("提问中的预设不算证据", messages[-3]["content"])
        self.assertNotIn("提问中的预设", messages[0]["content"])
        self.assertNotIn("提问中的预设", messages[-1]["content"])

    def test_unpaired_fact_does_not_imply_first_hand_experience(self):
        from services.conversation.prompting.compiler import build_chat_messages
        prompt = build_chat_messages(self.character, self.parent_persona, [], "谁是医生？",
                                     retrieved_memories=[{"content": "小林是医生。"}])
        self.assertIn("不等于亲眼见过", prompt[-3]["content"])
        self.assertNotIn("同组", prompt[-3]["content"])
        self.assertNotIn("不等于亲眼见过", prompt[0]["content"] + prompt[-1]["content"])

    def test_object_label_matches_only_an_attested_action(self):
        from services.memory.graph_service import build_persona_knowledge_graph
        from core.models import GraphEntity, GraphRelation
        self.fact("甲承认伪造了文书。", "甲", "文书", relation="admitted")
        self.db.query(GraphEntity).filter_by(name="文书").one().entity_type = "object"
        edge = self.db.query(GraphRelation).one()
        for description, expected in [("甲承认伪造了文书。", "自认伪造"), ("甲承认篡改了文书。", "自认")]:
            edge.description = description
            self.db.commit()
            result = build_persona_knowledge_graph(self.parent_persona.id, self.db)
            self.assertEqual(expected, result["relations"][0]["relation_label"])
            self.assertEqual("admitted", result["relations"][0]["relation_type"])

    def test_verified_correction_updates_legacy_description_and_semantic_seed_locally(self):
        from services.memory.graph_service import build_persona_knowledge_graph, retrieve_graph_recall
        from core.models import GraphEntity
        old = self.fact("目击者听见阿宁承认伪造了船票。", "阿宁", "船票", relation="admitted")
        ticket = self.db.query(GraphEntity).filter_by(name="船票").one()
        ticket.description = "被阿宁伪造的船票。"
        ticket.entity_type = "object"
        ticket.is_stub = False
        self.db.commit()
        correction = self.fact("查清了，伪造船票的另有其人，夏星是被胁迫认错的。",
                               "夏星", "伪造船票事件", relation="not_participated_in")

        def read(persona, **kwargs):
            graph = build_persona_knowledge_graph(persona.id, self.db, **kwargs)
            return next(e for e in graph["entities"] if e["name"] == "船票")

        self.assertEqual("伪造船票的另有其人", read(self.parent_persona)["description"])
        self.assertEqual([correction.id, old.id], read(self.parent_persona)["memory_ids"])
        self.assertEqual("", read(self.child_persona)["description"])
        self.assertEqual("", read(self.parent_persona, before_message_id=correction.source_message_id)["description"])
        context = retrieve_graph_recall(self.parent_persona.id, "船票", self.db).context
        self.assertNotIn("被阿宁伪造", context)
        self.assertIn("另有其人", context)
        hits = self.recall("后来如何？", [{"id": old.id}])
        self.assertEqual(correction.id, hits[0]["id"])
        self.assertIn("已澄清", next(hit for hit in hits if hit["id"] == old.id)["temporal_note"])
        unrelated = self.fact("老陈承认隐藏了身份。", "老陈", "身份", relation="admitted")
        hits = self.recall("当初是谁承认了那件事，后来为什么改口？", [{"id": old.id}, {"id": unrelated.id}])
        self.assertEqual([correction.id, old.id], [hit["id"] for hit in hits])
        from services.conversation.prompting.compiler import build_chat_messages
        question = "当初是谁承认了那件事，后来为什么改口？"
        prompt = build_chat_messages(self.character, self.parent_persona, [], question, retrieved_memories=hits)
        self.assertIn("第1组·查证结果", prompt[-3]["content"])
        self.assertIn("第1组·当时说法", prompt[-3]["content"])
        self.assertIn("本人改变说法", prompt[-3]["content"])
        self.assertNotIn("本人改变说法", prompt[0]["content"] + prompt[-1]["content"])
        self.assertEqual(question, prompt[-2]["content"])
        self.assertEqual("被阿宁伪造的船票。", ticket.description)
        self.db.get(ChatMessage, correction.source_message_id).content = "这件事还没结论。"
        self.db.commit()
        self.assertEqual("", read(self.parent_persona)["description"])
        self.assertEqual([old.id], [h["id"] for h in self.recall("船票", [{"id": old.id}])])

    def test_graph_recovers_original_card_when_vector_has_no_hits(self):
        card = self.fact("小红去了旧城。")
        result = self.recall()
        self.assertEqual([card.content], [row["content"] for row in result])
        self.assertNotIn("独立图谱措辞", str(result))

    def test_shared_fact_is_injected_only_once_and_sqlite_text_wins(self):
        card = self.fact("小红去了旧城。")
        result = self.recall(semantic=[{"id": card.id, "content": "过期索引正文"}] * 2)
        self.assertEqual(1, len(result))
        self.assertEqual(card.content, result[0]["content"])

    def test_semantic_age_survives_joint_recall_and_prompt_rendering(self):
        from services.conversation.prompting.compiler import build_chat_messages

        card = self.fact("小红去了旧城。")
        result = self.recall(semantic=[{"id": card.id, "turns_passed": 100}])
        self.assertEqual(100, result[0]["turns_passed"])
        with patch.object(fixture.settings, "APP_RP_TIME_TIERS", [{"max_turns": 100, "label": "很久以前"}]):
            messages = build_chat_messages(self.character, self.parent_persona, [], "后来呢？",
                                           retrieved_memories=result)
        self.assertIn("[很久以前] [event] " + card.content,
                      "\n".join(message["content"] for message in messages))

    def test_graph_age_counts_only_visible_branch_user_turns(self):
        card = self.fact("小红去了旧城。")
        self.db.add_all([
            ChatMessage(session_id=self.parent_session.id, role=MessageRole.user,
                        content="父线分叉后的未来", is_active=True),
            ChatMessage(session_id=self.child_session.id, role=MessageRole.user,
                        content=card.content, is_active=True),  # 分叉边界的复制消息
            ChatMessage(session_id=self.child_session.id, role=MessageRole.assistant,
                        content="助手回复", is_active=True),
            ChatMessage(session_id=self.child_session.id, role=MessageRole.user,
                        content="旧候选", is_active=False),
            ChatMessage(session_id=self.child_session.id, role=MessageRole.user,
                        content="子线继续", is_active=True),
        ])
        self.db.commit()
        result = self.recall(persona=self.child_persona)
        self.assertEqual([card.id], [row["id"] for row in result])
        self.assertEqual(1, result[0]["turns_passed"])

    def test_graph_fact_age_matches_semantic_fact_convention(self):
        card = self.fact("小红是调查员。")
        card.memory_type = "fact"
        self.db.commit()
        self.assertEqual(0, self.recall()[0]["turns_passed"])

    def test_future_parent_cannot_seed_graph_or_be_injected_in_child(self):
        old = self.fact("小红去了旧城。")
        future = self.fact("小红未来去了秘密北塔。", target="秘密北塔")
        result = self.recall(semantic=[{"id": future.id}], persona=self.child_persona)
        self.assertEqual([old.id], [row["id"] for row in result])
        self.assertNotIn("秘密", str(result))

    def test_invalidated_graph_does_not_recover_deleted_or_edited_sources(self):
        card = self.fact("小红去了旧城。")
        self.db.get(ChatMessage, card.source_message_id).content = "已纠正原文"
        self.db.commit()
        self.assertEqual([], self.recall())
        self.assertEqual([], self.recall(semantic=[{"id": card.id}]))

    def test_replaced_fact_cannot_be_reintroduced_by_vector_seed(self):
        old = self.fact("小红去了旧城。")
        new = self.fact("小红改去南城。", target="南城")
        new.supersedes_id = old.id
        self.db.commit()
        self.assertEqual([new.id], [row["id"] for row in self.recall(semantic=[{"id": old.id}])])

    def test_prompt_cutoff_resolves_replacements_as_of_that_turn(self):
        old = self.fact("小红去了旧城。")
        new = self.fact("小红改去南城。", target="南城")
        new.supersedes_id = old.id
        self.db.commit()
        result = self.recall(semantic=[{"id": old.id}, {"id": new.id}],
                             before_message_id=new.source_message_id)
        self.assertEqual([old.id], [row["id"] for row in result])

    def test_plan_and_historical_event_on_same_edge_coexist(self):
        planned = self.fact("小红计划下个月去旧城。", status="planned", note="下个月")
        historical = self.fact("小红去年去过旧城。", status="historical", note="去年")
        result = self.recall()
        self.assertEqual({planned.id, historical.id}, {row["id"] for row in result})
        self.assertEqual({"planned", "historical"}, {row["temporal_status"] for row in result})

    def test_prompt_renders_plan_once_with_its_story_time(self):
        from services.conversation.prompting.compiler import build_chat_messages
        planned = self.fact("小红计划去旧城。", status="planned", note="下个月")
        memories = self.recall(semantic=[{"id": planned.id}])
        messages = build_chat_messages(self.character, self.parent_persona, [], "她去过了吗？",
                                       retrieved_memories=memories)
        text = "\n".join(message["content"] for message in messages)
        self.assertEqual(1, text.count(planned.content))
        self.assertIn("计划，尚未确认发生；下个月", text)
        self.assertNotIn("<factual_relationships>", text)

    def test_consolidated_graph_sources_map_to_active_summary(self):
        one = self.fact("小红去了旧城。")
        two = self.fact("旧城靠近北塔。", "旧城", "北塔")
        batch = MemoryConsolidation(persona_id=self.parent_persona.id, status="applied", preview_json="{}")
        self.db.add(batch)
        self.db.flush()
        summary = MemoryChunk(persona_id=self.parent_persona.id, content="小红去过靠近北塔的旧城。",
                              memory_type="event", importance_score=.8, consolidation_id=batch.id,
                              source_message_id=two.source_message_id)
        self.db.add(summary)
        self.db.flush()
        self.db.add_all([MemoryConsolidationSource(summary_id=summary.id, source_id=one.id),
                         MemoryConsolidationSource(summary_id=summary.id, source_id=two.id),
                         MemoryConsolidationScope(persona_id=self.parent_persona.id, consolidation_id=batch.id)])
        self.db.commit()
        self.assertEqual([summary.id], [row["id"] for row in self.recall()])
        three = self.fact("北塔附近有一座港口。", "北塔", "港口")
        result = self.recall("后来那里怎么样？", [{"id": summary.id}])
        self.assertEqual([summary.id, three.id], [row["id"] for row in result])

    def test_budget_skips_oversize_cards_without_truncating_other_facts(self):
        one = self.fact("小红去了旧城。")
        two = self.fact("小红又去了南城。", target="南城")
        one.content = "很长的人工记忆。" * 200
        self.db.commit()
        with patch.object(joint, "MAX_FACT_CHARS", len(two.content) + 80):
            result = self.recall(semantic=[{"id": one.id}, {"id": two.id}])
        self.assertEqual([two.id], [row["id"] for row in result])
        with patch.object(joint, "MAX_FACTS", 1):
            self.assertEqual(1, len(self.recall(semantic=[{"id": one.id}])) )

    def test_temporal_normalization_keeps_uncertainty_and_bounds_notes(self):
        self.assertEqual(("unknown", None), normalize_temporal("invented", []))
        self.assertEqual(("unknown", None), normalize_temporal([], None))
        status, note = normalize_temporal("planned", "下个月 " * 100)
        self.assertEqual("planned", status)
        self.assertLessEqual(len(note), 120)

    def test_entity_only_graph_can_return_backing_fact(self):
        card = self.fact("小红是调查员。")
        from core.models import GraphRelation
        self.db.query(GraphRelation).delete()
        message = self.db.get(ChatMessage, card.source_message_id)
        upsert_graph_data(self.parent_persona.id,
            [{"name": "小红", "description": "调查员"}], [], self.db,
            source_messages=snapshot_sources([message]), memory_bindings={0: {
                "memory_id": card.id, "hash": content_fingerprint(card.content),
                "source_start": message.id, "source_end": message.id}})
        self.db.commit()
        self.assertEqual([card.id], [row["id"] for row in self.recall()])
