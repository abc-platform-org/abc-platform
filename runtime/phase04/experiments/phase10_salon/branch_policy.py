"""Audit-backed branch configuration for the synthetic Salon OS."""
import json
import re

from . import scheduling as s


SCHEMA = "abc.phase10.branch-policy.v1"
ADMINS = {
    s.TEHRAN: "fixture:central-admin", s.NORTH: "fixture:north-admin",
    s.OTHER: "fixture:east-admin",
}
PRINCIPALS = {
    s.TEHRAN: frozenset(("fixture:desk", "fixture:observer", "fixture:cashier", "fixture:manager",
                         "fixture:s1", "fixture:s2", "fixture:s3", "fixture:trainee")),
    s.NORTH: frozenset(("fixture:north-desk", "fixture:north-cashier", "fixture:north-s1")),
    s.OTHER: frozenset(("fixture:other-desk", "fixture:other-cashier", "fixture:other-manager", "fixture:s5")),
}
SEARCH_PREFIX = re.compile(r"(?:fixture:[a-z0-9-]{1,40}|fx-appt-[0-9a-f]{4,32})\Z")


def _branch(branch):
    if (type(branch) is not tuple or len(branch) != 2 or
            any(type(x) is not str for x in branch) or branch not in ADMINS):
        raise s.Denied("BRANCH_SCOPE_DENIED")


def _fixture_id(value):
    if type(value) is not str or not s.REQUEST.fullmatch(value):
        raise s.Denied("BRANCH_FIXTURE_ID_REQUIRED")
    return value


def _validate(con, branch, key, value):
    if key[0] == "ACCESS" and len(key) == 2:
        if key[1] not in PRINCIPALS[branch] or value not in ("ACTIVE", "READ_ONLY", "SUSPENDED"):
            raise s.Denied("BRANCH_ROLE_INVALID")
    elif key[0] == "SERVICE" and len(key) == 2:
        if type(value) is not bool or not con.execute(
            "SELECT 1 FROM services WHERE tenant=? AND branch=? AND service=?", (*branch, key[1])
        ).fetchone():
            raise s.Denied("BRANCH_SERVICE_INVALID")
    elif key[0] == "SHIFT" and len(key) == 3:
        if (type(value) is not list or len(value) != 2
                or any(type(v) is not int or v % 15 for v in value)
                or not 0 <= value[0] < value[1] <= 1440
                or not con.execute(
                    "SELECT 1 FROM staff WHERE tenant=? AND branch=? AND worker=? AND service=?",
                    (*branch, *key[1:])
                ).fetchone()):
            raise s.Denied("BRANCH_SHIFT_INVALID")
    else:
        raise s.Denied("BRANCH_SETTING_INVALID")


def _payload(branch, revision, previous, request, key, value):
    return {
        "schema": SCHEMA, "scope": "SYNTHETIC_ONLY", "branch": list(branch),
        "revision": revision, "previous_sha256": previous, "request": request, "actor": ADMINS[branch],
        "key": list(key), "value": value,
    }


def _seal(obj):
    return obj | {"receipt_sha256": s.digest(obj)}


def snapshot(con, branch):
    _branch(branch)
    values, history = {}, {}
    tip = s.digest({"schema": SCHEMA, "branch": list(branch)})
    for row in con.execute(
        "SELECT revision,request,payload FROM fixture_branch_policy_events "
        "WHERE tenant=? AND branch=? ORDER BY revision", branch
    ):
        try:
            rev, request = len(history) + 1, _fixture_id(row["request"])
            event = json.loads(row["payload"])
            key, value = tuple(event["key"]), event["value"]
            _validate(con, branch, key, value)
            expected = _seal(_payload(branch, rev, tip, request, key, value))
            if row["revision"] != rev or row["payload"] != s.encode(expected):
                raise s.Denied("BRANCH_POLICY_INVALID")
            values[key], history[request], tip = value, expected, expected["receipt_sha256"]
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            raise s.Denied("BRANCH_POLICY_INVALID") from exc
    return values, history, tip


def permitted(con, actor, branch, *, write=False):
    modes, _, _ = snapshot(con, branch)
    mode = modes.get(("ACCESS", actor), "ACTIVE")
    if mode == "SUSPENDED" or (write and mode == "READ_ONLY"):
        raise s.Denied("BRANCH_ACCESS_RESTRICTED")


def enabled(con, branch, service):
    modes, _, _ = snapshot(con, branch)
    if not modes.get(("SERVICE", service), True):
        raise s.Denied("BRANCH_SERVICE_DISABLED")


