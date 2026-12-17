"""Manual, audited re-drive experiment for isolated PostgreSQL test fixtures.

Not installed by production migrations, not an API, and not a worker privilege.
"""
import os
from pathlib import Path
import uuid

import psycopg

from ci_pg_fixture import require_local_dsns


TABLE = """
CREATE TABLE abc.issue82_ci_redrive (
    upstream_handoff uuid PRIMARY KEY REFERENCES abc.eng06_ci_jobs(upstream_handoff),
    request_id uuid UNIQUE NOT NULL,
    operator_login name NOT NULL CHECK (operator_login='postgres'),
    session_id uuid NOT NULL,
    correlation_id uuid NOT NULL,
    tenant_id text NOT NULL,
    branch_id text NOT NULL,
    state_version integer NOT NULL,
    previous_attempts integer NOT NULL CHECK (previous_attempts=3),
    previous_failure text NOT NULL CHECK (previous_failure='CI_LEASE_EXHAUSTED'),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
)
"""


def _require_fixture_admin(admin):
    require_local_dsns()
    # Validate every env DSN before performing an exact string capability
    # check. Never compare a raw DSN to a parsed dictionary.
    if admin != os.environ["ABC_TEST_PG_ADMIN_DSN"]:
        raise ValueError("test administrator connection is required")


def install_fixture(admin):
    _require_fixture_admin(admin)
    with psycopg.connect(admin, connect_timeout=4) as con:
        con.execute(TABLE)
        con.execute("REVOKE ALL ON abc.issue82_ci_redrive FROM PUBLIC")


def remove_fixture(admin):
    _require_fixture_admin(admin)
    with psycopg.connect(admin, connect_timeout=4) as con:
        con.execute("DROP TABLE abc.issue82_ci_redrive")


def redrive(admin, *, request_id, handoff, session, correlation, tenant, branch, version):
    _require_fixture_admin(admin)
    sql = (Path(__file__).parent / "issue82_redrive_fixture.sql").read_text(encoding="utf-8")
    with psycopg.connect(admin, connect_timeout=4) as con:
        con.execute("SET LOCAL lock_timeout = '4s'")
        return con.execute(sql, {
            "request": uuid.UUID(str(request_id)),
            "handoff": uuid.UUID(str(handoff)), "session": uuid.UUID(str(session)),
            "correlation": uuid.UUID(str(correlation)),
            "tenant": tenant, "branch": branch, "version": version,
        }).fetchone() is not None
