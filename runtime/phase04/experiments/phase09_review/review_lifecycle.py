"""Complete local rehearsal of independent review. No licensed reviewer or real plan."""
from dataclasses import asdict, dataclass
from datetime import date

from experiments.phase06_review.offline_decision_trace import digest
from experiments.phase07_visual.fixture_intake import Denied

from .prerequisite_review import FixturePrerequisiteReview

SCHEMA = "abc.phase09.fixture-review-lifecycle.v1"
OUTCOMES = {
    "APPROVE": ("APPROVED_SIMULATION_ONLY", "FIXTURE_CHECKS_MATCHED"),
    "REJECT": ("REJECTED", "FIXTURE_STOP_REQUIRED"),
    "RETURN": ("RETURNED_FOR_CHANGES", "FIXTURE_CHANGES_NEEDED"),
}


@dataclass(frozen=True)
class ReviewInputs:
    prior_review: object
    sop_version: str | None
    capabilities: frozenset[str]
    as_of: date
    safety: str


@dataclass(frozen=True)
class Event:
    sequence: int
    actor: str
    state: str
    reason: str
    binding_sha256: str
    previous_sha256: str | None
    event_sha256: str


class FixtureReviewCase:
    """Volatile, isolated exercise; capabilities represent simulated roles only."""

    def __init__(self, gate):
        if type(gate) is not FixturePrerequisiteReview:
            raise Denied("FIXTURE_PREREQUISITE_REVIEW_REQUIRED")
        self._gate = gate
        self._submitter, self._reviewer = object(), object()
        self._reviewer_active = True
        self._events = []
        self._binding = None
        self._ticket = None

    def _append(self, actor, state, reason):
        fields = {
            "sequence": len(self._events) + 1,
            "actor": actor,
            "state": state,
            "reason": reason,
            "binding_sha256": self._binding,
            "previous_sha256": self._events[-1].event_sha256 if self._events else None,
        }
        self._events.append(Event(**fields, event_sha256=digest(fields)))

    def _preflight(self, inputs):
        if type(inputs) is not ReviewInputs:
            raise Denied("REVIEW_INPUTS_REQUIRED")
        if type(inputs.safety) is not str or inputs.safety not in {"CLEAR_FIXTURE", "STOP_FIXTURE", "UNKNOWN_FIXTURE"}:
            raise Denied("FIXTURE_SAFETY_STATUS_REQUIRED")
        report = self._gate.evaluate(inputs.prior_review, inputs.sop_version,
                                     inputs.capabilities, inputs.as_of)
        if report["status"] != "READY_FOR_SYNTHETIC_REVIEW_ONLY" or report["issues"]:
            raise Denied("PREREQUISITES_NOT_CURRENT")
        if (report["technical_plan"] is not None
                or report["execution_authorized"] is not False
                or report["salon_handoff_authorized"] is not False
                or report["specialist_validated"] is not False):
            raise Denied("UNEXPECTED_OPERATIONAL_AUTHORITY")
        return digest({"prerequisite_sha256": report["binding_sha256"], "fixture_safety": inputs.safety})

    def _require_ticket(self, ticket):
        if ticket is None or ticket is not self._ticket:
            raise Denied("CASE_REVISION_NOT_CURRENT")

    def _refresh(self, ticket, inputs):
        self._require_ticket(ticket)
        state = self._events[-1].state
        if state == "INVALIDATED":
            return
        try:
            if not self._reviewer_active:
                raise Denied("FIXTURE_REVIEW_ROLE_WITHDRAWN")
            if self._preflight(inputs) != self._binding:
                raise Denied("VERSION_OR_EVIDENCE_CHANGED")
        except ValueError as exc:
            # Program-produced failure codes only; never persist input text.
            reason = str(exc) if type(exc) is Denied else "EVIDENCE_REPLAY_REJECTED"
            self._append("SYSTEM", "INVALIDATED", reason)

    def submit(self, actor, inputs):
        if actor is not self._submitter:
            raise Denied("FIXTURE_SUBMITTER_REQUIRED")
        if not self._reviewer_active:
            raise Denied("FIXTURE_REVIEW_ROLE_WITHDRAWN")
        if self._events and self._events[-1].state not in {"RETURNED_FOR_CHANGES", "INVALIDATED"}:
            raise Denied("CASE_NOT_OPEN_FOR_RESUBMISSION")
        binding = self._preflight(inputs)
        if binding == self._binding:
            raise Denied("NO_MATERIAL_REVISION")
        self._binding = binding
        self._append("FIXTURE_SUBMITTER", "UNDER_REVIEW", "FIXTURE_PREREQUISITES_MATCHED")
        self._ticket = object()
        return self._ticket

    def decide(self, actor, ticket, inputs, decision, reason):
        if actor is not self._reviewer or not self._reviewer_active:
            raise Denied("INDEPENDENT_FIXTURE_REVIEWER_REQUIRED")
        self._refresh(ticket, inputs)
        if self._events[-1].state != "UNDER_REVIEW":
            raise Denied("CASE_NOT_REVIEWABLE")
        if type(decision) is not str or decision not in OUTCOMES or type(reason) is not str:
            raise Denied("UNKNOWN_DECISION")
        if decision == "APPROVE" and inputs.safety != "CLEAR_FIXTURE":
            raise Denied("FIXTURE_SAFETY_NOT_CLEAR")
        state, required = OUTCOMES[decision]
        if reason != required:
            raise Denied("INVALID_REASON")
        self._append("FIXTURE_REVIEWER", state, required)
        return self.status(ticket, inputs)

    def withdraw_reviewer(self, actor):
        # Only the simulated reviewer can withdraw its own review authority.
        if actor is not self._reviewer:
            raise Denied("INDEPENDENT_FIXTURE_REVIEWER_REQUIRED")
        self._reviewer_active = False
        if self._events and self._events[-1].state != "INVALIDATED":
            self._append("SYSTEM", "INVALIDATED", "FIXTURE_REVIEW_ROLE_WITHDRAWN")

    def status(self, ticket, inputs):
        self._refresh(ticket, inputs)
        return {
            "schema": SCHEMA, "scope": "SYNTHETIC_ONLY",
            "state": self._events[-1].state,
            "binding_sha256": self._binding,
            "audit": [asdict(event) for event in self._events],
            "technical_plan": None, "specialist_validated": False,
            "execution_authorized": False, "salon_handoff_authorized": False,
        }


def create_case_fixture(gate):
    """Construct fictional actors for rehearsal; not a credential issuer."""
    case = FixtureReviewCase(gate)
    return case, case._submitter, case._reviewer
