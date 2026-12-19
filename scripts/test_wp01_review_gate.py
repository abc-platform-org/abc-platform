import copy
import json
import unittest

from wp01_review_gate import evaluate, PR, REPO, REVIEWER, REVIEWER_ID, NUMBERS

HEAD = "a" * 40
BODY = {"schema": "abc.wp01.independent-review.v1", "ledger_sha256": "b"*64,
        "phase04_delta_sha256": "c"*64, "pr_dispositions": {str(n): "ACCEPT" for n in NUMBERS},
        "pr75_distinct_sql": "ACCEPT_HISTORICAL_ONLY_NOT_ACTIVATED"}


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.pr = {"number": PR, "state": "open", "user": {"id": 42},
                   "head": {"sha": HEAD, "repo": {"full_name": REPO}},
                   "base": {"repo": {"full_name": REPO}}}
        self.perm = {"permission": "write", "user": {"id": REVIEWER_ID, "login": REVIEWER}}
        self.review = {"id": 7, "user": {"id": REVIEWER_ID, "login": REVIEWER},
                       "state": "APPROVED", "commit_id": HEAD,
                       "submitted_at": "2026-12-19T12:00:00Z", "body": json.dumps(BODY)}
        self.reviews = [self.review]

    def fetch(self, path):
        if path == f"/pulls/{PR}":
            return self.pr
        if path == f"/collaborators/{REVIEWER}/permission":
            return self.perm
        if path == f"/pulls/{PR}/reviews?per_page=100&page=1":
            return self.reviews
        raise AssertionError(path)

    def deny(self):
        with self.assertRaises((ValueError, KeyError, OSError)):
            evaluate(self.fetch, HEAD, BODY)

    def test_valid_live_shape(self):
        self.assertEqual(evaluate(self.fetch, HEAD, BODY)["review_id"], 7)

    def test_no_live_review(self):
        self.reviews = []
        self.deny()

    def test_fabricated_local_record(self):
        self.reviews = [{"status": "ACCEPTED_WITH_VERIFIED_EVIDENCE",
                         "reviewer": REVIEWER, "review_id": "fake", "state": "APPROVED",
                         "commit": HEAD, "evidence": "fake"}]
        self.deny()

    def test_wrong_head(self):
        self.review["commit_id"] = "0"*40
        self.deny()

    def test_dismissed(self):
        self.review["state"] = "DISMISSED"
        self.deny()

    def test_latest_changes_requested(self):
        self.reviews.append(dict(self.review, id=8, state="CHANGES_REQUESTED"))
        self.deny()

    def test_self_review(self):
        self.pr["user"]["id"] = REVIEWER_ID
        self.deny()

    def test_wrong_repo(self):
        self.pr["head"]["repo"]["full_name"] = "other/repo"
        self.deny()

    def test_read_permission(self):
        self.perm["permission"] = "read"
        self.deny()

    def test_wrong_id(self):
        self.review["user"]["id"] = 123
        self.deny()

    def test_missing_pr(self):
        body = copy.deepcopy(BODY)
        del body["pr_dispositions"]["75"]
        self.review["body"] = json.dumps(body)
        self.deny()

    def test_wrong_digest(self):
        self.review["body"] = json.dumps(dict(BODY, ledger_sha256="0"*64))
        self.deny()

    def test_no_historical_hold(self):
        self.review["body"] = json.dumps(dict(BODY, pr75_distinct_sql="ACTIVATE"))
        self.deny()

    def test_api_outage(self):
        def unavailable(path):
            raise OSError("unavailable")
        with self.assertRaises(OSError):
            evaluate(unavailable, HEAD, BODY)

    def test_no_comment_substitute(self):
        self.review["state"] = "COMMENTED"
        self.deny()

    def test_concurrent_head_change(self):
        count = 0
        def changed(path):
            nonlocal count
            result = self.fetch(path)
            if path == f"/pulls/{PR}":
                count += 1
                if count > 1:
                    result = copy.deepcopy(result)
                    result["head"]["sha"] = "f"*40
            return result
        with self.assertRaises(ValueError):
            evaluate(changed, HEAD, BODY)


if __name__ == "__main__":
    unittest.main(verbosity=2)