def allowed_slot(con, branch, worker, service, staff):
    modes, _, _ = snapshot(con, branch)
    if not modes.get(("SERVICE", service), True):
        raise s.Denied("BRANCH_SERVICE_DISABLED")
    if modes.get(("ACCESS", worker), "ACTIVE") != "ACTIVE":
        raise s.Denied("BRANCH_STAFF_UNAVAILABLE")
    return modes.get(("SHIFT", worker, service), (staff["starts"], staff["ends"]))


class FixtureBranch:
    def __init__(self, calendar):
        if type(calendar) is not s.FixtureCalendar:
            raise s.Denied("FIXTURE_CALENDAR_REQUIRED")
        self._calendar = calendar

    @staticmethod
    def _admin(actor, branch):
        _branch(branch)
        if actor != ADMINS[branch]:
            raise s.Denied("BRANCH_ADMIN_REQUIRED")

    def change_access(self, actor, branch, request, revision, member, mode):
        return self._change(actor, branch, request, revision, ("ACCESS", _fixture_id(member)), mode)

    def set_service(self, actor, branch, request, revision, service, available):
        return self._change(actor, branch, request, revision, ("SERVICE", _fixture_id(service)), available)

    def set_shift(self, actor, branch, request, revision, worker, service, start, end):
        return self._change(actor, branch, request, revision,
                            ("SHIFT", _fixture_id(worker), _fixture_id(service)), [start, end])

    def _change(self, actor, branch, request, revision, key, value):
        self._admin(actor, branch)
        _fixture_id(request)
        if type(revision) is not int or revision < 0:
            raise s.Denied("BRANCH_REVISION_REQUIRED")
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            _validate(con, branch, key, value)
            _, history, tip = snapshot(con, branch)
            prior = history.get(request)
            if prior:
                if (prior["revision"], prior["key"], s.encode(prior["value"])) != (
                    revision + 1, list(key), s.encode(value)
                ):
                    raise s.Denied("BRANCH_CHANGE_CONFLICT")
                receipt = prior
            else:
                if revision != len(history):
                    raise s.Denied("BRANCH_REVISION_STALE")
                receipt = _seal(_payload(branch, revision + 1, tip, request, key, value))
                con.execute("INSERT INTO fixture_branch_policy_events VALUES(?,?,?,?,?)",
                            (*branch, revision + 1, request, s.encode(receipt)))
            con.commit()
        return receipt

    def audit(self, actor, branch):
        self._admin(actor, branch)
        with self._calendar._connect() as con:
            _, history, _ = snapshot(con, branch)
        return list(history.values())

    def search(self, actor, branch, prefix):
        _branch(branch)
        if (type(actor) is not str or actor not in PRINCIPALS[branch] | {ADMINS[branch]}):
            raise s.Denied("BRANCH_SCOPE_DENIED")
        if type(prefix) is not str or not SEARCH_PREFIX.fullmatch(prefix):
            raise s.Denied("BRANCH_SEARCH_PREFIX_INVALID")
        with self._calendar._connect() as con:
            con.execute("BEGIN")
            permitted(con, actor, branch)
            values, history, tip = snapshot(con, branch)
            results = []
            for kind, query in (
                ("SERVICE", "SELECT service FROM services WHERE tenant=? AND branch=? AND service LIKE ?"),
                ("STAFF", "SELECT DISTINCT worker FROM staff WHERE tenant=? AND branch=? AND worker LIKE ?"),
                ("CLIENT", "SELECT client FROM clients WHERE tenant=? AND branch=? AND consent=1 AND client LIKE ?"),
                ("APPOINTMENT", "SELECT a.id FROM appointments a JOIN clients c ON "
                 "(c.tenant,c.branch,c.client)=(a.tenant,a.branch,a.client) "
                 "WHERE a.tenant=? AND a.branch=? AND c.consent=1 AND a.state='FIXTURE_CONFIRMED' AND a.id LIKE ?"),
            ):
                if kind in {"CLIENT", "APPOINTMENT"} and not (
                    actor == ADMINS[branch] or s.ACTORS.get(actor) == (branch, True)
                ):
                    continue
                for row in con.execute(query, (*branch, prefix + "%")):
                    item = {"kind": kind, "id": row[0]}
                    if kind == "SERVICE":
                        item["available"] = values.get(("SERVICE", row[0]), True)
                    if kind == "STAFF" and values.get(("ACCESS", row[0]), "ACTIVE") == "SUSPENDED":
                        continue
                    results.append(item)
            con.commit()
        return {
            "scope": "SYNTHETIC_ONLY", "branch": list(branch), "policy_revision": len(history),
            "policy_sha256": tip, "results": sorted(results, key=lambda r: (r["kind"], r["id"])),
            "unavailable_search_types": ["LOOK", "SESSION"], "live": False,
        }
