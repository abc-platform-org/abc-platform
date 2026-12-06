"""Synthetic handoff diagnostic. Never compiles or authorizes a professional plan."""
from experiments.phase06_review import offline_decision_trace as decision
from experiments.phase07_visual import fixture_intake as media
from experiments.phase08_history.selective_refinement import SelectiveHistory
from experiments.phase08_history.look_history import Checkpoint

SCHEMA = "abc.phase09.fixture-plan-preflight.v1"
BLOCKERS = (
    "NO_SHARED_SESSION_BINDING",
    "NO_VERIFIED_STARTING_CONDITIONS_OR_SAFETY_FINDINGS",
    "NO_APPROVED_VERSION_BOUND_SOP",
    "NO_VERIFIED_SALON_CAPABILITY",
    "NO_INDEPENDENT_SPECIALIST_VALIDATION",
)


def preflight(history, expected, consultation_receipt):
    if type(history) is not SelectiveHistory:
        raise media.Denied("SYNTHETIC_HISTORY_REQUIRED")
    current = history.checkpoint()
    if type(expected) is not Checkpoint or current != expected:
        raise media.Denied("STALE_SELECTION")
    if current.selected_id is None or current.selected_id != current.active_id:
        raise media.Denied("LOCKED_SELECTION_REQUIRED")
    selected, _ = history.compare(current.selected_id, current.selected_id)

    trace = decision.replay(consultation_receipt)
    if (trace["scope"] != "SYNTHETIC_DEVELOPMENT_ONLY"
            or trace["recommendation"] is not None or trace["look_spec"] is not None
            or trace["downstream_dispatch_authorized"] is not False
            or trace["customer_release_authorized"] is not False
            or trace["stages"][-1] != {"engine": "ENG-07", "state": "NOT_DISPATCHED"}):
        raise media.Denied("UNEXPECTED_UPSTREAM_AUTHORITY")
    # Recheck immediately before emitting. This is not a distributed grant.
    if history.checkpoint() != expected:
        raise media.Denied("STALE_SELECTION")

    provenance = {
        "version": selected.id,
        "selection_generation": current.generation,
        "source_fixture_id": selected.original_id,
        "preview_sha256": selected.preview_sha256,
        "consultation_receipt_sha256": trace["receipt_sha256"],
        "decision_trace_sha256": trace["trace_sha256"],
        "shared_session_verified": False,
    }
    return {
        "schema": SCHEMA,
        "scope": "SYNTHETIC_DIAGNOSTIC_ONLY",
        "status": "BLOCKED_NOT_A_TECHNICAL_PLAN",
        "service": trace["service"],
        "provenance": provenance,
        "binding_sha256": decision.digest({"schema": SCHEMA, **provenance}),
        "blocking_unknowns": list(BLOCKERS),
        "feasibility_status": "UNKNOWN",
        "professional_sop": None,
        "technical_plan": None,
        "specialist_validated": False,
        "salon_handoff_authorized": False,
        "execution_authorized": False,
    }
