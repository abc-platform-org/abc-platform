"""Version-bound SOP/inventory rehearsal. No instructions or execution grants."""
from dataclasses import dataclass
from datetime import date

from experiments.phase06_review.offline_decision_trace import digest
from experiments.phase07_visual.fixture_intake import Denied

from .bound_session_review import FixtureSessionReview

SCHEMA = "abc.phase09.fixture-prerequisites.v1"
CAPABILITIES = frozenset({"fixture:station", "fixture:equipment-check", "fixture:stop-check"})


@dataclass(frozen=True)
class FixtureSOP:
    version: str
    start: date
    end: date
    required: frozenset[str]

    def descriptor(self):
        return {"version": self.version, "valid_from": self.start.isoformat(),
                "valid_until_exclusive": self.end.isoformat(),
                "required": sorted(self.required), "service": "barber-cut"}


REGISTRY = (
    FixtureSOP("fixture:v0", date(2026, 12, 1), date(2026, 12, 6), CAPABILITIES),
    FixtureSOP("fixture:v1", date(2026, 12, 6), date(2026, 12, 8), CAPABILITIES),
    FixtureSOP("fixture:v2", date(2026, 12, 8), date(2026, 12, 12), CAPABILITIES),
)


class FixturePrerequisiteReview:
    def __init__(self, session):
        if type(session) is not FixtureSessionReview:
            raise Denied("SYNTHETIC_SESSION_REQUIRED")
        self._session = session
        self._candidate = None

    def evaluate(self, review_handle, sop_version, inventory, as_of):
        upstream = self._session.report(review_handle)
        if type(as_of) is not date:
            raise Denied("FIXTURE_DATE_REQUIRED")
        if type(inventory) is not frozenset or not inventory <= CAPABILITIES:
            raise Denied("FIXTURE_INVENTORY_REQUIRED")
        if sop_version is not None and type(sop_version) is not str:
            raise Denied("FIXTURE_SOP_VERSION_REQUIRED")
        sop = next((entry for entry in REGISTRY if entry.version == sop_version), None)
        issues, missing = [], []
        if sop is None:
            issues.append("FIXTURE_SOP_MISSING_OR_UNKNOWN")
        else:
            if not sop.start <= as_of < sop.end:
                issues.append("FIXTURE_SOP_OUTSIDE_VALIDITY")
            missing = sorted(sop.required - inventory)
            if missing:
                issues.append("FIXTURE_CAPABILITY_MISSING")
        binding = {
            "session_review_sha256": upstream["binding_sha256"],
            "sop_version": sop.version if sop else None,
            "sop_sha256": digest(sop.descriptor()) if sop else None,
            "inventory_sha256": digest(sorted(inventory)),
        }
        return {
            "schema": SCHEMA, "scope": "SYNTHETIC_DIAGNOSTIC_ONLY",
            "status": "FIXTURE_PREREQUISITES_BLOCKED" if issues else "READY_FOR_SYNTHETIC_REVIEW_ONLY",
            "issues": issues, "missing_capabilities": missing,
            "operational_blockers": list(upstream["blocking_unknowns"]),
            "binding": binding, "binding_sha256": digest({"schema": SCHEMA, **binding}),
            "technical_plan": None, "specialist_validated": False,
            "salon_handoff_authorized": False, "execution_authorized": False,
        }

    def prepare(self, review_handle, sop_version, inventory, as_of):
        self._candidate = None
        result = self.evaluate(review_handle, sop_version, inventory, as_of)
        if result["issues"]:
            raise Denied("FIXTURE_PREREQUISITES_BLOCKED")
        token = object()
        self._candidate = (token, review_handle, result["binding_sha256"])
        return token

    def reopen(self, token, sop_version, inventory, as_of):
        candidate = self._candidate
        if candidate is None or token is not candidate[0]:
            raise Denied("PREREQUISITE_REVIEW_NOT_CURRENT")
        try:
            result = self.evaluate(candidate[1], sop_version, inventory, as_of)
            if result["issues"] or result["binding_sha256"] != candidate[2]:
                raise Denied("PREREQUISITE_REVIEW_STALE")
        except ValueError:
            self._candidate = None
            raise
        return result
