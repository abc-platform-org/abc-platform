"""Measure the synthetic local ABC lane; never assert a production SLO or gate."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from http.client import HTTPConnection
import json
import math
from pathlib import Path
import secrets
import sqlite3
import tempfile
import threading
from time import perf_counter_ns

from abc_foundation.auth import mint_test_token
from abc_foundation.http_api import create_http_server
from abc_foundation.store import Store

ENDPOINT = "/v1/consultations"
BODY = {"branch_id": "fixture-branch", "scope": "IN_SALON_SHARED_SCREEN"}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def latency(samples_ns):
    ordered = sorted(samples_ns)
    if not ordered:
        raise ValueError("at least one sample required")
    return {"requests": len(ordered), **{
        f"p{p}_ms": round(ordered[math.ceil(p * len(ordered) / 100) - 1] / 1_000_000, 3)
        for p in (50, 95, 99)
    }}


@contextmanager
def serve(path, secret):
    with create_http_server(Store(path), secret, host="127.0.0.1", port=0) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .05})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join(timeout=5)
            require(not thread.is_alive(), "loopback server did not shut down")


def call(port, method, path, token=None, *, body=None, key=None, version=None):
    headers = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if key is not None:
        headers["Idempotency-Key"] = key
    if version is not None:
        headers["X-Expected-State-Version"] = str(version)
    raw = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        raw = json.dumps(body).encode("utf-8")
    start = perf_counter_ns()
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as client:
        client.request(method, path, body=raw, headers=headers)
        with closing(client.getresponse()) as reply:
            status, result = reply.status, json.loads(reply.read())
    return status, result, perf_counter_ns() - start


def counted_db(path):
    with closing(sqlite3.connect(path)) as con:
        require(con.execute("PRAGMA quick_check").fetchall() == [("ok",)], "SQLite integrity failed")
        require(not con.execute("PRAGMA foreign_key_check").fetchall(), "SQLite foreign key check failed")
        # Read all related versions in a single query; cardinality alone could
        # hide a duplicate or a missing row for one aggregate.
        by_session = con.execute("""
            SELECT s.session_id, s.state, s.state_version,
                (SELECT count(*) FROM state_audit a WHERE a.session_id=s.session_id),
                (SELECT count(*) FROM outbox o WHERE o.aggregate_id=s.session_id),
                (SELECT count(*) FROM outbox o WHERE o.aggregate_id=s.session_id
                  AND o.aggregate_version=0 AND json_extract(o.event_json,'$.event_type')='SESSION_CREATED'),
                (SELECT count(*) FROM state_audit a WHERE a.session_id=s.session_id
                  AND ((a.to_version=0 AND a.from_state IS NULL AND a.to_state='CREATED')
                       OR (a.to_version=1 AND a.from_version=0 AND a.from_state='CREATED' AND a.to_state='PAUSED')))
            FROM sessions s
            """).fetchall()
        counts = {table: con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                  for table in ("sessions", "outbox", "state_audit", "idempotency", "fixture_jobs")}
        return {row[0]: row[1:] for row in by_session}, counts


def run(*, sessions=12, replays=4, workers=4):
    if not (type(sessions) is type(replays) is type(workers) is int
            and 1 <= sessions <= 24 and 2 <= replays <= 8 and 1 <= workers <= 8):
        raise ValueError("fixture load outside bounds")
    secret = secrets.token_hex(32)
    token = mint_test_token(secret, "fixture-stylist", "fixture-salon", ["fixture-branch"])
    other = mint_test_token(secret, "fixture-other", "fixture-other-salon", ["fixture-branch"])
    times = {kind: [] for kind in ("create", "pause", "denied", "read_after_restore", "replay_after_restore")}
    keys = [f"fixture-create-{n:02d}" for n in range(sessions)]
    with tempfile.TemporaryDirectory(prefix="abc-phase04-baseline-") as directory:
        original = Path(directory) / "original.sqlite"
        restored = Path(directory) / "restored.sqlite"
        with serve(original, secret) as port, ThreadPoolExecutor(max_workers=workers) as pool:
            for action in ("create", "pause"):
                seen = {}
                def issue(key):
                    if action == "create":
                        return key, call(port, "POST", ENDPOINT, token, body=BODY, key=key)
                    sid = creates[key]["session_id"]
                    path = f"/_foundation/v0/consultations/{sid}/pause"
                    return key, call(port, "POST", path, token, body={}, key=key+"-pause", version=0)
                for key, (status, body, took) in pool.map(issue, [key for key in keys for _ in range(replays)]):
                    require(status == 200, f"unexpected {action} status")
                    require(body == seen.setdefault(key, body), f"{action} replay differed")
                    times[action].append(took)
                if action == "create":
                    creates = seen
                else:
                    pauses = seen
        ids = {record["session_id"] for record in creates.values()}
        require(len(ids) == sessions, "distinct intent keys did not produce distinct sessions")
        expected_counts = {"sessions": sessions, "outbox": sessions, "state_audit": 2*sessions,
                           "idempotency": 2*sessions, "fixture_jobs": 0}
        expected_rows = {sid: ("PAUSED", 1, 2, 1, 1, 2) for sid in ids}
        require(counted_db(original) == (expected_rows, expected_counts), "pre-restore invariant failed")
        backup_start = perf_counter_ns()
        with closing(sqlite3.connect(original)) as source, closing(sqlite3.connect(restored)) as target:
            source.backup(target)
        copy_ms = round((perf_counter_ns() - backup_start) / 1_000_000, 3)

        with serve(restored, secret) as port:
            for key, paused in pauses.items():
                sid = creates[key]["session_id"]
                path = ENDPOINT + "/" + sid
                status, body, took = call(port, "GET", path, token)
                require(status == 200 and body == paused, "restored checkpoint differs")
                times["read_after_restore"].append(took)
                status, body, took = call(port, "POST", ENDPOINT, token, body=BODY, key=key)
                require(status == 200 and body == creates[key], "restored create receipt differs")
                times["replay_after_restore"].append(took)
                checkpoint_path = f"/_foundation/v0/consultations/{sid}/pause"
                status, body, took = call(port, "POST", checkpoint_path, token, body={},
                                          key=key+"-pause", version=0)
                require(status == 200 and body == paused, "restored pause receipt differs")
                times["replay_after_restore"].append(took)
                status, body, took = call(port, "POST", ENDPOINT, token,
                                          body={**BODY, "service_id": "fixture-different"}, key=key)
                require(status == 409 and body.get("error") == "idempotency_payload_conflict"
                        and set(body) == {"error", "request_id"}, "changed replay was not rejected")
                times["denied"].append(took)
                status, body, took = call(port, "POST", checkpoint_path, other, body={},
                                          key=key+"-pause", version=0)
                require(status == 404 and body.get("error") == "not_found"
                        and set(body) == {"error", "request_id"}, "other tenant replay was not rejected")
                times["denied"].append(took)
                for denied_token, code, error in ((None, 401, "unauthenticated"), (other, 404, "not_found")):
                    status, body, took = call(port, "GET", path, denied_token)
                    require(status == code and body.get("error") == error
                            and set(body) == {"error", "request_id"}, "authorization boundary differed")
                    times["denied"].append(took)
        require(counted_db(restored) == (expected_rows, expected_counts), "post-restore invariant failed")
    return {
        "schema": "abc.phase04-local-performance-restore.v1",
        "scope": "SYNTHETIC_LOOPBACK_SQLITE_ONLY",
        "sessions": sessions, "requests_per_operation_per_intent": replays, "workers": workers,
        "latency": {kind: latency(vals) for kind, vals in times.items()},
        "restore_copy_ms": copy_ms, "restored_row_counts": expected_counts,
        "invariants_verified": True, "managed_slo_verified": False,
        "production_release_approved": False, "phase04_complete": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", type=int, default=12)
    parser.add_argument("--replays", type=int, default=4)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    print(json.dumps(run(sessions=args.sessions, replays=args.replays, workers=args.workers),
                     indent=2, sort_keys=True))
