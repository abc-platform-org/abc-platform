from dataclasses import FrozenInstanceError
from unittest import TestCase
from unittest.mock import patch

from experiments.phase07_visual.fixture_intake import Denied, PURPOSES
from experiments.phase07_visual.visual_fixture_flow import VisualFixtureIntake
from experiments.phase08_history.look_history import LookHistory

A = ("fixture:tenant-a", "fixture:session")
B = ("fixture:tenant-b", "fixture:session")


class LookHistoryTests(TestCase):
    def setUp(self):
        self.lab = VisualFixtureIntake()
        self.g = self.lab.grant(A, PURPOSES)
        self.original = self.lab.capture(A, self.g, "visual")
        self.first = self.preview()
        self.history = LookHistory(self.lab, A, self.g, self.first["preview_id"])

    def preview(self):
        ticket = self.lab.begin(A, self.g, self.original["original_id"])
        return self.lab.finish(A, self.g, ticket)

    def append(self):
        return self.history.append(self.history.checkpoint(), self.preview()["preview_id"])

    def test_second_render_has_immutable_lineage_and_same_base(self):
        child = self.append()
        first, right = self.history.compare(1, child.id)
        self.assertEqual(right.parent_id, 1)
        self.assertEqual(first.original_id, right.original_id)
        self.assertNotEqual(first.preview_id, right.preview_id)
        with self.assertRaises(FrozenInstanceError):
            child.parent_id = None

    def test_revert_preserves_history_and_edits_create_a_separate_branch(self):
        v2 = self.append()
        cp = self.history.revert(self.history.checkpoint(), 1)
        self.assertEqual(cp.active_id, 1)
        v3 = self.append()
        self.assertEqual(v3.parent_id, v2.parent_id)
        self.assertEqual([v.id for v in self.history.versions()], [1, 2, 3])

    def test_old_result_cannot_write_even_when_active_pointer_returns(self):
        pending = self.history.checkpoint()
        self.append()
        self.history.revert(self.history.checkpoint(), 1)
        with self.assertRaisesRegex(Denied, "STALE_VERSION"):
            self.history.append(pending, self.preview()["preview_id"])
        self.assertEqual(len(self.history.versions()), 2)

    def test_lock_excludes_append_and_revert(self):
        v2 = self.append()
        self.history.lock(self.history.checkpoint())
        cp = self.history.checkpoint()
        self.assertEqual(cp.selected_id, v2.id)
        with self.assertRaisesRegex(Denied, "SELECTED_VERSION_LOCKED"):
            self.history.append(cp, self.preview()["preview_id"])
        with self.assertRaisesRegex(Denied, "SELECTED_VERSION_LOCKED"):
            self.history.revert(cp, 1)

    def test_other_baseline_or_duplicate_preview_is_denied(self):
        cp = self.history.checkpoint()
        with self.assertRaisesRegex(Denied, "PREVIEW_ALREADY_VERSIONED"):
            self.history.append(cp, self.first["preview_id"])
        valid = self.preview()
        original = self.lab.preview_metadata

        def other_source(scope, generation, id_):
            meta = original(scope, generation, id_)
            return meta | {"derived_from": "fixture:other"} if id_ == valid["preview_id"] else meta

        with patch.object(self.lab, "preview_metadata", side_effect=other_source):
            with self.assertRaisesRegex(Denied, "DIFFERENT_ORIGINAL"):
                self.history.append(cp, valid["preview_id"])

    def test_cross_tenant_access_and_revocation_close_history(self):
        g = self.lab.grant(B, PURPOSES)
        with self.assertRaisesRegex(Denied, "PREVIEW_UNAVAILABLE"):
            LookHistory(self.lab, B, g, self.first["preview_id"])
        self.append()
        self.lab.revoke(A, self.g)
        with self.assertRaisesRegex(Denied, "CONSENT_REQUIRED"):
            self.history.compare(1, 2)
        with self.assertRaisesRegex(Denied, "CONSENT_REQUIRED"):
            self.history.versions()
