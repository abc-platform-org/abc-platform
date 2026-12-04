import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.phase05_profiles.planner import PROFILE_FILE, load_profiles, plan
from experiments.phase05_profiles.run_golden import run


class Phase05GoldenProfileReviewTests(unittest.TestCase):
    def profile_mutation(self, mutate):
        doc=json.loads(PROFILE_FILE.read_bytes())
        mutate(doc["profiles"][0]["questions"])
        with TemporaryDirectory() as folder:
            path=Path(folder)/"spec.json"
            path.write_text(json.dumps(doc),encoding="utf-8")
            return load_profiles(path)

    def test_exact_profiles_and_golden_count(self):
        report=run()
        self.assertEqual(report["passed"],72)
        self.assertEqual(len({r["archetype"] for r in report["results"]}),6)
        self.assertFalse(report["production_release_allowed"])

    def test_cannot_hide_critical_question_behind_preference(self):
        with self.assertRaises(ValueError):
            self.profile_mutation(lambda qs:qs[1].update(
                when={"field":qs[0]["field"],"value":"NOT_REPORTED"}))

    def test_critical_unknown_is_never_an_unchecked_pass(self):
        with self.assertRaises(ValueError):
            self.profile_mutation(lambda qs:qs[1]["stop_values"].remove("UNKNOWN"))

    def test_bad_evidence_does_not_establish_readiness(self):
        variants=[{"archetype":"barber-cut","field":"scalp_concern","value":"DIAGNOSIS","source":"SELF_REPORTED"},
                  {"archetype":"barber-cut","field":"face-image","value":"clear","source":"INFERRED"},
                  {"archetype":"barber-cut","field":"scalp_concern","value":"REPORTED","source":"SELF_REPORTED",
                   "file":"unapproved"}]
        for data in variants:
            with self.subTest(data=data),self.assertRaises(ValueError):
                plan("barber-cut",[data])
