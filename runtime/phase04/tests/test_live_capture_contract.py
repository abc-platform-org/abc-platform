"""Run Phase 7 fresh-raster guards in the existing local foundation suite."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

RUNTIME = Path(__file__).resolve().parents[1]
LIVE = RUNTIME / "experiments" / "phase07_visual" / "live_capture"


class LiveCaptureContractTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node not available for browser contract tests")
    def test_node_capture_and_matte_contracts(self):
        result = subprocess.run(
            ["node", "--test", str(LIVE / "session.test.mjs"), str(LIVE / "matte.test.mjs"),
             str(LIVE / "boundary.test.mjs"), str(LIVE / "skin-field.test.mjs"),
             str(LIVE / "patch-strand.test.mjs"), str(LIVE / "head-context.test.mjs"),
             str(LIVE / "blind_reference" / "blind.test.mjs"),
             str(LIVE / "internal_reference" / "continuity.test.mjs"),
             str(LIVE / "geodesic_reference" / "geodesic.test.mjs"),
             str(LIVE / "photo_adaptive" / "quality.test.mjs"),
             str(LIVE / "visual_gate" / "visual.test.mjs"), str(LIVE / "target-color.test.mjs"),
             str(LIVE / "mirror_evidence" / "mirror.test.mjs")],
            cwd=LIVE,
            capture_output=True,
            text=True,
            timeout=45,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


    def test_rejected_boundary_experiments_remain_outside_studio(self):
        # The rehearsal is not permission to replace the on-device preview.
        for name in ("build.py", "shell.js"):
            source = (LIVE / name).read_text(encoding="utf-8")
            for lab in ("boundary.mjs", "refineBoundary", "crop-evidence.mjs", "fuseCrop", "skin-field.mjs", "rebuildContact", "patch-strand.mjs", "compilePatchModel", "head-context.mjs", "headContext"):
                self.assertNotIn(lab, source)
        report = json.loads((LIVE / "boundary-replay.v3.json").read_text(encoding="utf-8"))
        self.assertIs(report["releaseAccepted"], False)
        self.assertIs(report["routedInStudio"], False)
        self.assertEqual(report["qualityStatus"], "REJECTED_FOR_CUSTOMER")
        self.assertEqual(len(report["results"]), report["counts"]["variants"])
        for name in ("candidate", "multiScale"):
            self.assertGreater(report["arms"][name]["skin_failure_cases_any_palette"], 0)
            self.assertGreater(report["arms"][name]["ash_fringe_cases_below_target"], 0)

    def test_skin_field_does_not_enter_studio_on_failed_photographic_replay(self):
        report = json.loads((LIVE / "skin-field-replay.v4.json").read_text(encoding="utf-8"))
        self.assertIs(report["releaseAccepted"], False)
        self.assertIs(report["routedInStudio"], False)
        self.assertIs(report["privateCameraTest"]["details"]["releaseAccepted"], False)
        self.assertEqual(report["networkRequests"], 0)
        self.assertEqual(len(report["results"]), 39)
        for name in ("fieldCautious", "fieldTrace"):
            self.assertGreater(report["arms"][name]["skinFailureCases"], 0)
            self.assertGreater(report["arms"][name]["ashBelow85Percent"], 0)

    def test_trained_patch_model_failed_and_was_not_routed(self):
        report = json.loads((LIVE / "patch-replay.v5.json").read_text(encoding="utf-8"))
        self.assertIs(report["releaseAccepted"], False)
        self.assertIs(report["routedInStudio"], False)
        self.assertEqual(report["acceptance"]["engineeringStatus"], "REJECTED")
        self.assertEqual(report["calibrationTotals"]["skinPredictedHair"], 0)
        self.assertGreater(report["heldoutStrictTotals"]["skinPredictedHair"], 0)
        self.assertEqual(report["jsRuntimePort"]["matchedClassification"], 60)

    def test_head_context_uses_matched_comparison_and_keeps_failed_model_out(self):
        report = json.loads((LIVE / "head-context-replay.v6.json").read_text(encoding="utf-8"))
        self.assertEqual(report["detectorRequests"], 0)
        self.assertIs(report["routedInStudio"], False)
        self.assertIs(report["releaseAccepted"], False)
        baseline = report["arms"]["patch"]["heldoutStrict"]
        for name in ("patch", "wholeHead", "fusion"):
            arm = report["arms"][name]
            self.assertEqual(arm["admission"]["engineeringStatus"], "REJECTED")
            self.assertEqual([(r["id"], r["variant"]) for r in baseline],
                             [(r["id"], r["variant"]) for r in arm["heldoutStrict"]])

    def test_blind_rehearsal_does_not_assert_customer_or_independent_acceptance(self):
        d = LIVE / "blind_reference"
        r = json.loads((d / "blind-rehearsal.v7.json").read_text(encoding="utf-8"))
        self.assertEqual(r["signedIndependentLabelPairs"], 0)
        self.assertIs(r["independentReferenceReady"], False)
        self.assertIs(r["releaseAccepted"], False)
        self.assertIs(r["browserRehearsal"]["physicalIphone"], False)
        self.assertEqual(r["browserRehearsal"]["networkRequests"], 0)
        shell = (LIVE / "build.py").read_text(encoding="utf-8")
        self.assertNotIn("blind_reference", shell)

    def test_internal_reference_reports_rejections_and_stays_outside_studio(self):
        lab = LIVE / "internal_reference"
        report = json.loads((lab / "replay.v8.json").read_text(encoding="utf-8"))
        for flag in ("releaseAccepted", "physicalIphone", "independentReview"):
            self.assertIs(report[flag], False)
        self.assertEqual(report["networkRequests"], 0)
        self.assertEqual(len(report["results"]), 5)
        photos = [r for r in report["results"] if r["expected"] == "portrait"]
        rendered = [r for r in photos if r["status"] == "REPLAYED"]
        self.assertEqual(len(rendered), 2)
        for arm in ("baseline", "edgeOnly", "toneOnly", "combined", "guardedTone"):
            self.assertTrue(any(r[arm]["skinChanged"] > 0 for r in rendered))
            self.assertTrue(all(r[arm]["strandChanged"] / r[arm]["strand"] < .85 for r in rendered))
        self.assertEqual(sum(r["baseline"]["unsupportedWarm"] for r in rendered), 124)
        for script in ("build.py", "shell.js"):
            product = (LIVE / script).read_text(encoding="utf-8")
            for lab_only in ("internal_reference", "continuousAsh", "vetoSkinLookalikes"):
                self.assertNotIn(lab_only, product)

    def test_geodesic_replay_keeps_failed_recovery_out_of_studio(self):
        folder = LIVE / "geodesic_reference"
        evidence = json.loads((folder / "replay.v9.json").read_text(encoding="utf-8"))
        self.assertIs(evidence["releaseAccepted"], False)
        self.assertIs(evidence["routedInStudio"], False)
        cases = {r["id"]: r for r in evidence["results"]}
        self.assertGreater(cases["D05"]["balanced"]["skinChanged"], cases["D05"]["baseline"]["skinChanged"])
        self.assertEqual(cases["D03"]["status"], "RETAKE_REQUIRED")
        for filename in ("build.py", "shell.js"):
            code = (LIVE / filename).read_text(encoding="utf-8")
            for identifier in ("separateContact", "contact-geodesic", "geodesic_reference"):
                self.assertNotIn(identifier, code)

    def test_photo_adaptation_requires_exact_local_gate_and_is_off_route(self):
        lab = LIVE / "photo_adaptive"
        decision = json.loads((lab / "decision.v10.json").read_text(encoding="utf-8"))
        self.assertIs(decision["releaseAccepted"], False)
        self.assertEqual(decision["independentReview"], "NOT_EVALUATED")
        self.assertEqual(decision["physicalIphone"], "NOT_EVALUATED")
        self.assertTrue(all(arm["status"] == "REJECTED" for arm in decision["summary"].values()))
        for file in ("build.py", "shell.js"):
            for lab_only in ("photo_adaptive", "inferAppearance", "evaluateDevelopment"):
                self.assertNotIn(lab_only, (LIVE / file).read_text(encoding="utf-8"))

    def test_arbitrary_color_is_private_and_does_not_promote_hair_mask(self):
        d = json.loads((LIVE / "target-color-replay.v12.json").read_text())
        self.assertIs(d["productionRelease"], False)
        self.assertIs(d["independentReview"], False)
        self.assertIs(d["physicalIphone"], False)
        self.assertEqual(len(d["swatches"]), 16)
        for r in [r for r in d["results"] if r["status"] == "REPLAYED"]:
            self.assertEqual(r["buildMatteCalls"], 1)
            self.assertEqual(len({q["eligible"] for q in r["cases"].values()}), 1)
            self.assertTrue(all(q["lockedChanged"] == 0 for q in r["cases"].values()))
        c = json.loads((LIVE / "target-color-camera.v12.json").read_text())["rows"]
        self.assertEqual(c["positive"]["targetSwitches"], 3)
        for k in ("negative", "default"):
            self.assertIs(c[k]["details"]["recolorExecuted"], False)
        self.assertTrue(all(row["requests"] == 0 for row in c.values()))

    def test_same_frame_voting_is_not_a_studio_fallback(self):
        for file in ("build.py", "shell.js"):
            self.assertNotIn("mirror_evidence", (LIVE / file).read_text())

    def test_known_layer_truth_is_control_not_customer_acceptance(self):
        folder = LIVE / "layer_truth"
        result = json.loads((folder / "replay.v14.json").read_text())
        self.assertEqual((result["train"], result["calibration"], result["testing"]), (72, 16, 32))
        self.assertEqual(len(result["paletteControls"]), 5)
        self.assertEqual(len({r["seed"] for r in result["rows"]}), 32)
        self.assertTrue(result["ambiguityControl"]["observableEqual"])
        self.assertEqual(result["passesPerPositiveScene"],
                         {"coarse": 0, "learned": 0, "calibrated": 0, "known": 24})
        self.assertEqual(result["totals"]["known"]["skinRendered"], 0)
        self.assertGreater(result["totals"]["calibrated"]["skinRendered"], 0)
        for flag in ("routedInStudio", "releaseAccepted", "independentReview", "physicalIphone"):
            self.assertIs(result[flag], False)
        for file in ("build.py", "shell.js"):
            self.assertNotIn("layer_truth", (LIVE / file).read_text())

    def test_slimsam_real_mask_report_does_not_claim_render_or_acceptance(self):
        folder = LIVE / "segment_anything"
        r = json.loads((folder / "replay.v15.json").read_text())
        self.assertEqual(r["evidence"], "LOCAL_MASK_PROPOSAL_ONLY")
        for flag in ("releaseAccepted", "physicalIphone", "routedInStudio", "independentReview"):
            self.assertIs(r[flag], False)
        rows = {x["id"]: x for x in r["results"]}
        for ident in ("D02", "D03", "D04"):
            self.assertEqual(rows[ident]["status"], "INTAKE_WITHHELD")
            self.assertNotIn("scores", rows[ident])
        self.assertEqual(rows["D05"]["scores"]["samProtected"]["skinProposed"], 70)
        self.assertGreater(rows["D01"]["scores"]["samProtected"]["crownProposed"],
                           rows["D01"]["scores"]["baseline"]["crownProposed"])
        for ident in ("D01", "D05"):
            for score in rows[ident]["scores"].values():
                self.assertLess(100 * score["strandsProposed"], 85 * score["strands"])
        for filename in ("build.py", "shell.js"):
            self.assertNotIn("segment_anything", (LIVE / filename).read_text())

    def test_fractional_solver_rejects_material_failure_and_logs_anchor_starvation(self):
        d = LIVE / "fractional_edge"
        report = json.loads((d / "replay.v16.json").read_text())
        self.assertEqual(report["evidence"], "REAL_DEVELOPMENT_ALPHA_PROPOSAL_ONLY")
        self.assertIs(report["releaseAccepted"], False)
        rows = {x["id"]: x for x in report["results"]}
        for ident in ("D02", "D03", "D04"):
            self.assertEqual(rows[ident]["status"], "INTAKE_WITHHELD")
        for ident, locked, unknown in (("D01", 18, 0), ("D05", 12, 1)):
            self.assertEqual(rows[ident]["lockedStrandSignals"]["semanticSkin"], locked)
            self.assertEqual(rows[ident]["strandAnchoring"]["unknown"], unknown)
            for a in rows[ident]["fractional"].values():
                self.assertEqual(a["lockedProposed"], 0)
                self.assertLess(a["strandsProposed"] * 100, a["strands"] * 85)
        self.assertEqual(rows["D05"]["fractional"]["agreement"]["skinProposed"], 123)
        for name in ("build.py", "shell.js"):
            self.assertNotIn("fractional_edge", (LIVE / name).read_text())

    def test_prelock_real_photos_keep_product_lock_unchanged(self):
        report = json.loads((LIVE / "prelock" / "replay.v17.json").read_text())
        self.assertEqual(report["evidence"], "MASK_COUNTERFACTUAL_ONLY")
        self.assertIs(report["productionLockUnchanged"], True)
        for flag in ("releaseAccepted", "physicalIphone", "independentReview", "routedInStudio"):
            self.assertIs(report[flag], False)
        rows = {r["id"]: r for r in report["results"]}
        self.assertEqual(rows["D01"]["extraLockedStrand"], 0)
        self.assertEqual(rows["D05"]["extraLockedStrand"], 0)
        self.assertEqual(rows["D05"]["extraLockedSkin"], 4)
        for id_ in ("D02", "D03", "D04"):
            self.assertEqual(rows[id_]["status"], "WITHHELD")
        for name in ("build.py", "shell.js"):
            self.assertNotIn("prelock", (LIVE / name).read_text())

    def test_four_class_real_reference_is_disjoint_and_requires_fractional_coverage(self):
        folder = LIVE / "real_contact_reference"
        manifest = json.loads((folder / "sources.v18.json").read_text())
        blind = json.loads((LIVE / "blind_reference" / "public-pilot.cohort.v7.json").read_text())
        self.assertFalse({r["originalSha256"] for r in manifest["cases"]} &
                         {r["originalSha256"] for r in blind["cases"] + blind["controls"]})
        replay = json.loads((folder / "replay.v18.json").read_text())
        d = [r["diagnostic"] for r in replay["results"] if "diagnostic" in r]
        self.assertEqual(sum(x["counts"]["mixed"] for x in d), 131)
        self.assertEqual(sum(x["usableFractionalMixed"] for x in d), 4)
        self.assertEqual(sum(x["lockedMixed"] for x in d), 80)
        self.assertEqual(sum(x["bareProposed"] for x in d), 21)
        self.assertEqual(sum(r["status"] == "RETAKE_REQUIRED" for r in replay["results"]), 2)
        for flag in ("releaseAccepted", "physicalIphone", "independentReview", "routedInStudio"):
            self.assertIs(replay[flag], False)

    def test_four_class_candidate_fails_joint_gate_and_does_not_touch_production(self):
        q = json.loads((LIVE / "contact_classifier" / "replay.v19.json").read_text())
        self.assertEqual(q["designTrainingAdmission"], "REJECTED")
        self.assertIsNone(q["jointDesignCut"])
        self.assertTrue(all(x["mixedProposed"] == 0 and x["skinProposed"] == 0 for x in q["folds"]))
        eligible = [r for r in q["results"] if r["status"] == "COMPARED"]
        self.assertEqual(sum(r["eligibleMixed"] for r in eligible), 126)
        self.assertEqual(sum(r["calibrated"]["bareProposed"] for r in eligible), 233)
        self.assertTrue(all(r["calibrated"]["mixedProposed"] == 0 for r in eligible))
        self.assertIs(q["productionLocksUnchanged"], True)
        for k in ("independentReview", "physicalIphone", "routedInStudio", "releaseAccepted"):
            self.assertIs(q[k], False)
        for name in ("build.py", "shell.js"):
            self.assertNotIn("contact_classifier", (LIVE / name).read_text())

    def test_paired_design_pack_preserves_source_split_and_held_out_references(self):
        folder = LIVE / "paired_skin_design"
        d = json.loads((folder / "pairs.v20.json").read_text())
        audit = json.loads((folder / "audit.v20.json").read_text())
        self.assertEqual(d["matchedPairs"], 60)
        self.assertEqual(d["pairsPerSourcePartition"], {"design": 36, "calibration": 12, "challenge": 12})
        groups = {}
        for row in d["pairs"]:
            self.assertEqual(groups.setdefault(row["source"], row["partition"]), row["partition"])
        self.assertEqual(len(groups), 5)
        self.assertEqual(d["positivePixels"]["2"], 19861)
        self.assertEqual(audit["counts"]["shadowPixelsWithStrandLikeContrast"], 17526)
        self.assertIs(d["modelTrained"], False)
        self.assertIs(d["releaseAccepted"], False)
        for file in ("build.py", "shell.js"):
            self.assertNotIn("paired_skin_design", (LIVE / file).read_text())
