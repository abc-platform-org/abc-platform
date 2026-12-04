from collections import Counter
import unittest

from experiments.phase05_profiles.build_pilot_preview import DEFAULT_OUTPUT, build_graph, render


class Phase05PilotPreviewTests(unittest.TestCase):
    def test_artifact_rebuild_uses_same_policy_and_cannot_use_remote_services(self):
        page=render()
        self.assertEqual(DEFAULT_OUTPUT.read_bytes(),page.encode("utf-8"))
        self.assertIn("default-src 'none';",page)
        self.assertNotIn("fetch(",page)
        self.assertNotIn("localStorage",page)
        self.assertNotIn("<form",page)

    def test_all_clickable_paths_are_resolved_and_conflict_paths_stop(self):
        graph=build_graph()
        nodes=graph["nodes"]
        self.assertEqual(graph["type"],"SYNTHETIC_REVIEW_ONLY")
        self.assertEqual(graph["pilot"],"barber-cut")
        self.assertEqual(nodes[graph["entry"]]["next"],"scalp_concern")
        reachable=set()
        stack=[graph["entry"]]
        while stack:
            key=stack.pop()
            if key in reachable:
                continue
            reachable.add(key)
            node=nodes[key]
            if node["stage"]!="NEEDS_QUESTION":
                self.assertEqual(node["answers"],{})
            for nxt in node["conflicts"].values():
                self.assertIn(nodes[nxt]["stage"],
                              {"SPECIALIST_REVIEW_REQUIRED","CONTRADICTION_REVIEW_REQUIRED"})
                self.assertEqual(len(nodes[nxt]["history"]),len(node["history"])+1)
                self.assertEqual(nodes[nxt]["history"][:-1],node["history"])
            stack.extend(node["answers"].values())
            stack.extend(node["conflicts"].values())
        self.assertEqual(set(nodes),reachable)
        self.assertEqual(len(nodes),85)
        counts=Counter(n["stage"] for n in nodes.values())
        self.assertEqual(set(counts),{"NEEDS_QUESTION","SPECIALIST_REVIEW_REQUIRED",
                                       "CONTRADICTION_REVIEW_REQUIRED","REVIEW_INPUTS_COMPLETE"})

    def test_reason_and_provenance_are_explicit_in_every_stop(self):
        graph=build_graph()
        self.assertEqual(graph["field_sources"]["observation_review_state"],"SPECIALIST_RECORDED")
        self.assertEqual(graph["field_sources"]["scalp_concern"],"SELF_REPORTED")
        for node in graph["nodes"].values():
            if node["stage"].endswith("_REVIEW_REQUIRED"):
                self.assertTrue(node["reason_fields"])
                self.assertTrue(set(node["reason_fields"]) <= set(graph["field_sources"]))
                self.assertFalse(node["answers"])
            elif node["stage"]=="REVIEW_INPUTS_COMPLETE":
                self.assertFalse(node["reason_fields"])
                self.assertFalse(node["answers"])
