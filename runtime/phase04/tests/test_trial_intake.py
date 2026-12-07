"""Executable fail-closed checks with fictitious Phase 07 rights metadata."""
import json
from pathlib import Path
import unittest

from experiments.phase07_visual import trial_intake as intake

NOW = intake.instant("2026-12-07T13:00:00Z")


def example():
    assets = [{"sample_ref":"SAMPLE-A","image_sha":"1"*64,"source_kind":"CONSENTED_CAPTURE"}]
    session = {"mode":"REPRESENTATIVE_INTAKE","purpose":intake.PURPOSE,"environment":"LOCAL_PRIVATE_NO_NETWORK",
        "candidate_commit":"a"*40,"artifact_sha":"2"*64,"protocol_sha":"3"*64,
        "cohort_sha":intake.context_hash(assets),"steward_ref":"STEWARD-A","specialist_ref":"SPECIALIST-A",
        "local_device_ref":"DEVICE-A","start_utc":"2026-12-07T15:00:00Z","end_utc":"2026-12-07T16:00:00Z"}
    grants = [{"grant_ref":"GRANT-A","sample_ref":"SAMPLE-A","image_sha":"1"*64,"session_sha":intake.context_hash(session),
        "adult_evidence_sha":"5"*64,"permission_evidence_sha":"7"*64,"permissions":sorted(intake.REQUIRED),
        "valid_from_utc":"2026-12-07T12:00:00Z","expires_utc":"2026-12-07T17:00:00Z",
        "delete_by_utc":"2026-12-07T16:30:00Z","revoked_utc":None}]
    return {"schema":intake.SCHEMA,"session":session,"assets":assets,"grants":grants}


class IntakeTest(unittest.TestCase):
    def check(self, packet, key):
        result=intake.inspect(packet,NOW)
        self.assertEqual(result["status"], "HOLD")
        self.assertGreater(result["blocker_counts"][key],0)
        self.assertIs(result["real_media_ingest_authorized"],False)

    def test_valid_shape_never_verifies_rights_or_authorizes(self):
        result = intake.inspect(example(),NOW)
        self.assertEqual(result["status"],"SHAPE_MATCHED_ORIGINALS_STILL_REQUIRE_VERIFICATION")
        for key in ("original_authority_verified","real_media_ingest_authorized",
                    "phase_07_accepted","phase_08_entry_authorized"):
            self.assertIs(result[key],False)

    def test_missing_grant_cannot_pass(self):
        packet = example()
        packet["grants"]=[]
        self.check(packet,"MISSING_PER_ASSET_GRANT")

    def test_per_sample_and_bound_session_substitution(self):
        packet=example()
        packet["assets"][0]["image_sha"]="3"*64
        self.check(packet,"GRANT_IMAGE_MISMATCH")
        self.check(packet,"COHORT_REGISTRY_MISMATCH")
        packet=example()
        packet["session"]["candidate_commit"]="b"*40
        self.check(packet,"GRANT_SESSION_MISMATCH")

    def test_revocation_even_when_a_claim_still_says_valid(self):
        packet=example()
        packet["grants"][0]["revoked_utc"]="2026-12-07T13:00:00Z"
        self.check(packet,"REVOCATION_RECORDED")

    def test_rights_must_cover_work_and_end_before_retention_expires(self):
        for field,value,key in (
            ("valid_from_utc","2026-12-07T15:01:00Z","GRANT_DOES_NOT_COVER_RUN"),
            ("expires_utc","2026-12-07T16:00:00Z","GRANT_DOES_NOT_COVER_RUN"),
            ("delete_by_utc","2026-12-07T15:59:59Z","GRANT_DOES_NOT_COVER_RUN"),
            ("delete_by_utc","2026-12-07T18:00:00Z","INVALID_RETENTION_WINDOW"),
        ):
            with self.subTest(field=field,key=key):
                packet=example()
                packet["grants"][0][field]=value
                self.check(packet,key)

    def test_permission_cannot_add_export_or_skip_review(self):
        for permissions in (["LOCAL_TEST_READ"], sorted(intake.REQUIRED)+["PUBLIC_EXPORT"], sorted(intake.REQUIRED)*2):
            packet=example()
            packet["grants"][0]["permissions"]=permissions
            self.check(packet,"MISSING_OR_EXCESS_PERMISSION")

    def test_closed_run_and_steward_specialist_conflict(self):
        packet=example()
        checked_at=intake.instant(packet["session"]["end_utc"])
        self.assertEqual(intake.inspect(packet,checked_at)["blocker_counts"]["RUN_WINDOW_ENDED"],1)
        packet["session"]["specialist_ref"]=packet["session"]["steward_ref"]
        self.check(packet,"INDEPENDENT_REVIEWER_NOT_SEPARATE")

    def test_wrong_environment_and_synthetic_substitution(self):
        packet=example()
        packet["session"]["environment"]="PUBLIC_HOST"
        self.check(packet,"WRONG_SCOPE_OR_ENVIRONMENT")
        packet=example()
        packet["assets"][0]["source_kind"]="SYNTHETIC"
        self.check(packet,"SYNTHETIC_AS_REPRESENTATIVE")

    def test_reject_input_image_or_speculative_time(self):
        packet=example()
        packet["assets"][0]["image"]="data:image/png;base64,AA=="
        with self.assertRaises(intake.InvalidPacket):
            intake.inspect(packet,NOW)
        packet=example()
        packet["grants"][0]["expires_utc"]="2026-12-07T17:00:00+00:00"
        with self.assertRaises(intake.InvalidPacket):
            intake.inspect(packet,NOW)

    def test_committed_empty_rehearsal_remains_hold(self):
        fixture=Path(intake.__file__).with_name("trial_intake.synthetic.v1.json")
        self.check(json.loads(fixture.read_bytes()),"SYNTHETIC_ONLY")
