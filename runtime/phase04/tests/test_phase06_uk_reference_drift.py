import unittest

from experiments.phase06_review import uk_reference_drift as drift

BASE = "a"*64
ROW = b'<div><span>S13:</span> Fictional consultation reference with no authority.</div>'


class ReferenceDriftTests(unittest.TestCase):
    def test_fresh_repeat_preserves_separate_historical_hold(self):
        result = drift.compare(ROW,ROW,historical_sha256=BASE)
        self.assertTrue(result["raw_captures_match"])
        self.assertTrue(result["current_locator_fingerprints_match"])
        self.assertFalse(result["historical_pin_matches_latest_capture"])
        for flag,value in drift.BOUNDARIES.items():
            self.assertIs(result[flag],value)

    def test_markup_or_space_change_keeps_same_locator_fingerprint(self):
        updated = ROW.replace(b"consultation reference",b"consultation&nbsp;reference")
        result = drift.compare(ROW,b"<main>"+updated+b"</main>",historical_sha256=BASE)
        self.assertFalse(result["raw_captures_match"])
        self.assertTrue(result["current_locator_fingerprints_match"])

    def test_changed_locator_is_not_accepted(self):
        result = drift.compare(ROW,ROW.replace(b"with no",b"with a"),historical_sha256=BASE)
        self.assertEqual(result["diagnosis"],"CURRENT_LOCATOR_CHANGED_REVIEW_REQUIRED")
        self.assertFalse(result["rights_approved"])

    def test_hidden_or_script_only_locator_is_rejected(self):
        for captured in (b"<script>"+ROW+b"</script>",b"<div hidden>"+ROW+b"</div>",
                         b"<template>"+ROW+b"</template>",ROW.replace(b"S13:",b"S12:")):
            with self.subTest(captured=captured),self.assertRaises(ValueError):
                drift.inspect(captured)

    def test_duplicate_locator_is_rejected(self):
        with self.assertRaises(ValueError):
            drift.inspect(ROW+ROW)

    def test_invalid_encoding_or_oversized_capture_is_rejected(self):
        for content in (b"\xff"+ROW,b"a"*(drift.MAX_CAPTURE+1)):
            with self.subTest(kind=len(content)),self.assertRaises(ValueError):
                drift.inspect(content)

    def test_even_matching_historical_bytes_do_not_establish_authority(self):
        report=drift.compare(ROW,ROW,historical_sha256=drift.sha(ROW))
        self.assertTrue(report["historical_pin_matches_latest_capture"])
        self.assertFalse(report["customer_release_authorized"])
        self.assertFalse(report["professional_use_approved"])
