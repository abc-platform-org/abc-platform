"""Scoped, process-local search of generated Studio sessions and locked fixture looks."""
from dataclasses import dataclass
import re
from threading import RLock

from experiments.phase05_profiles.build_pilot_preview import build_graph
from experiments.phase07_visual.fixture_intake import PURPOSES, Denied as MediaDenied
from experiments.phase07_visual.visual_fixture_flow import VisualFixtureIntake
from experiments.phase08_history.selective_refinement import SelectiveHistory
from experiments.phase09_review.bound_session_review import FixtureSessionReview

from . import scheduling as s
from .branch_policy import ADMINS, PRINCIPALS, permitted
from .internal_action import MANAGERS
from .visits import FixtureVisits, _visit

SCHEMA = "abc.phase10.studio-search-fixture.v1"
_QUERY = re.compile(r"fx-(session|look)-[a-f0-9]{6,32}\Z")


@dataclass(frozen=True)
class _Entry:
    appointment_sha256: str
    revision: int
    visit: str
    specialist: str
    lab: VisualFixtureIntake
    media_scope: tuple
    generation: int
    flow: FixtureSessionReview
    review: object
    binding: str


class FixtureStudioSearch:
    """No persisted visual state, images, browser input or production handoff."""

    def __init__(self, calendar):
        if type(calendar) is not s.FixtureCalendar:
            raise s.Denied("FIXTURE_CALENDAR_REQUIRED")
        self._calendar = calendar
        self._stores = {}
        self._epochs = {}
        self._lock = RLock()

    @staticmethod
    def _scope(actor, branch):
        if (type(branch) is not tuple or len(branch) != 2 or
                any(type(v) is not str for v in branch) or branch not in ADMINS
                or type(actor) is not str or actor not in PRINCIPALS[branch]):
            raise s.Denied("STUDIO_SEARCH_SCOPE_DENIED")

    @staticmethod
    def _project(branch, entry, report):
        if (report["binding_sha256"] != entry.binding or
                report["provenance"]["fixture_session_link_verified"] is not True
                or report["provenance"]["real_session_verified"] is not False
                or report["execution_authorized"] is not False
                or report["salon_handoff_authorized"] is not False):
            raise s.Denied("STUDIO_SEARCH_INVALID_EVIDENCE")
        pair = ["fx-session-" + s.digest([SCHEMA, branch, entry.visit, entry.appointment_sha256, entry.revision])[:32],
                "fx-look-" + s.digest([SCHEMA, branch, entry.visit, entry.binding, entry.revision])[:32]]
        return [
            {"kind": kind, "id": id, "evidence_sha256": entry.binding}
            for kind, id in zip(("SESSION", "LOOK"), pair, strict=True)
        ]

    def start(self, actor, branch, visit, booking_sha256, *, fixture_consent):
        self._scope(actor, branch)
        _visit(visit)
        if fixture_consent is not True:
            raise s.Denied("STUDIO_FIXTURE_CONSENT_REQUIRED")
        with self._lock, self._calendar._connect() as con:
            con.execute("BEGIN")
            permitted(con, actor, branch, write=True)
            book, _ = FixtureVisits._source(con, branch, visit)
            if book["specialist_id"] != actor:
                raise s.Denied("STUDIO_ASSIGNED_SPECIALIST_REQUIRED")
            if book["receipt_sha256"] != booking_sha256 or book["service_id"] != "fixture:haircut":
                raise s.Denied("STUDIO_BOOKING_EVIDENCE_MISMATCH")
            store_key = branch, visit
            if store_key in self._stores:
                raise s.Denied("STUDIO_FIXTURE_SESSION_ALREADY_STARTED")
            revision = self._epochs.get(store_key, 0) + 1
            media_scope = branch[0], "fixture:studio-" + s.digest([branch, visit, booking_sha256, revision])[:24]
            lab = VisualFixtureIntake()
            generation = lab.grant(media_scope, PURPOSES)
            capture = lab.capture(media_scope, generation, "visual")
            media_ticket = lab.begin(media_scope, generation, capture["original_id"])
            preview = lab.finish(media_scope, generation, media_ticket)
            history = SelectiveHistory(lab, media_scope, generation, preview["preview_id"])
            flow = FixtureSessionReview(history)
            answers = next(n["history"] for n in build_graph()["nodes"].values() if "review_receipt" in n)
            consultation = flow.record_consultation(answers)
            history.refine(history.checkpoint(), "left", "raise_red")
            review = flow.prepare(consultation, history.lock(history.checkpoint()))
            report = flow.report(review)
            entry = _Entry(booking_sha256, revision, visit, actor, lab, media_scope, generation, flow, review,
                           report["binding_sha256"])
            records = self._project(branch, entry, report)
            self._stores[store_key] = entry
            self._epochs[store_key] = revision
        return {"scope": "SYNTHETIC_ONLY", "results": records, "execution_authorized": False}

    def withdraw_visual(self, actor, branch, visit):
        self._scope(actor, branch)
        _visit(visit)
        with self._lock, self._calendar._connect() as con:
            con.execute("BEGIN")
            permitted(con, actor, branch, write=True)
            key = branch, visit
            entry = self._stores.get(key)
            if entry is None or entry.specialist != actor:
                raise s.Denied("STUDIO_ASSIGNED_SPECIALIST_REQUIRED")
            entry.lab.revoke(entry.media_scope, entry.generation)
            del self._stores[key]

    def search(self, actor, branch, prefix):
        self._scope(actor, branch)
        if type(prefix) is not str or not _QUERY.fullmatch(prefix):
            raise s.Denied("STUDIO_SEARCH_PREFIX_INVALID")
        with self._lock, self._calendar._connect() as con:
            con.execute("BEGIN")
            permitted(con, actor, branch)
            results = []
            for (scope, visit), entry in self._stores.items():
                if scope != branch or (entry.specialist != actor and MANAGERS.get(actor) != branch):
                    continue
                try:
                    book, _ = FixtureVisits._source(con, branch, visit)
                except s.Denied as exc:
                    if str(exc) == "VISIT_OR_CONSENT_UNAVAILABLE":
                        continue
                    raise
                if book["receipt_sha256"] != entry.appointment_sha256:
                    continue
                try:
                    report = entry.flow.report(entry.review)
                except MediaDenied as exc:
                    if str(exc) in {"CONSENT_REQUIRED", "STALE_CONSENT", "PREVIEW_UNAVAILABLE",
                                    "STALE_SELECTION", "REVIEW_NOT_CURRENT_IN_FIXTURE_SESSION"}:
                        continue
                    raise
                records = self._project(branch, entry, report)
                results.extend(record for record in records if record["id"].startswith(prefix))
        return {"schema": SCHEMA, "scope": "SYNTHETIC_ONLY", "branch": list(branch),
                "results": sorted(results, key=lambda row: row["id"]),
                "persistent": False, "execution_authorized": False}
