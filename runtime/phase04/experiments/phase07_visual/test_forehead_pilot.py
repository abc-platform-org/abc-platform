import json
from pathlib import Path
import unittest
from .forehead_pilot import SCHEMA,CONTROLS,STRATA,check_plan
from .review_preflight import context_hash,InvalidPacket
from .trial_intake import REQUIRED,instant

AT=instant("2026-12-08T10:45:00Z")
def digest(n):return f"{n:064x}"

def rehearsal(synthetic=True):
    a=[];g=[];assign=[]
    for i in range(8):
        k=f"CASE-{i}"
        a.append(dict(sample_ref=k,image_sha=digest(100+i),
                      source_kind="SYNTHETIC" if synthetic else "CONSENTED_CAPTURE"))
        assign.append(dict(sample_ref=k,subject_ref=f"SUBJECT-{i}",
            split="DEVELOPMENT_CHECK" if i<4 else "HOLDOUT",strata=[sorted(STRATA)[i%4]]))
    t=dict(mode="SYNTHETIC_REHEARSAL" if synthetic else "REPRESENTATIVE_INTAKE",
        purpose="PRIVATE-VISUAL-QA",environment="LOCAL_PRIVATE_NO_NETWORK",
        candidate_commit="a"*40,artifact_sha=digest(11),protocol_sha=digest(12),
        cohort_sha=context_hash(a),steward_ref="STEWARD-A",specialist_ref="REVIEWER-A",local_device_ref="DEVICE-A",
        start_utc="2026-12-08T10:00:00Z",end_utc="2026-12-08T11:00:00Z")
    for i,row in enumerate(a):
        g.append(dict(grant_ref=f"GRANT-{i}",sample_ref=row["sample_ref"],image_sha=row["image_sha"],
            session_sha=context_hash(t),adult_evidence_sha=digest(200+i),permission_evidence_sha=digest(300+i),
            permissions=sorted(REQUIRED),valid_from_utc="2026-12-08T09:00:00Z",
            expires_utc="2026-12-08T12:00:00Z",delete_by_utc="2026-12-08T11:00:00Z",revoked_utc=None))
    p=dict(lock_utc="2026-12-08T09:30:00Z",model_freeze_utc="2026-12-08T10:15:00Z",
        model_operator_ref="MODEL-OP-A",second_reviewer_ref="REVIEWER-B",assignments=assign)
    votes=[];obs=[]
    for i,row in enumerate(a):
        for j,reviewer in enumerate(("REVIEWER-A","REVIEWER-B")):
            votes.append(dict(sample_ref=row["sample_ref"],reviewer_ref=reviewer,image_sha=row["image_sha"],
                labels_sha=digest(400+i*2+j),plan_sha=context_hash(p),
                signed_utc="2026-12-08T10:10:00Z",blinded=True))
        if i>=4:
            obs.append(dict(sample_ref=row["sample_ref"],run_sha=context_hash(t),model_sha=t["artifact_sha"],
                image_sha=row["image_sha"],labels_a_sha=digest(400+i*2),labels_b_sha=digest(401+i*2),
                observed_utc="2026-12-08T10:30:00Z",eligible=100,colored=85,protected=0,outside=0,uncertain=0))
    return dict(schema=SCHEMA,intake=dict(schema="ABC-L07-PRIVATE-TRIAL-INTAKE-v1",session=t,assets=a,grants=g),
        plan=p,ratification=dict(session_sha=context_hash(t),plan_sha=context_hash(p),
            rights_receipt_sha=digest(501),venue_receipt_sha=digest(502),reviewed_by="STEWARD-A"),
        votes=votes,observations=obs,controls=CONTROLS.copy())

class ForeheadPilot(unittest.TestCase):
    def test_rehearsal_is_blocked_and_aggregate_only(self):
        report=check_plan(rehearsal(),AT)
        self.assertEqual(report["blockers"],{"SYNTHETIC_ONLY":1})
        self.assertEqual(report["heldout_observations"],4)
        self.assertNotIn("CASE-",json.dumps(report))

    def test_well_shaped_mock_rights_do_not_grant_authority(self):
        r=check_plan(rehearsal(False),AT)
        self.assertEqual(r["status"],"METADATA_COMPLETE_ORIGINAL_EVIDENCE_REVIEW_REQUIRED")
        for k in ("training_authorized","real_media_ingest_authorized","phase_07_accepted","customer_release_authorized"):
            self.assertIs(r[k],False)

    def test_cross_split_same_subject_role_collision_and_missing_stratum(self):
        x=rehearsal()
        x["plan"]["assignments"][4]["subject_ref"]=x["plan"]["assignments"][0]["subject_ref"]
        x["plan"]["assignments"][1]["strata"]=[x["plan"]["assignments"][0]["strata"][0]]
        x["plan"]["second_reviewer_ref"]=x["plan"]["model_operator_ref"]
        b=check_plan(x,AT)["blockers"]
        for key in ("SUBJECT_SPLIT_LEAKAGE","ROLE_COLLISION","MISSING_REQUIRED_STRATUM"):
            self.assertIn(key,b)

    def test_late_unblinded_vote_and_changed_model_are_rejected(self):
        x=rehearsal()
        x["votes"][8].update(blinded=1,signed_utc="2026-12-08T10:20:00Z")
        x["observations"][2]["model_sha"]=digest(999)
        b=check_plan(x,AT)["blockers"]
        for key in ("BLIND_REVIEW_UNBOUND","OBSERVATION_NOT_BOUND_OR_NOT_HELD_OUT","MISSING_HELDOUT_OBSERVATIONS"):
            self.assertIn(key,b)

    def test_wrong_scope_revocation_and_missing_original_blocks(self):
        x=rehearsal()
        x["intake"]["grants"][0]["permissions"].append("MODEL_TRAINING")
        x["intake"]["grants"][1]["revoked_utc"]="2026-12-08T10:20:00Z"
        x["ratification"]=None
        b=check_plan(x,AT)["blockers"]
        for key in ("MISSING_OR_EXCESS_PERMISSION","REVOCATION_RECORDED","ORIGINAL_RIGHTS_AND_ROOM_UNVERIFIED"):
            self.assertIn(key,b)

    def test_single_protected_or_uncertain_pixel_and_low_coverage_fail(self):
        x=rehearsal()
        x["observations"][0]["protected"]=1
        x["observations"][1]["uncertain"]=1
        x["observations"][2]["colored"]=84
        b=check_plan(x,AT)["blockers"]
        self.assertEqual(b["UNSAFE_PIXEL_CHANGE"],2)
        self.assertEqual(b["INSUFFICIENT_PER_CASE_COVERAGE"],1)

    def test_no_raw_media_references_and_no_boolean_counts(self):
        x=rehearsal()
        x["observations"][0]["eligible"]=True
        with self.assertRaises(InvalidPacket):check_plan(x,AT)
        x=rehearsal()
        x["intake"]["assets"][0]["url"]="https://example.com/image.jpg"
        with self.assertRaises(InvalidPacket):check_plan(x,AT)

    def test_unverified_delete_and_future_observation_block(self):
        x=rehearsal()
        x["controls"]["DELETE_ARTIFACTS"]="PENDING"
        x["observations"][0]["observed_utc"]="2026-12-08T10:55:00Z"
        b=check_plan(x,AT)["blockers"]
        self.assertIn("CONTROL_NOT_CONFIRMED",b)
        self.assertIn("OBSERVATION_NOT_BOUND_OR_NOT_HELD_OUT",b)

if __name__=="__main__":unittest.main()
