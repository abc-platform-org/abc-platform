from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.phase05_profiles.build_pilot_preview import build_graph
from experiments.phase05_profiles.review_packet import (
    MAX_PACKET, _hash, build_packet, read_packet, verify_packet,
)


COMPLETE = [["scalp_concern","NOT_REPORTED"],["observation_review_state","RECORDED"],
            ["style_budget","QUICK"],["transition","VISIBLE"]]


class Phase05ReviewPacketTests(unittest.TestCase):
    def test_only_complete_graph_states_offer_a_separately_verifiable_receipt(self):
        count=0
        for node in build_graph()["nodes"].values():
            if node["stage"]=="REVIEW_INPUTS_COMPLETE":
                count+=1
                proof=verify_packet(node["review_receipt"])
                self.assertEqual(proof["verified"],"SYNTHETIC_RECEIPT_CONSISTENCY_ONLY")
                self.assertFalse(proof["human_review_attested"])
            else:
                self.assertNotIn("review_receipt",node)
        self.assertEqual(count,6)

    def test_receipt_preserves_observed_and_reported_fixture_provenance(self):
        packet=build_packet(COMPLETE)
        self.assertEqual([row["source"] for row in packet["answer_trace"]],
                         ["SELF_REPORTED","SPECIALIST_RECORDED","SELF_REPORTED","SELF_REPORTED"])
        self.assertEqual(packet["skipped_not_relevant"],["edge_preference"])
        self.assertFalse(packet["production_release_allowed"])
        self.assertIsNone(packet["recommended_action"])

    def test_rejects_incomplete_contradictory_out_of_order_or_after_stop(self):
        for history in (
            COMPLETE[:-1], [COMPLETE[1],COMPLETE[0],*COMPLETE[2:]],
            [["scalp_concern","UNKNOWN"],*COMPLETE[1:]],
            [*COMPLETE,["scalp_concern","REPORTED"]],
            [*COMPLETE,["edge_preference","DEFINED"]],
        ):
            with self.subTest(history=history),self.assertRaises(ValueError):
                build_packet(history)

    def test_recomputing_digest_cannot_make_forged_clearance_or_provenance_match(self):
        for changed in ("human_review_attested","production_release_allowed","profile_file_sha256","scope","source"):
            packet=deepcopy(build_packet(COMPLETE))
            if changed=="source":
                packet["answer_trace"][1]["source"]="REAL_SPECIALIST"
            else:
                packet[changed]=True
            packet.pop("receipt_sha256")
            packet["receipt_sha256"]=_hash(packet)
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                verify_packet(packet)

    def test_untrusted_bytes_are_bounded_and_duplicate_keys_rejected(self):
        with TemporaryDirectory() as td:
            path=Path(td)/"receipt.json"
            for raw in (b"x"* (MAX_PACKET+1),b'{"scope":"fake","scope":"double"}'):
                path.write_bytes(raw)
                with self.subTest(size=len(raw)),self.assertRaises(ValueError):
                    read_packet(path)
