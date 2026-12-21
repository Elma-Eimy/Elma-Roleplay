"""Graph evidence must agree with branch-local memory and message versions."""
import json
import unittest
from unittest.mock import patch
from core.models import ChatMessage, GraphEntity, GraphRelation, MemoryChunk, MessageRole, Session, SessionPersona
from services.memory.graph_evidence import content_fingerprint, snapshot_sources
from services.memory.graph_service import retrieve_graph_context, upsert_graph_data
from services.memory.memory_visibility import memory_view
from services.memory.memory_manager import delete_memory_chunk, update_memory_chunk
from tests.support.memory import graph_rag as fixture
from tests.support.memory import card_extraction as extraction_fixture
from services.memory import memory_extraction_service as extraction


class GraphMemoryConsistencyTests(unittest.TestCase):
    setUp = fixture.GraphRagFixture.setUp
    tearDown = fixture.GraphRagFixture.tearDown
    _upsert = fixture.GraphRagFixture._upsert

    def fact(self, persona=None, description="小红喜欢蛋糕。", relation="likes", entities=None):
        return self._upsert(persona or self.parent_persona,
            entities if entities is not None else [{"name":"小红", "entity_type":"person", "description":"旧身份"}, {"name":"蛋糕", "entity_type":"object"}],
            [{"source":"小红", "target":"蛋糕", "relation_type":relation, "description":description, "importance":.8}])

    def context(self, persona=None):
        return retrieve_graph_context((persona or self.parent_persona).id, "小红", self.db)

    def test_parent_future_is_excluded_from_both_memory_and_graph(self):
        old = self.fact()
        future = self.fact(description="小红后来把蛋糕藏在北塔。", relation="hid")
        visible, hidden = memory_view(self.child_persona.id, self.db)
        ids = {row.id for row in self.db.query(MemoryChunk).filter(visible, MemoryChunk.id.not_in(hidden)).all()}
        self.assertIn(old.id, ids)
        self.assertNotIn(future.id, ids)
        context = self.context(self.child_persona)
        self.assertIn("喜欢蛋糕", context)
        self.assertNotIn("北塔", context)

    def test_parent_update_retains_old_child_description_and_edge(self):
        self.fact()
        before = self.context(self.child_persona)
        self.fact(description="小红现在只偶尔吃蛋糕。", entities=[{"name":"小红", "entity_type":"person", "description":"新身份"}])
        self.assertEqual(before, self.context(self.child_persona))
        self.assertIn("只偶尔", self.context())
        self.assertNotIn("喜欢蛋糕", self.context())
        self.assertNotIn("旧身份", self.context())
        self.assertEqual(2, self.db.query(GraphRelation).count())

    def test_replacement_masks_opposite_edge_only_on_its_branch(self):
        old = self.fact()
        new = self.fact(self.child_persona, "小红已经讨厌蛋糕。", "dislikes")
        new.supersedes_id = old.id
        self.db.commit()
        context = self.context(self.child_persona)
        self.assertIn("讨厌蛋糕", context)
        self.assertNotIn("喜欢蛋糕", context)
        self.assertIn("喜欢蛋糕", self.context())

    def test_manual_edit_and_delete_invalidate_supported_graph(self):
        memory = self.fact()
        update_memory_chunk(memory.id, "这条记忆已人工纠正。", .8, self.db)
        self.assertEqual("", self.context())
        delete_memory_chunk(memory.id, self.db)
        self.assertEqual("", self.context())

    def test_source_message_edit_delete_or_inactive_invalidates_graph(self):
        memory = self.fact()
        message = self.db.get(ChatMessage, memory.source_message_id)
        original = message.content
        message.content = "修改过的对话"
        self.db.commit()
        self.assertEqual("", self.context())
        message.content = original
        message.is_active = False
        self.db.commit()
        self.assertEqual("", self.context())
        self.db.delete(message)
        self.db.commit()
        self.assertEqual("", self.context())

    def test_deleting_confirmation_does_not_recall_unconfirmed_last_turn(self):
        self.fact()
        confirmation = self.db.query(ChatMessage).filter(
            ChatMessage.session_id == self.parent_session.id,
            ChatMessage.role == MessageRole.user).order_by(ChatMessage.id.desc()).first()
        self.db.delete(confirmation)
        self.db.commit()
        self.assertEqual("", self.context())

    def test_unknown_legacy_rows_are_preserved_but_not_recalled(self):
        entity = GraphEntity(persona_id=self.parent_persona.id, name="小红", entity_type="person", description="没有来源的旧事实")
        self.db.add(entity)
        self.db.flush()
        self.db.add(GraphRelation(persona_id=self.parent_persona.id, source_id=entity.id, target_id=entity.id, relation_type="legacy", description="旧关系", importance=.9))
        self.db.commit()
        self.assertEqual("", self.context())
        self.assertEqual("", self.context(self.child_persona))
        self.assertEqual(1, self.db.query(GraphRelation).count())

    def test_missing_fork_boundary_does_not_inherit_graph(self):
        self.fact()
        self.child_session.fork_message_id = None
        self.db.commit()
        self.assertEqual("", self.context(self.child_persona))

    def test_aliases_do_not_become_detached_from_original_evidence(self):
        old = self.fact(entities=[{"name":"小红", "entity_type":"person", "aliases":["红红"]}])
        self.fact(description="新近的独立事件", relation="visited", entities=[{"name":"小红", "description":"新描述"}])
        self.assertIn("新近", retrieve_graph_context(self.parent_persona.id, "红红", self.db))
        update_memory_chunk(old.id, "旧别名已纠正", .8, self.db)
        self.assertEqual("", retrieve_graph_context(self.parent_persona.id, "红红", self.db))
        self.assertIn("新近", self.context())

    def test_cross_batch_rename_is_reversible_and_branch_local(self):
        from services.memory.graph_service import build_persona_knowledge_graph
        self._upsert(self.parent_persona, [{"name": "夏宁", "aliases": ["小宁"], "entity_type": "person"}],
                     [{"source": "夏宁", "target": "旧港", "relation_type": "visited", "description": "夏宁到过旧港"}])
        rename = self._upsert(self.parent_persona,
                              [{"name": "夏星", "aliases": ["夏宁"], "entity_type": "person"}], [])
        self._upsert(self.parent_persona, [], [{"source": "小宁", "target": "新港", "relation_type": "visited"}])
        graph = build_persona_knowledge_graph(self.parent_persona.id, self.db)
        self.assertEqual({"夏星"}, {r["source_name"] for r in graph["relations"]})
        self.assertIn("旧港", retrieve_graph_context(self.parent_persona.id, "夏星", self.db))
        child = build_persona_knowledge_graph(self.child_persona.id, self.db)
        self.assertEqual(["夏宁"], [r["source_name"] for r in child["relations"]])
        update_memory_chunk(rename.id, "旧名归属有误", .8, self.db)
        self.assertEqual("", retrieve_graph_context(self.parent_persona.id, "夏星", self.db))
        self.assertIn("旧港", retrieve_graph_context(self.parent_persona.id, "小宁", self.db))

    def test_entity_anchor_survives_rename_refresh_and_replacement_in_its_branch(self):
        from services.memory.graph_service import build_persona_knowledge_graph

        def nodes(persona, **kwargs):
            graph = build_persona_knowledge_graph(persona.id, self.db, **kwargs)
            return {node["name"]: node for node in graph["entities"]}

        parent, child = self.parent_persona, self.child_persona
        first = self._upsert(parent, [{"name": "夏宁", "entity_type": "person"}], [])
        original = nodes(parent)["夏宁"]
        self._upsert(parent, [{"name": "夏星", "aliases": ["夏宁"], "entity_type": "person"}], [])
        rename = self._upsert(parent, [{"name": "沈星", "aliases": ["夏星"], "entity_type": "person"}], [])
        self._upsert(parent, [{"name": "沈星", "description": "医生"}], [])
        current = nodes(parent)["沈星"]
        self.assertEqual(original["entity_id"], current["entity_id"])
        self.assertNotEqual(original["id"], current["id"])
        self.assertEqual(2, len(current["merged_entity_ids"]))
        self.assertEqual({**original, "is_local": False}, nodes(child)["夏宁"])
        prior = nodes(parent, before_message_id=rename.source_message_id)["夏星"]
        self.assertEqual(current["merged_entity_ids"][:1], prior["merged_entity_ids"])
        self._upsert(child, [{"name": "夏南", "aliases": ["夏宁"], "entity_type": "person"}], [])
        fork = nodes(child)["夏南"]
        self.assertEqual(original["entity_id"], fork["entity_id"])
        self.assertTrue(set(fork["merged_entity_ids"]).isdisjoint(current["merged_entity_ids"]))
        update_memory_chunk(first.id, "首次记录错误", .8, self.db)
        refreshed = nodes(parent)["沈星"]
        self.assertEqual(original["entity_id"], refreshed["entity_id"])
        self.assertNotIn(first.id, refreshed["memory_ids"])
        update_memory_chunk(rename.id, "不是同一个人", .8, self.db)
        split = nodes(parent)
        self.assertEqual(original["entity_id"], split["夏星"]["entity_id"])
        self.assertEqual(current["merged_entity_ids"][-1], split["沈星"]["entity_id"])
        self.assertEqual([], split["沈星"]["merged_entity_ids"])

    def test_inactive_name_source_cannot_supply_the_current_entity_id(self):
        from services.memory.graph_service import build_persona_knowledge_graph
        first = self._upsert(self.parent_persona, [{"name": "夏宁", "entity_type": "person"}], [])
        self._upsert(self.parent_persona, [{"name": "夏宁", "entity_type": "person"}], [])
        self.db.get(ChatMessage, first.source_message_id).is_active = False
        self.db.commit()
        node, = build_persona_knowledge_graph(self.parent_persona.id, self.db)["entities"]
        self.assertEqual(node["id"], node["entity_id"])

    def test_same_name_requires_explicit_separation_and_each_edges_own_evidence(self):
        from services.memory.graph_service import build_persona_knowledge_graph, extraction_name_hints
        from services.memory import joint_retrieval as joint

        def record(text, place=None):
            edge = [{"source": "林夏", "target": place, "relation_type": "visited",
                     "description": text, "importance": .9}] if place else []
            return self._upsert(self.parent_persona, [
                {"name": "林夏", "entity_type": "person", "description": text}
            ], edge, message_text=text)

        def graph(persona=None, **kwargs):
            return build_persona_knowledge_graph((persona or self.parent_persona).id, self.db, **kwargs)

        doctor = record("医生林夏去过旧城。", "旧城")
        reporter = record("记者林夏去过新港。", "新港")
        unresolved = record("林夏去过北塔。", "北塔")
        self.assertEqual({"林夏"}, {edge["source_name"] for edge in graph()["relations"]})
        record("听说医生林夏和记者林夏不是同一个人。")
        self.assertEqual({"林夏"}, {edge["source_name"] for edge in graph()["relations"]})
        proof = record("医生林夏和记者林夏不是同一个人。")
        result = graph()
        self.assertEqual({("医生林夏", "旧城"), ("记者林夏", "新港")},
                         {(edge["source_name"], edge["target_name"]) for edge in result["relations"]})
        people = [node for node in result["entities"] if node["entity_type"] == "person"]
        self.assertEqual(2, len({node["entity_id"] for node in people}))
        self.assertTrue(all(proof.id in node["memory_ids"] for node in people))
        self.assertTrue(all(unresolved.id not in node["memory_ids"] for node in people))
        self.assertEqual([{"mention": "林夏", "ambiguous": True}],
                         extraction_name_hints(self.parent_persona.id, self.db, "林夏", 999))
        for before in (graph(self.child_persona), graph(before_message_id=proof.source_message_id)):
            self.assertEqual({"林夏"}, {edge["source_name"] for edge in before["relations"]})

        def recall(question):
            with patch.object(joint.memory_manager, "retrieve_memories",
                              return_value=[{"id": reporter.id}, {"id": unresolved.id}]):
                return {row["id"] for row in joint.retrieve_joint_memories(
                    self.parent_persona.id, self.character.id, question, self.db)}

        self.assertEqual({doctor.id, proof.id}, recall("医生林夏去过哪里？"))
        self.assertEqual({doctor.id, proof.id}, recall("林夏（医生）去过哪里？"))
        self.assertEqual({doctor.id, proof.id}, recall("当前问题：她去过哪里？\n近期对话：\n用户：我说的是医生林夏。"))
        self.assertEqual({proof.id}, recall("她去过哪里？\n近期对话：\n用户：医生林夏和记者林夏。"))
        self.assertEqual({doctor.id, reporter.id, proof.id}, recall("两位林夏分别去过哪里？"))
        self.assertEqual({reporter.id, proof.id}, recall("记者林夏去过哪里？\n近期对话：\n用户：医生林夏。"))
        self.assertEqual({proof.id}, recall("林夏去过哪里？"))
        from services.conversation.prompting.compiler import build_chat_messages
        with patch.object(joint.memory_manager, "retrieve_memories", return_value=[]):
            hits = joint.retrieve_joint_memories(self.parent_persona.id, self.character.id, "林夏去过哪里？", self.db)
        messages = build_chat_messages(self.character, self.parent_persona, [], "林夏去过哪里？",
                                       retrieved_memories=hits)
        self.assertIn("同名人物的经历和关系分开核对", messages[-3]["content"])
        self.assertNotIn("新港", retrieve_graph_context(self.parent_persona.id, "医生林夏", self.db))
        self.db.get(ChatMessage, proof.source_message_id).is_active = False
        self.db.commit()
        self.assertEqual({"林夏"}, {edge["source_name"] for edge in graph()["relations"]})

    def test_namesake_proof_projects_two_profiles_and_only_the_verified_sentence(self):
        from services.memory.graph_service import build_persona_knowledge_graph
        from services.memory import joint_retrieval as joint
        pid = self.parent_persona.id
        statement = "医生林夏和记者林夏不是同一个人。"
        text = statement + "记者林夏偷偷搬到了北塔。"
        def record(content):
            return self._upsert(self.parent_persona, [
                {"name": "林夏", "entity_type": "person", "description": content}
            ], [], message_text=content)

        def profiles():
            return {row["name"]: row["entity_id"] for row in build_persona_knowledge_graph(pid, self.db)["entities"]}

        proof = record(text)
        initial = profiles()
        self.assertEqual({"医生林夏", "记者林夏"}, set(initial))
        self.assertEqual(2, len(set(initial.values())))
        first = record("医生林夏在旧城工作。")
        record("医生林夏现住旧城。")
        self.assertEqual(initial, profiles())
        update_memory_chunk(first.id, "旧记录有误", .8, self.db)
        self.assertEqual(initial, profiles())
        with patch.object(joint.memory_manager, "retrieve_memories", return_value=[{"id": proof.id}]):
            hits = joint.retrieve_joint_memories(pid, self.character.id, "医生林夏住哪里？", self.db)
        self.assertEqual(statement, next(item["content"] for item in hits if item["id"] == proof.id))
        self.assertNotIn("北塔", str(hits))
        self.assertEqual(text, proof.content)
        correction = record("经核实，医生林夏和记者林夏其实是同一个人。")
        self.assertEqual({"林夏"}, set(profiles()))
        with patch.object(joint.memory_manager, "retrieve_memories", return_value=[{"id": proof.id}]):
            hits = joint.retrieve_joint_memories(pid, self.character.id, "林夏是谁？", self.db)
        self.assertNotIn(statement, str(hits))
        self.assertIn(correction.content, str(hits))
        self.db.get(ChatMessage, correction.source_message_id).is_active = False
        self.db.commit()
        self.assertEqual(initial, profiles())

    def test_shared_nickname_is_not_an_identity_or_recall_seed(self):
        from services.memory.graph_service import extraction_name_hints, retrieve_graph_recall
        for name in ["夏川", "夏禾"]:
            self._upsert(self.parent_persona, [{"name": name, "aliases": ["小夏"], "description": name}], [])
        self.assertEqual("", retrieve_graph_recall(self.parent_persona.id, "小夏", self.db).context)
        self.assertEqual([{"mention": "小夏", "ambiguous": True}],
                         extraction_name_hints(self.parent_persona.id, self.db, "小夏", 999))
        self.assertIn("夏禾", retrieve_graph_recall(self.parent_persona.id, "夏禾", self.db).context)

    def test_disclosure_only_changes_the_named_recipient_in_the_visible_branch(self):
        from services.memory.graph_service import build_persona_knowledge_graph
        from services.memory import joint_retrieval as joint
        from services.conversation.prompting.compiler import build_chat_messages

        def record(person, kind, text):
            card = self._upsert(self.parent_persona, [], [
                {"source": person, "target": "撤离计划", "relation_type": kind,
                 "description": text, "importance": .9}], message_text=text)
            card.temporal_status = "current"
            self.db.commit()
            return card

        def states(persona):
            graph = build_persona_knowledge_graph(persona.id, self.db)
            return {(r["source_name"], r["relation_label"], r["temporal_status"]) for r in graph["relations"]}

        old = record("沈宁", "unaware_of", "沈宁还不知道撤离计划。")
        other = record("小禾", "unaware_of", "小禾还不知道撤离计划。")
        news = record("沈宁", "was_told", "林夏告诉了沈宁撤离计划。")
        self.assertEqual({("沈宁", "尚不知情", "historical"), ("沈宁", "被告知", "current"),
                          ("小禾", "尚不知情", "current")}, states(self.parent_persona))
        self.assertEqual({("沈宁", "尚不知情", "current")}, states(self.child_persona))
        question = "沈宁现在知道撤离计划吗？"
        with patch.object(joint.memory_manager, "retrieve_memories", return_value=[{"id": other.id}, {"id": old.id}]):
            hits = joint.retrieve_joint_memories(self.parent_persona.id, self.character.id, question, self.db)
            history = joint.retrieve_joint_memories(self.parent_persona.id, self.character.id,
                                                     "沈宁以前和现在都知道撤离计划吗？", self.db)
            self.assertEqual({old.id, news.id}, {row["id"] for row in history})
        self.assertEqual(["被告知"], next(row["knowledge_labels"] for row in hits if row["id"] == news.id))
        prompt = build_chat_messages(self.character, self.parent_persona, [], question, retrieved_memories=hits)
        self.assertIn("被告知不代表亲眼目睹", prompt[-3]["content"])
        self.assertIn("林夏告诉了沈宁撤离计划", prompt[-3]["content"])
        self.assertNotIn("沈宁还不知道撤离计划", prompt[-3]["content"])
        self.assertNotIn("小禾", prompt[-3]["content"])
        with patch.object(joint.memory_manager, "retrieve_memories", return_value=[]):
            history = joint.retrieve_joint_memories(self.parent_persona.id, self.character.id,
                                                     "沈宁以前和现在都知道撤离计划吗？", self.db)
            self.assertEqual({old.id, news.id}, {row["id"] for row in history})
        self.db.get(ChatMessage, news.source_message_id).is_active = False
        self.db.commit()
        self.assertIn(("沈宁", "尚不知情", "current"), states(self.parent_persona))

    def test_trust_direction_history_and_reversal(self):
        from services.memory.graph_service import build_persona_knowledge_graph
        def state(a, b, key):
            card = self._upsert(self.parent_persona, [], [{"source": a, "target": b,
                "relation_type": key, "description": f"{a}-{key}-{b}", "importance": .9}])
            card.temporal_status = "current"
            self.db.commit()
            return card

        state("甲", "乙", "trusts")
        state("乙", "甲", "trusts")
        change = state("甲", "乙", "distrusts")
        graph = build_persona_knowledge_graph(self.parent_persona.id, self.db)
        self.assertEqual({("甲", "trusts", "historical"), ("乙", "trusts", "current"),
                          ("甲", "distrusts", "current")},
                         {(r["source_name"], r["relation_type"], r["temporal_status"]) for r in graph["relations"]})
        text = retrieve_graph_context(self.parent_persona.id, "甲", self.db)
        self.assertNotIn("甲-trusts-乙", text)
        self.assertIn("乙-trusts-甲", text)
        self.assertIn("甲-trusts-乙", retrieve_graph_context(self.parent_persona.id, "甲", self.db,
                                                          before_message_id=change.source_message_id))
        state("甲", "乙", "trusts")
        self.assertNotIn("甲-distrusts-乙", retrieve_graph_context(self.parent_persona.id, "甲", self.db))

    def test_typed_identity_stub_survives_newer_untyped_relation_endpoint(self):
        from services.memory.graph_service import build_persona_knowledge_graph
        self._upsert(self.parent_persona, [{"name": "夏宁", "entity_type": "person",
                     "_identity_only": True, "aliases": ["阿宁"]}], [])
        self._upsert(self.parent_persona, [], [
            {"source": "夏宁", "target": "钥匙", "relation_type": "holds", "importance": .8}])
        graph = build_persona_knowledge_graph(self.parent_persona.id, self.db)
        node = next(item for item in graph["entities"] if item["name"] == "夏宁")
        self.assertEqual("person", node["entity_type"])
        self.assertEqual(["阿宁"], node["aliases"])

    def test_past_event_with_verified_present_trust_result(self):
        from services.memory.graph_service import build_persona_knowledge_graph
        edge = {"source": "林墨", "target": "夏星", "importance": .9}
        old = self._upsert(self.parent_persona, [], [
            dict(edge, relation_type="distrusts", description="林墨不信任夏星")])
        old.temporal_status = "current"
        self.db.commit()

        def append_event(text):
            card = self._upsert(self.parent_persona, [], [
                dict(edge, relation_type="trusts", description="查明真相后林墨重新信任夏星")],
                message_text=text)
            card.temporal_status = "historical"
            self.db.commit()
            graph = build_persona_knowledge_graph(self.parent_persona.id, self.db)
            return {row["relation_type"]: row["temporal_status"] for row in graph["relations"]
                    if row["memory_ids"] in ([old.id], [card.id])}

        for text in ("那时我重新信任夏星了。", "现在我重新信任夏星了？", "现在我重新信任夏川了。",
                     "现在夏川重新信任夏星了。", "【角色不知情】现在我重新信任夏星了。"):
            with self.subTest(text=text):
                self.assertEqual({"trusts": "historical", "distrusts": "current"}, append_event(text))
        self.assertEqual({"trusts": "current", "distrusts": "historical"},
                         append_event("我查明了真相。现在我重新信任夏星了。"))
        self.assertNotIn("林墨不信任夏星", retrieve_graph_context(self.parent_persona.id, "夏星", self.db))

    def test_handover_ends_old_custody_without_changing_ownership(self):
        from services.memory.graph_service import build_persona_knowledge_graph
        for source, kind, desc in [
            ("甲", "owns", "钥匙属于甲"), ("乙", "safekeeps", "乙保管钥匙"),
            ("丙", "holds", "乙把钥匙交给丙，现在由丙持有"),
        ]:
            card = self._upsert(self.parent_persona, [], [{"source": source, "target": "钥匙",
                "relation_type": kind, "description": desc, "importance": .9}])
            card.temporal_status = "current"
            self.db.commit()
        graph = build_persona_knowledge_graph(self.parent_persona.id, self.db)
        self.assertEqual({"甲": "current", "乙": "historical", "丙": "current"},
                         {r["source_name"]: r["temporal_status"] for r in graph["relations"]})
        self.assertNotIn("乙保管钥匙", retrieve_graph_context(self.parent_persona.id, "钥匙", self.db))

    def test_historical_handover_with_explicit_current_holder(self):
        from services.memory.session_memory_query_service import query_session_knowledge_graph
        self._upsert(self.parent_persona, [], [
            {"source": "甲", "target": "钥匙", "relation_type": "safekeeps",
             "description": "钥匙当时交给了甲，由甲代管。"},
            {"source": "乙", "target": "钥匙", "relation_type": "safekeeps",
             "description": "钥匙已交给乙，目前由乙保管。"},
        ]).temporal_status = "historical"
        self.db.commit()
        graph = query_session_knowledge_graph(session_id=self.parent_session.id, db=self.db)
        self.assertEqual({"甲": "historical", "乙": "current"},
                         {r["source_name"]: r["temporal_status"] for r in graph["relations"]})

    def test_paired_handover_updates_both_parties_on_one_event_card(self):
        from services.memory.session_memory_query_service import query_session_knowledge_graph
        self._upsert(self.parent_persona, [], [
            {"source": "甲", "target": "锁", "relation_type": "safekeeps", "description": "甲保管锁"},
        ]).temporal_status = "current"
        self.db.commit()
        self._upsert(self.parent_persona, [], [
            {"source": "甲", "target": "锁", "relation_type": "no_longer_safekeeps", "description": "甲不再保管锁"},
            {"source": "乙", "target": "锁", "relation_type": "safekeeps", "description": "甲把锁交给乙保管"},
        ]).temporal_status = "historical"
        self.db.commit()
        graph = query_session_knowledge_graph(session_id=self.parent_session.id, db=self.db)
        self.assertEqual({("甲", "safekeeps"): "historical", ("甲", "no_longer_safekeeps"): "current",
                          ("乙", "safekeeps"): "current"},
                         {(r["source_name"], r["relation_type"]): r["temporal_status"] for r in graph["relations"]})

    def test_prompt_time_boundary_excludes_later_current_facts(self):
        memory = self.fact()
        self.assertEqual("", retrieve_graph_context(self.parent_persona.id, "小红", self.db,
                                                   before_message_id=memory.source_message_id))

    def test_alias_resolution_does_not_rewrite_new_fact_identity_without_evidence(self):
        old = self.fact(entities=[{"name":"小红", "aliases":["红红"]}])
        self._upsert(self.parent_persona, [{"name":"红红", "description":"另一次对话中的名字"}],
                     [{"source":"红红", "target":"茶", "relation_type":"likes", "description":"红红喜欢茶。", "importance":.8}])
        update_memory_chunk(old.id, "先前的别名对应有误", .8, self.db)
        self.assertNotIn("喜欢茶", self.context())
        self.assertIn("喜欢茶", retrieve_graph_context(self.parent_persona.id, "红红", self.db))

    def test_lower_importance_latest_version_does_not_resurrect_old_edge(self):
        self.fact()
        self.fact(description="新关系低于阈值")
        latest = self.db.query(GraphRelation).order_by(GraphRelation.id.desc()).first()
        latest.importance = 0
        self.db.commit()
        with patch.object(fixture.settings, "APP_GRAPH_MIN_IMPORTANCE", .5):
            self.assertEqual("", self.context())

    def test_invalid_evidence_and_unbacked_writes_are_ignored(self):
        upsert_graph_data(self.parent_persona.id, [{"name":"小红"}], [], self.db)
        self.assertEqual(0, self.db.query(GraphEntity).count())
        self.fact()
        for row in self.db.query(GraphEntity).all() + self.db.query(GraphRelation).all():
            row.evidence_json = '{"version":1,"memories":null}'
        self.db.commit()
        self.assertEqual("", self.context())

    def test_consolidation_does_not_destroy_valid_original_evidence(self):
        from core.models import MemoryConsolidation, MemoryConsolidationSource, MemoryConsolidationScope
        one = self.fact()
        two = self.fact(description="小红送出了蛋糕。", relation="gave")
        batch = MemoryConsolidation(persona_id=self.parent_persona.id, status="applied", preview_json="{}")
        self.db.add(batch)
        self.db.flush()
        summary = MemoryChunk(persona_id=self.parent_persona.id, content="整理后的完整记忆", memory_type="fact", importance_score=.8,
                              consolidation_id=batch.id, source_message_id=two.source_message_id)
        self.db.add(summary)
        self.db.flush()
        self.db.add_all([MemoryConsolidationSource(summary_id=summary.id, source_id=one.id),
                         MemoryConsolidationSource(summary_id=summary.id, source_id=two.id),
                         MemoryConsolidationScope(persona_id=self.parent_persona.id, consolidation_id=batch.id)])
        self.db.commit()
        self.assertIn("喜欢蛋糕", self.context())
        self.assertIn("送出了", self.context())

    def test_sibling_and_multi_generation_boundaries_remain_independent(self):
        self.fact()
        child_memory = self.fact(self.child_persona, "小红在子故事送出蛋糕。", "gave")
        grand_session = Session(title="grandchild", parent_session_id=self.child_session.id,
                                fork_message_id=child_memory.source_message_id)
        self.db.add(grand_session)
        self.db.flush()
        grand = SessionPersona(session_id=grand_session.id, character_id=self.character.id,
                               parent_persona_id=self.child_persona.id)
        self.db.add(grand)
        self.db.commit()
        self.fact(self.child_persona, "小红在子故事未来去了北塔。", "visited")
        self.fact(description="小红在父故事未来去了南塔。", relation="visited")
        context = self.context(grand)
        self.assertIn("喜欢蛋糕", context)
        self.assertIn("送出蛋糕", context)
        self.assertNotIn("北塔", context)
        self.assertNotIn("南塔", context)

    def test_knowledge_graph_read_model_merges_aliases_and_respects_branch_boundaries(self):
        from services.memory import session_memory_query_service as query_service
        from routers.session_memories import get_session_knowledge_graph
        from fastapi import HTTPException

        first = self.fact(
            entities=[
                {"name": "小红", "entity_type": "person", "aliases": ["红红"], "description": "主角"},
                {"name": "蛋糕", "entity_type": "object", "description": "草莓蛋糕"},
            ]
        )
        # 父故事在子故事分叉之后的未来关系不应泄露到子故事图谱
        self.fact(
            description="小红后来把蛋糕藏在北塔。",
            relation="hid",
            entities=[{"name": "北塔", "entity_type": "location", "description": "禁地"}],
        )
        parent_graph = query_service.query_session_knowledge_graph(
            session_id=self.parent_session.id, db=self.db
        )
        self.assertEqual(self.parent_session.id, parent_graph["session_id"])
        self.assertEqual(3, parent_graph["stats"]["entity_count"])
        self.assertEqual(2, parent_graph["stats"]["relation_count"])
        labels = {r["relation_type"]: r["relation_label"] for r in parent_graph["relations"]}
        self.assertEqual({"likes": "喜欢", "hid": "hid"}, labels)
        hong = next(item for item in parent_graph["entities"] if item["name"] == "小红")
        self.assertEqual(["红红"], hong["aliases"])
        self.assertIn(first.id, hong["memory_ids"])
        self.assertTrue(any(mem["id"] == first.id for mem in parent_graph["evidence_memories"]))

        child_graph = get_session_knowledge_graph(self.child_session.id, self.db)
        child_names = {item["name"] for item in child_graph["entities"]}
        self.assertIn("小红", child_names)
        self.assertIn("蛋糕", child_names)
        self.assertNotIn("北塔", child_names)
        self.assertEqual(0, child_graph["stats"]["local_entity_count"])
        self.assertEqual(2, child_graph["stats"]["inherited_entity_count"])

        # 删除支撑记忆后，关联实体与关系应立即失效
        delete_memory_chunk(first.id, self.db)
        after_delete = query_service.query_session_knowledge_graph(
            session_id=self.child_session.id, db=self.db
        )
        self.assertEqual(0, after_delete["stats"]["entity_count"])
        self.assertEqual(0, after_delete["stats"]["relation_count"])
        self.assertEqual([], after_delete["evidence_memories"])

        # 删除末轮确认消息后，未确认轮次不得出现在父图谱
        confirmation = self.db.query(ChatMessage).filter(
            ChatMessage.session_id == self.parent_session.id,
            ChatMessage.role == MessageRole.user,
        ).order_by(ChatMessage.id.desc()).first()
        self.db.delete(confirmation)
        self.db.commit()
        unconfirmed = query_service.query_session_knowledge_graph(
            session_id=self.parent_session.id, db=self.db
        )
        self.assertEqual(0, unconfirmed["stats"]["relation_count"])

        with self.assertRaises(HTTPException) as ctx:
            get_session_knowledge_graph(999999, self.db)
        self.assertEqual(404, ctx.exception.status_code)

    def test_missing_endpoints_are_typed_from_identity_and_same_edge_only(self):
        from services.memory.session_memory_query_service import query_session_knowledge_graph

        character = self.parent_persona.character.name
        self._upsert(self.parent_persona, [], [
            {"source": "用户", "target": "展览", "relation_type": "planned_for"},
            {"source": character, "target": "展览", "relation_type": "planned_for"},
            {"source": "展览", "target": "北馆", "relation_type": "venue"},
        ])
        graph = query_session_knowledge_graph(session_id=self.parent_session.id, db=self.db)
        kinds = {e["name"]: e["entity_type"] for e in graph["entities"]}
        self.assertEqual({"用户": "person", character: "person", "展览": "event", "北馆": "concept"}, kinds)
        self.assertTrue(all(e["memory_ids"] for e in graph["entities"]))

    def test_former_office_does_not_inherit_current_time_from_shared_card(self):
        from services.memory.session_memory_query_service import query_session_knowledge_graph

        memory = self._upsert(self.parent_persona, [], [
            {"source": "甲", "target": "白帆号", "relation_type": "formerly_captain_of"},
            {"source": "乙", "target": "蓝队", "relation_type": "leader_of"},
        ])
        memory.temporal_status, memory.temporal_note = "current", "本周"
        self.db.commit()
        graph = query_session_knowledge_graph(session_id=self.parent_session.id, db=self.db)
        times = {r["source_name"]: (r["temporal_status"], r["temporal_note"]) for r in graph["relations"]}
        self.assertEqual({"甲": ("historical", None), "乙": ("current", "本周")}, times)
        self.assertEqual("current", memory.temporal_status)

    def test_knowledge_graph_self_loop_counts_degree_once(self):
        from services.memory import session_memory_query_service as query_service

        self._upsert(
            self.parent_persona,
            [{"name": "小红", "entity_type": "person", "description": "自省中"}],
            [{"source": "小红", "target": "小红", "relation_type": "reflects", "description": "小红在反思。", "importance": 0.7}],
        )
        graph = query_service.query_session_knowledge_graph(
            session_id=self.parent_session.id, db=self.db
        )
        hong = next(item for item in graph["entities"] if item["name"] == "小红")
        self.assertEqual(1, hong["degree"])


