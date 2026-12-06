"""In-memory handoff bound to the same fictional consultation and look workflow."""
from experiments.phase05_profiles.review_packet import build_packet
from experiments.phase06_review.offline_decision_trace import digest
from experiments.phase07_visual.fixture_intake import Denied
from experiments.phase08_history.selective_refinement import SelectiveHistory

from .plan_preflight import preflight

SCHEMA = "abc.phase09.bound-fixture-review.v1"


class FixtureSessionReview:
    """Opaque process-local handles. No tokens, approvals, photos or real data enter the report."""

    def __init__(self, history):
        if type(history) is not SelectiveHistory:
            raise Denied("SYNTHETIC_HISTORY_REQUIRED")
        history.checkpoint()
        self._history = history
        self._consultation = None
        self._review = None
        self._receipt = None
        self._selection = None

    def record_consultation(self, answers):
        """Build the receipt in this fixture session; never accept a detached receipt."""
        self._history.checkpoint()
        if type(answers) is not list:
            raise Denied("FIXTURE_ANSWERS_REQUIRED")
        receipt = build_packet(answers)
        self._history.checkpoint()
        self._receipt = receipt
        self._consultation = object()
        self._review = None
        self._selection = None
        return self._consultation

    def prepare(self, consultation, expected):
        if consultation is None or consultation is not self._consultation:
            raise Denied("CONSULTATION_NOT_CURRENT_IN_FIXTURE_SESSION")
        self._evaluate(expected)
        self._selection = expected
        self._review = object()
        return self._review

    def report(self, review):
        if review is None or review is not self._review:
            raise Denied("REVIEW_NOT_CURRENT_IN_FIXTURE_SESSION")
        return self._evaluate(self._selection)

    def _evaluate(self, expected):
        receipt = self._receipt
        current_consultation = self._consultation
        report = preflight(self._history, expected, receipt)
        if current_consultation is not self._consultation:
            raise Denied("CONSULTATION_NOT_CURRENT_IN_FIXTURE_SESSION")
        provenance = report["provenance"] | {
            "fixture_session_link_verified": True,
            "real_session_verified": False,
        }
        provenance.pop("shared_session_verified")
        blockers = [
            "NO_VERIFIED_REAL_SESSION" if code == "NO_SHARED_SESSION_BINDING" else code
            for code in report["blocking_unknowns"]
        ]
        return report | {
            "schema": SCHEMA,
            "status": "READY_FOR_SYNTHETIC_REVIEW_ONLY",
            "provenance": provenance,
            "blocking_unknowns": blockers,
            "binding_sha256": digest({"schema": SCHEMA, **provenance}),
        }
