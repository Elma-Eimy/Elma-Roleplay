import unittest

from services.memory.graph_extraction import refresh_corrected_entities, validate_graph_output
from services.memory.graph_vocabulary import GRAPH_PROMPT, RELATION_LABELS, relation_label


class GraphExtractionTests(unittest.TestCase):
    def test_knowledge_edges_require_same_actor_topic_and_public_sentence(self):
        def extract(kind, content, source=None, *, person="沈宁", status="current"):
            card = {"_extraction_index": 0, "content": content, "temporal_status": status,
                    "source_start_message_id": 4, "source_message_id": 4}
            edge = {"source": person, "target": "撤离计划", "relation_type": kind,
                    "description": "模型猜测所有人都知道了", "memory_indices": [0]}
            return validate_graph_output([], [edge], [card], public_messages={
                3: content, 4: source if source is not None else content})[1]

        text = "林夏告诉了沈宁撤离计划。"
        accepted, = extract("was_told", text, "【不可见内容已略】【公开】" + text)
        self.assertEqual(("沈宁", "撤离计划", text),
                         (accepted["source"], accepted["target"], accepted["description"]))
        self.assertFalse(extract("witnessed", text))
        self.assertFalse(extract("was_told", text, person="林夏"))
        self.assertFalse(extract("was_told", text, "【不可见内容已略】"))
        self.assertFalse(extract("was_told", text, "小禾告诉了沈宁撤离计划。"))
        self.assertFalse(extract("was_told", text, status="planned"))
        for prefix in ("听说", "如果", "林夏打算", "林夏没有", "林夏可能"):
            self.assertFalse(extract("was_told", prefix + "告诉了沈宁撤离计划。"))
        for kind, clause in [("witnessed", "沈宁亲眼看见了撤离计划。"),
                             ("unaware_of", "沈宁还不知道撤离计划。"),
                             ("aware_of", "沈宁已经知道了撤离计划。")]:
            self.assertEqual(kind, extract(kind, clause)[0]["relation_type"])
        self.assertFalse(extract("aware_of", "沈宁不知道撤离计划。"))
        self.assertEqual("认识", relation_label("knows"))

    def test_direction_and_distinct_evidence(self):
        cards = [{"_extraction_index": 0, "_absorbed_indices": [2]}, {"_extraction_index": 1}]
        edge = {"source": "B", "target": "A", "memory_indices": [2], "description": "  两人是朋友  ",
                "relation_type": "Friends With", "_extra_bindings": [{"memory_id": 777}]}
        _, edges, stats = validate_graph_output([], [
            edge, {**edge, "source": "A", "target": "B", "relation_type": "朋友"},
            {**edge, "memory_indices": [1]}, {**edge, "relation_type": "owned_by"},
            {**edge, "relation_type": "Soul Bound", "importance": "NaN"},
            {**edge, "relation_type": "trusts", "importance": 5},
        ], cards)
        self.assertEqual(5, len(edges))
        self.assertEqual(["friend_of", "friend_of", "owns", "soul_bound", "trusts"],
                         [row["relation_type"] for row in edges])
        self.assertEqual([[0], [1]], [row["memory_indices"] for row in edges[:2]])
        self.assertEqual(("A", "B"), (edges[2]["source"], edges[2]["target"]))
        self.assertEqual(("B", "A"), (edges[4]["source"], edges[4]["target"]))
        self.assertEqual((0.5, 1), (edges[3]["importance"], edges[4]["importance"]))
        self.assertEqual("两人是朋友", edges[0]["description"])
        self.assertNotIn("_extra_bindings", edges[0])
        self.assertEqual(1, stats["duplicate"])

    def test_cancelled_absent_and_conditional_plans(self):
        cards = [
            {"_extraction_index": 0, "temporal_status": "historical", "content": "甲的取药行程已取消，谁都没去。"},
            {"_extraction_index": 1, "temporal_status": "planned", "content": "甲计划参加取药行程，若封桥就取消。"},
            {"_extraction_index": 2, "temporal_status": "historical", "content": "甲参加了取药行程。聚餐已取消。"},
        ]
        def edge(key, description, idx):
            return {"source": "甲", "target": "取药行程", "relation_type": key,
                    "description": description, "memory_indices": [idx]}
        _, edges, stats = validate_graph_output([], [
            edge("participated_in", "甲未前往", 0), edge("attended", "甲参与了取药行程", 0),
            edge("cancelled_plan", "甲已取消行程", 0), edge("visited", "甲前往", 1),
            edge("planned_for", "如果封桥就取消", 1), edge("participated_in", "甲参加了取药行程", 2),
        ], cards)
        self.assertEqual(["cancelled_plan", "planned_for", "participated_in"],
                         [e["relation_type"] for e in edges])
        self.assertEqual({"cancelled_or_absent": 2, "planned_as_occurred": 1}, stats)

    def test_former_positions_negation_and_change_in_trust(self):
        cards = [{"_extraction_index": 0, "temporal_status": "current"},
                 {"_extraction_index": 1, "temporal_status": "historical"}]
        def edge(key, description, idx=0):
            return {"source": "甲", "target": "乙", "relation_type": key,
                    "description": description, "memory_indices": [idx]}
        _, edges, stats = validate_graph_output([], [
            edge("formerly_captain_of", "甲三年前已卸任"),
            edge("former_captain_of", "甲三年前已卸任", 1),
            edge("team_leader_of", "甲现在是队长"),
            edge("trusts", "甲此前不信任乙，现在信任乙。"),
            edge("trusts", "甲仍然不信任乙。"), edge("distrusts", "甲不信任乙"),
            edge("partner_of", "甲与乙不是恋人"),
        ], cards)
        self.assertEqual(["former_captain_of", "team_leader_of", "trusts", "distrusts"],
                         [e["relation_type"] for e in edges])
        self.assertEqual({"former_as_current": 1, "negated_relation": 2}, stats)

    def test_mixed_time_requires_explicit_evidence_of_former_office(self):
        edge = {"source": "甲", "target": "白帆号", "relation_type": "formerly_captain_of",
                "description": "甲曾任白帆号船长", "memory_indices": [0]}
        card = {"_extraction_index": 0, "temporal_status": "current",
                "content": "乙是队长；甲曾任白帆号船长，已经卸任。"}
        _, edges, stats = validate_graph_output([], [edge], [card])
        self.assertEqual("former_captain_of", edges[0]["relation_type"])
        self.assertEqual({"mixed_role_time": 1}, stats)
        card["content"] = "乙已卸任；甲是白帆号船长。"
        self.assertFalse(validate_graph_output([], [edge], [card])[1])

    def test_claims_cannot_create_ownership_or_participation(self):
        def edge(kind, description):
            return {"source": "甲", "target": "乙", "relation_type": kind,
                    "description": description, "memory_indices": [0]}
        _, rows, stats = validate_graph_output([], [
            edge("owns", "甲出示乙"), edge("participated_in", "甲被迫承认参与乙"),
            edge("holds", "甲出示乙"),
        ], [{"_extraction_index": 0}])
        self.assertEqual(["holds"], [row["relation_type"] for row in rows])
        self.assertEqual({"unconfirmed_ownership": 1, "unconfirmed_participation": 1}, stats)

    def test_rejected_accusation_cannot_leave_a_standalone_event(self):
        event = {"name": "甲盗窃事件", "entity_type": "event", "memory_indices": [0]}
        claim = {"source": "甲", "target": event["name"], "relation_type": "participated_in",
                 "description": "甲被指控盗窃", "memory_indices": [0]}
        nodes, edges, _ = validate_graph_output([event], [claim], [{"_extraction_index": 0}])
        self.assertEqual(([], []), (nodes, edges))

    def test_admission_does_not_confirm_event_or_object_description(self):
        card = {"_extraction_index": 1, "content": "用户亲眼见到林秋承认盗走银印。", "source_message_id": 7}
        nodes, edges, stats = validate_graph_output([
            {"name": "银印", "entity_type": "object", "description": "被林秋盗走的银印。", "memory_indices": [1]},
            {"name": "林秋盗走银印事件", "entity_type": "event", "description": "林秋承认盗走银印。",
             "memory_indices": [1]}], [
            {"source": "乙", "target": "林秋盗走银印事件", "relation_type": "unrelated_to",
             "description": "乙与此事无关。", "memory_indices": [1]}], [card])
        refresh_corrected_entities(nodes, edges, [card], [], {7: card["content"]}, stats)
        self.assertEqual("", nodes[0]["description"])
        self.assertEqual("盗走银印事件", nodes[1]["name"])
        self.assertEqual(nodes[1]["name"], edges[0]["target"])
        self.assertEqual(1, stats["unsupported_description"])

    def test_correction_requires_matching_public_source_and_direct_card(self):
        text = "查明盗走银印的另有其人，林秋被迫认错。"
        card = {"_extraction_index": 4, "content": text, "source_message_id": 9}
        _, edges, stats = validate_graph_output([], [
            {"source": "林秋", "target": "盗走银印事件", "relation_type": "participated_in",
             "description": "林秋参与盗走银印", "memory_indices": [4]}], [card])
        self.assertFalse(edges)
        for source in ("如果盗走银印的另有其人呢？", "查明盗走金印的另有其人。", "【不可见内容已略】",
                       "没有证据表明盗走银印的另有其人。", "不能证实盗走银印的另有其人。",
                       "盗走银印的另有其人，有待核实。", "未查明盗走银印的另有其人。"):
            nodes = []
            refresh_corrected_entities(nodes, [], [card], [], {9: source}, {})
            self.assertFalse(nodes)
        refresh_corrected_entities(nodes, [], [card], [], {9: text}, stats)
        self.assertEqual([{"name": "银印", "aliases": [], "description": "盗走银印的另有其人",
                           "entity_type": "object", "memory_indices": [4]}], nodes)

    def test_admission_does_not_presuppose_guilt_in_unrelated_statement(self):
        admission = {"_extraction_index": 0, "content": "用户亲眼看见林秋承认盗走了银印。", "source_message_id": 3}
        other = {"_extraction_index": 1, "content": "顾宁与林秋盗走银印一事无关。", "source_message_id": 4}
        edge = {"description": other["content"], "memory_indices": [1], "source": "顾宁", "target": "盗走银印"}
        refresh_corrected_entities([], [edge], [admission, other], [], {3: admission["content"], 4: "顾宁与此事无关。"}, {})
        self.assertEqual("顾宁与盗走银印一事无关。", other["content"])
        self.assertEqual(other["content"], edge["description"])
        self.assertIn("林秋承认", admission["content"])

    def test_attitude_change_cannot_overwrite_independent_correction(self):
        cards = [{"_extraction_index": 0, "content": "查明伪造文书的另有其人。", "source_message_id": 3},
                 {"_extraction_index": 1, "content": "得知伪造文书另有其人后，恢复了信任。",
                  "source_message_id": 3, "memory_type": "relationship"}]
        nodes = []
        refresh_corrected_entities(nodes, [], cards, [], {3: cards[0]["content"]}, {})
        self.assertEqual(1, len(nodes))
        self.assertEqual([0], nodes[0]["memory_indices"])

    def test_named_attribute_correction_skips_ambiguous_hints(self):
        text = "更正：白塔的高度应为十米。"
        card = {"_extraction_index": 0, "content": text, "source_message_id": 5}
        nodes = []
        for ambiguous in [True, False]:
            refresh_corrected_entities(nodes, [], [card], [{"mention": "白塔", "ambiguous": ambiguous}],
                                       {5: text}, {})
            self.assertEqual(0 if ambiguous else 1, len(nodes))
        self.assertIn("十米", nodes[0]["description"])

    def test_prompt_and_read_model_share_vocabulary(self):
        for key, label in RELATION_LABELS.items():
            self.assertIn(f"{key}({label})", GRAPH_PROMPT)
            self.assertEqual(label, relation_label(key))
        self.assertEqual("归其所有", relation_label("owned_by"))
        self.assertEqual("喜欢", relation_label("fond of"))
        self.assertEqual("Soul Bound", relation_label("Soul Bound"))