class GraphExtractionIntegrationTests(unittest.TestCase):
    setUp = extraction_fixture.MemoryCardExtractionFixture.setUp
    tearDown = extraction_fixture.MemoryCardExtractionFixture.tearDown
    _provider_with_payload = staticmethod(extraction_fixture.MemoryCardExtractionFixture._provider_with_payload)

    def payload(self):
        return {"memories": [
            {"content":"hello"},
            {"content":"User plans to move to Hangzhou Binjiang for work.", "memory_type":"event", "importance_score":.4,
             "source_start_message_id":self.messages[0].id, "source_end_message_id":self.messages[2].id},
            {"content":"User's cat is named Doubao.", "memory_type":"fact", "importance_score":.4,
             "source_start_message_id":self.messages[3].id, "source_end_message_id":self.messages[3].id}],
            "entities":[{"name":"Doubao", "entity_type":"person", "description":"用户的猫", "memory_indices":[2]}],
            "relations":[{"source":"用户", "target":"Doubao", "relation_type":"owns", "description":"用户的猫叫 Doubao。", "importance":.8, "memory_indices":[2]}]}

    def run_extraction(self, payload, side_effect=None, candidates=None):
        provider = self._provider_with_payload(payload)
        if side_effect:
            response = provider.generate.return_value
            def respond(**_):
                side_effect()
                return response
            provider.generate.side_effect = respond
        with patch.object(extraction, "get_llm_provider", return_value=provider), \
             patch.object(extraction, "retrieve_write_candidates", return_value=candidates or []), \
             patch.object(extraction.cognition_service, "update_cognition_state"):
            return extraction.summarize_and_store_memory(self.session_id, self.db)

    def test_disclosure_has_its_own_card_and_cannot_claim_a_hidden_witness(self):
        from services.memory.graph_service import build_persona_knowledge_graph

        def payload(message, kind):
            return {"memories": [{"content": message.content, "memory_type": "fact", "importance_score": .8,
                                   "temporal_status": "current", "source_start_message_id": message.id,
                                   "source_end_message_id": message.id}],
                    "entities": [], "relations": [{"source": "沈宁", "target": "撤离计划",
                    "relation_type": kind, "memory_indices": [0], "importance": .8}]}

        self.messages[0].content = "沈宁还不知道撤离计划。"
        self.db.commit()
        self.assertEqual(1, self.run_extraction(payload(self.messages[0], "unaware_of")))
        old = self.db.query(MemoryChunk).one()
        self.confirming_message.content = "林夏告诉了沈宁撤离计划。"
        new = payload(self.confirming_message, "was_told")
        new["relations"].append({**new["relations"][0], "relation_type": "witnessed"})
        self.confirming_message.content += "【仅作者可见】沈宁亲眼看见了撤离计划。"
        self.db.add(ChatMessage(session_id=self.session_id, role=MessageRole.user, content="继续", is_active=True))
        self.db.commit()
        with patch.object(extraction, "resolve_memory_relationship_via_llm") as decide:
            self.assertEqual(1, self.run_extraction(new, candidates=[{"id": old.id, "content": old.content}]))
            decide.assert_not_called()
        graph = build_persona_knowledge_graph(self.persona.id, self.db)
        self.assertEqual({("unaware_of", "historical"), ("was_told", "current")},
                         {(r["relation_type"], r["temporal_status"]) for r in graph["relations"]})
        self.assertNotIn("亲眼看见", str(graph))

    def test_indices_refer_to_original_array_after_normalization_and_are_precise(self):
        self.assertEqual(2, self.run_extraction(self.payload()))
        relation = self.db.query(GraphRelation).one()
        evidence = json.loads(relation.evidence_json)
        cat = self.db.query(MemoryChunk).filter(MemoryChunk.content.contains("Doubao")).one()
        self.assertEqual([cat.id], [item["id"] for item in evidence["memories"]])
        other = self.db.query(MemoryChunk).filter(MemoryChunk.id != cat.id).one()
        delete_memory_chunk(other.id, self.db)
        self.assertIn("Doubao", retrieve_graph_context(self.persona.id, "用户", self.db))
        delete_memory_chunk(cat.id, self.db)
        self.assertEqual("", retrieve_graph_context(self.persona.id, "用户", self.db))

    def test_graph_validation_before_jobs_preserves_exact_support_and_skips_bad_rows(self):
        payload = self.payload()
        edge = payload["relations"][0]
        payload["relations"] += [
            {**edge, "source": "Doubao", "target": "用户", "relation_type": "Owned By"},
            {**edge, "memory_indices": [0, 2]},
            {**edge, "memory_indices": [True]},
            {**edge, "source": "她"}, {**edge, "relation_type": {}},
        ]
        payload["entities"][0].update(aliases=["豆包", "她", "豆包", None], entity_type="character")
        with self.assertLogs(extraction.logger, level="INFO") as logs:
            self.assertEqual(2, self.run_extraction(payload))
        summary = next(msg for msg in logs.output if "[GRAPH EXTRACTION]" in msg)
        self.assertIn("'invalid_evidence': 2", summary)
        self.assertIn("'duplicate': 1", summary)
        self.assertNotIn("Doubao", summary)
        relation = self.db.query(GraphRelation).one()
        self.assertEqual("owns", relation.relation_type)
        self.assertEqual(1, len(json.loads(relation.evidence_json)["memories"]))
        entity = self.db.query(GraphEntity).filter_by(is_stub=False).one()
        self.assertEqual(("person", ["豆包"]), (entity.entity_type, json.loads(entity.aliases)))

    def test_mixed_office_split_preserves_source_and_separate_support(self):
        payload = self.payload()
        payload["memories"] = [dict(payload["memories"][2], temporal_status="current",
            content="蓝队队长是何岚；夏川不是队长，夏川曾任青帆号船长，三年前已卸任。")]
        payload["entities"] = [{"name": "夏川", "entity_type": "person",
                                "description": "曾任船长", "memory_indices": [0]}]
        payload["relations"] = [
            {"source": "何岚", "target": "蓝队", "relation_type": "leader_of",
             "description": "何岚是蓝队队长", "memory_indices": [0]},
            {"source": "夏川", "target": "青帆号", "relation_type": "former_captain_of",
             "description": "夏川已卸任船长", "memory_indices": [0]},
            {"source": "无效", "target": "蓝队", "relation_type": "member_of", "memory_indices": [1]},
        ]
        self.assertEqual(2, self.run_extraction(payload))
        rows = {m.temporal_status: m for m in self.db.query(MemoryChunk)}
        self.assertEqual("蓝队队长是何岚；夏川不是队长。", rows["current"].content)
        self.assertEqual("夏川曾任青帆号船长，三年前已卸任。", rows["historical"].content)
        self.assertEqual({self.messages[3].id}, {m.source_message_id for m in rows.values()})
        def support(row):
            return {m["id"] for m in json.loads(row.evidence_json)["memories"]}
        self.assertEqual({"leader_of": {rows["current"].id}, "former_captain_of": {rows["historical"].id}},
                         {r.relation_type: support(r) for r in self.db.query(GraphRelation)})
        self.assertEqual({m.id for m in rows.values()}, support(self.db.query(GraphEntity).filter_by(is_stub=False).one()))

    def test_alias_survives_unrelated_card_edit_but_not_its_own_evidence(self):
        from services.memory.session_memory_query_service import query_session_knowledge_graph
        payload = self.payload()
        payload["memories"][1].update(content="夏宁的昵称是阿宁。", memory_type="fact")
        payload["memories"][2].update(content="夏宁目前在医院工作。")
        payload["entities"] = [{"name": "夏宁", "entity_type": "person", "aliases": ["阿宁"],
                                "description": "在医院工作", "memory_indices": [1, 2]}]
        payload["relations"] = []
        with patch.object(extraction, "resolve_memory_relationship_via_llm", return_value={"relation": "coexist"}):
            self.assertEqual(2, self.run_extraction(payload))
        identity, job = self.db.query(MemoryChunk).order_by(MemoryChunk.id).all()
        update_memory_chunk(job.id, "已更换工作", .8, self.db)
        node, = query_session_knowledge_graph(session_id=self.session_id, db=self.db)["entities"]
        self.assertEqual(["阿宁"], node["aliases"])
        self.assertEqual([identity.id], node["memory_ids"])
        self.assertFalse(node["description"])
        update_memory_chunk(identity.id, "称呼记录有误", .8, self.db)
        self.assertEqual([], query_session_knowledge_graph(session_id=self.session_id, db=self.db)["entities"])

    def test_reported_claim_cannot_create_identity_or_edges(self):
        from services.memory.memory_facts import perceived_text
        self.assertEqual("前文【不可见内容已略】【公开】后文", perceived_text("前文【角色不知情】秘密\n隐情【公开】后文"))
        payload = self.payload()
        payload["memories"][2]["knowledge_status"] = "reported"
        self.assertEqual(2, self.run_extraction(payload))
        self.assertTrue(any(m.content.startswith("【转述】") for m in self.db.query(MemoryChunk)))
        self.assertEqual(0, self.db.query(GraphRelation).count())
        self.assertEqual(0, self.db.query(GraphEntity).count())

    def test_invalid_containers_leave_memory_intact(self):
        payload = self.payload()
        payload.update(entities={}, relations="invalid")
        self.assertEqual(2, self.run_extraction(payload))
        self.assertEqual(0, self.db.query(GraphEntity).count())
        self.assertEqual(0, self.db.query(GraphRelation).count())

    def test_old_model_output_without_indices_uses_conservative_batch_dependencies(self):
        payload = self.payload()
        for row in payload["entities"] + payload["relations"]:
            row.pop("memory_indices")
        self.assertEqual(2, self.run_extraction(payload))
        self.assertEqual(2, len(json.loads(self.db.query(GraphRelation).one().evidence_json)["memories"]))

    def test_invalid_indices_cannot_attach_to_a_different_retained_memory(self):
        payload = self.payload()
        for row in payload["entities"] + payload["relations"]:
            row["memory_indices"] = [0]  # 寒暄已被丢弃，不能映射到后面的有效卡。
        self.assertEqual(2, self.run_extraction(payload))
        self.assertEqual(0, self.db.query(GraphRelation).count())

    def test_message_change_during_model_call_stores_neither_memory_nor_graph(self):
        def change_source():
            self.messages[0].content = "已经修改的历史"
            self.db.commit()
        self.assertEqual(0, self.run_extraction(self.payload(), change_source))
        self.assertEqual(0, self.db.query(MemoryChunk).count())
        self.assertEqual(0, self.db.query(GraphRelation).count())
        self.db.refresh(self.persona)
        self.assertIsNone(self.persona.last_summarized_msg_id)

    def test_graph_failure_rolls_back_only_dependent_component(self):
        from core.models import OutboxJob
        with patch.object(extraction, "upsert_graph_data", side_effect=RuntimeError("fixture graph write failed")):
            self.assertEqual(1, self.run_extraction(self.payload()))
        self.assertEqual(1, self.db.query(MemoryChunk).count())
        self.assertEqual(1, self.db.query(OutboxJob).count())
        self.db.refresh(self.persona)
        self.assertEqual(self.messages[-1].id, self.persona.last_summarized_msg_id)
        from core.models import MemoryExtractionJob
        self.assertEqual(1, self.db.query(MemoryExtractionJob).filter_by(status="retrying").count())

    def next_payload(self, name="Doubao"):
        message = ChatMessage(session_id=self.session_id, role=MessageRole.assistant,
                              content="用户的猫现在叫 " + name, is_active=True)
        self.db.add(message)
        self.db.flush()
        self.db.add(ChatMessage(session_id=self.session_id, role=MessageRole.user, content="继续", is_active=True))
        self.db.commit()
        return {"memories":[{"content":"User's cat is named " + name + ".", "memory_type":"fact", "importance_score":.4,
                              "source_start_message_id":message.id, "source_end_message_id":message.id}],
                "entities":[{"name":name, "description":"用户的猫", "memory_indices":[0]}],
                "relations":[{"source":"用户", "target":name, "relation_type":"owns", "description":"用户的猫叫 " + name,
                               "importance":.8, "memory_indices":[0]}]}

    def test_different_namesakes_never_reach_same_or_replace_decision(self):
        from services.memory.graph_service import build_persona_knowledge_graph

        def payload(messages):
            cards = [{"content": msg.content, "memory_type": "fact", "importance_score": .8,
                      "source_start_message_id": msg.id, "source_end_message_id": msg.id}
                     for msg in messages]
            nodes = [{"name": "林夏", "entity_type": "person", "description": msg.content,
                      "memory_indices": [idx]} for idx, msg in enumerate(messages)]
            return {"memories": cards, "entities": nodes, "relations": []}

        self.messages[0].content = "西院的林夏和东院的林夏是同名的两个人。"
        self.messages[1].content = "西院的林夏负责看管旧仓库。"
        self.db.commit()
        self.assertEqual(2, self.run_extraction(payload(self.messages[:2])))
        west = self.db.query(MemoryChunk).filter_by(content=self.messages[1].content).one()
        self.confirming_message.content = "东院的林夏负责看管新仓库。"
        self.db.add(ChatMessage(session_id=self.session_id, role=MessageRole.user, content="继续", is_active=True))
        self.db.commit()
        with patch.object(extraction, "resolve_memory_relationship_via_llm") as decide:
            self.assertEqual(1, self.run_extraction(payload([self.confirming_message]),
                             candidates=[{"id": west.id, "content": west.content, "distance": 0.0}]))
            decide.assert_not_called()
        graph = build_persona_knowledge_graph(self.persona.id, self.db)
        self.assertEqual({"西院的林夏", "东院的林夏"}, {row["name"] for row in graph["entities"]})
        self.assertEqual({"林夏"}, {row.name for row in self.db.query(GraphEntity).all()})
        old = self.db.query(MemoryChunk).filter_by(content=self.messages[0].content).one()
        correction = ChatMessage(session_id=self.session_id, role=MessageRole.user, is_active=True,
                                 content="经核实，东院的林夏和西院的林夏其实是同一个人。")
        self.db.add(correction)
        self.db.add(ChatMessage(session_id=self.session_id, role=MessageRole.user, content="继续", is_active=True))
        self.db.commit()
        candidates = [{"id": row.id, "content": row.content, "distance": 0.0} for row in (west, old)]
        with patch.object(extraction, "resolve_memory_relationship_via_llm", return_value={
                "relation": "replace", "change_kind": "correction", "resolved_content": correction.content
        }) as decide:
            self.run_extraction(payload([correction]), candidates=candidates)
            self.assertEqual([old.id], [item["id"] for item in decide.call_args.args[0]])
        graph = build_persona_knowledge_graph(self.persona.id, self.db)
        self.assertEqual(["林夏"], [row["name"] for row in graph["entities"]])

    def test_identity_correction_does_not_replace_other_pairs_or_mixed_cards(self):
        from services.memory.graph_homonyms import compatible_person, guard_namesake_writes
        text = "经核实，医生林夏和记者林夏其实是同一个人。"
        card = {"content": text, "source_message_id": 10}
        guard_namesake_writes([card], [{"name": "林夏", "entity_type": "person"}], {10: text}, {})
        previous = "医生林夏和记者林夏不是同一个人。"
        self.assertTrue(compatible_person(card, {"content": previous}))
        self.assertFalse(compatible_person(card, {"content": "医生林夏和画家林夏不是同一个人。"}))
        self.assertFalse(compatible_person(card, {"content": previous + "医生林夏去过旧城。"}))

    def test_verified_rephrasing_can_supply_independent_evidence(self):
        from services.memory.memory_facts import verified_fact_messages
        self.run_extraction(self.payload())
        old = self.db.query(MemoryChunk).filter(MemoryChunk.content.contains("Doubao")).one()
        candidates = [{"id": old.id, "content": old.content, "distance": 0.0}]
        for accepted in (False, True):
            payload = self.next_payload()
            payload["memories"][0]["content"] = "Doubao is the name of the user's cat."
            decision = {"relation": "same", "independent_evidence": accepted}
            with patch.object(extraction, "resolve_memory_relationship_via_llm", return_value=decision):
                self.assertEqual(0, self.run_extraction(payload, candidates=candidates))
        self.db.get(ChatMessage, old.source_message_id).is_active = False
        self.db.commit()
        self.assertEqual([payload["memories"][0]["source_end_message_id"]],
                         [msg.id for msg in verified_fact_messages(old, self.db)])

    def test_same_reuses_retained_memory_as_evidence(self):
        self.run_extraction(self.payload())
        old = self.db.query(MemoryChunk).filter(MemoryChunk.content.contains("Doubao")).one()
        payload = self.next_payload()
        with patch.object(extraction, "resolve_memory_relationship_via_llm", return_value={"relation":"same", "resolved_content":old.content}):
            self.assertEqual(0, self.run_extraction(payload, candidates=[{"id":old.id,"content":old.content,"distance":0.0}]))
        self.assertEqual(2, self.db.query(MemoryChunk).count())
        evidence = json.loads(self.db.query(GraphRelation).order_by(GraphRelation.id.desc()).first().evidence_json)
        self.assertEqual([old.id], [item["id"] for item in evidence["memories"]])

    def test_repeated_fact_survives_original_deletion_until_last_source_fails(self):
        from services.memory import joint_retrieval as joint
        from services.memory.session_memory_query_service import query_memory_detail

        self.run_extraction(self.payload())
        old = self.db.query(MemoryChunk).filter(MemoryChunk.content.contains("Doubao")).one()
        payload = self.next_payload()
        repeat = payload["memories"][0]["source_end_message_id"]
        with patch.object(extraction, "resolve_memory_relationship_via_llm", return_value={"relation": "same"}):
            self.assertEqual(0, self.run_extraction(payload, candidates=[
                {"id": old.id, "content": old.content, "distance": 0.0}]))

        def detail():
            return query_memory_detail(session_id=self.session_id, memory_id=old.id, db=self.db)

        def recall(before=None):
            with patch.object(joint.memory_manager, "retrieve_memories", return_value=[{"id": old.id}]):
                return [row["id"] for row in joint.retrieve_joint_memories(
                    self.persona.id, self.persona.character_id, "Doubao", self.db, before_message_id=before)]

        self.assertEqual([old.source_message_id], [m["id"] for m in detail()["messages"]])
        self.db.delete(self.db.get(ChatMessage, old.source_message_id))
        self.db.commit()
        self.assertEqual([repeat], [m["id"] for m in detail()["messages"]])
        self.assertEqual([], recall(repeat))
        self.assertEqual([old.id], recall())
        self.assertIn("Doubao", retrieve_graph_context(self.persona.id, "用户", self.db))
        self.db.get(ChatMessage, repeat).content = "猫的名字记错了"
        self.db.commit()
        self.assertEqual("invalid", detail()["source_status"])
        self.assertEqual([], recall())
        self.assertEqual("", retrieve_graph_context(self.persona.id, "用户", self.db))

    def test_invalid_old_source_cannot_discard_fresh_same_evidence(self):
        from services.memory.memory_facts import fact_sources_current

        self.run_extraction(self.payload())
        old = self.db.query(MemoryChunk).filter(MemoryChunk.content.contains("Doubao")).one()
        self.db.get(ChatMessage, old.source_message_id).content = "先前的猫名记错了。"
        self.db.commit()
        self.assertFalse(fact_sources_current(old, self.db))
        payload = self.next_payload()
        with patch.object(extraction, "resolve_memory_relationship_via_llm",
                          return_value={"relation": "same"}) as resolver:
            self.assertEqual(1, self.run_extraction(payload, candidates=[{
                "id": old.id, "content": old.content, "distance": 0.0}]))
            resolver.assert_not_called()
        fresh = self.db.query(MemoryChunk).filter(
            MemoryChunk.content == old.content, MemoryChunk.id != old.id).one()
        self.assertTrue(fact_sources_current(fresh, self.db))
        self.assertIsNone(fresh.supersedes_id)
        self.assertEqual(payload["memories"][0]["source_end_message_id"], self.persona.last_summarized_msg_id)
        evidence = json.loads(self.db.query(GraphRelation).order_by(GraphRelation.id.desc()).first().evidence_json)
        self.assertEqual([fresh.id], [item["id"] for item in evidence["memories"]])

    def test_old_source_change_during_same_decision_rolls_back(self):
        self.run_extraction(self.payload())
        old = self.db.query(MemoryChunk).filter(MemoryChunk.content.contains("Doubao")).one()
        payload = self.next_payload()
        old_pointer = self.persona.last_summarized_msg_id

        def decision(*_):
            self.db.get(ChatMessage, old.source_message_id).content = "旧来源已被纠正。"
            self.db.commit()
            return {"relation": "same"}

        with patch.object(extraction, "resolve_memory_relationship_via_llm", side_effect=decision):
            self.assertEqual(0, self.run_extraction(payload, candidates=[{
                "id": old.id, "content": old.content, "distance": 0.0}]))
        self.assertEqual(2, self.db.query(MemoryChunk).count())
        self.assertEqual(1, self.db.query(GraphRelation).count())
        self.db.refresh(self.persona)
        self.assertEqual(payload["memories"][0]["source_end_message_id"], self.persona.last_summarized_msg_id)

    def test_replace_creates_new_graph_support_and_hides_old_target(self):
        self.run_extraction(self.payload())
        old = self.db.query(MemoryChunk).filter(MemoryChunk.content.contains("Doubao")).one()
        payload = self.next_payload("Mochi")
        with patch.object(extraction, "resolve_memory_relationship_via_llm", return_value={"relation":"replace", "resolved_content":payload["memories"][0]["content"]}):
            self.assertEqual(1, self.run_extraction(payload, candidates=[{"id":old.id,"content":old.content,"distance":0.0}]))
        context = retrieve_graph_context(self.persona.id, "用户", self.db)
        self.assertIn("Mochi", context)
        self.assertNotIn("Doubao", context)

    def test_source_change_during_relationship_decision_rolls_back_new_data(self):
        self.run_extraction(self.payload())
        old = self.db.query(MemoryChunk).filter(MemoryChunk.content.contains("Doubao")).one()
        payload = self.next_payload("Mochi")
        old_pointer = self.persona.last_summarized_msg_id
        def decision(*_):
            source = self.db.get(ChatMessage, payload["memories"][0]["source_end_message_id"])
            source.content = "已修改来源"
            self.db.commit()
            return {"relation":"replace", "resolved_content":payload["memories"][0]["content"]}
        with patch.object(extraction, "resolve_memory_relationship_via_llm", side_effect=decision):
            self.assertEqual(0, self.run_extraction(payload, candidates=[{"id":old.id,"content":old.content,"distance":0.0}]))
        self.assertEqual(2, self.db.query(MemoryChunk).count())
        self.assertEqual(1, self.db.query(GraphRelation).count())
        self.db.refresh(self.persona)
        self.assertEqual(payload["memories"][0]["source_end_message_id"], self.persona.last_summarized_msg_id)

    def test_memory_change_during_relationship_decision_cannot_advance_same(self):
        self.run_extraction(self.payload())
        old = self.db.query(MemoryChunk).filter(MemoryChunk.content.contains("Doubao")).one()
        old_content = old.content
        payload = self.next_payload()
        old_pointer = self.persona.last_summarized_msg_id
        def decision(*_):
            old.content = "用户已人工纠正猫的名字。"
            self.db.commit()
            return {"relation":"same", "resolved_content":old_content}
        with patch.object(extraction, "resolve_memory_relationship_via_llm", side_effect=decision):
            self.assertEqual(0, self.run_extraction(payload, candidates=[{"id":old.id,"content":old_content,"distance":0.0}]))
        self.assertEqual(1, self.db.query(GraphRelation).count())
        self.db.refresh(self.persona)
        self.assertEqual(payload["memories"][0]["source_end_message_id"], self.persona.last_summarized_msg_id)
