"""Strict #134 isolated review-only PG16 checkpoint fixture.

Clone only the already disposable Foundation database in its loopback instance;
never mutate its triggers. Drop only a database created by this invocation.
No deployment, real data, or authority change.
"""
from pathlib import Path
import os
import subprocess
import sys

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime/phase04"
sys.path.insert(0, str(RUNTIME / "tests"))
from ci_pg_fixture import validate_fixture_env, ROLE_BY_DSN, require_server_loopback

BASE = "abc_phase04_ci"
CLONE = "abc_phase04_resume_ci"


def run():
    values = validate_fixture_env(os.environ)
    if any(cfg["host"] != "127.0.0.1" for cfg in values.values()):
        raise ValueError("resume SQL fixture requires explicit IPv4 loopback")
    admin = values["ADMIN_DSN"]
    require_server_loopback(os.environ)
    with psycopg.connect(**admin, connect_timeout=4) as con:
        identity = con.execute(
            "SELECT current_database(),session_user,current_setting('server_version_num')"
        ).fetchone()
        if identity[:2] != (BASE, "postgres") or not 160000 <= int(identity[2]) < 170000:
            raise ValueError("requires exact disposable PG16 base identity")
        methods = con.execute("SELECT auth_method FROM pg_hba_file_rules WHERE type LIKE 'host%'").fetchall()
        if not methods or any(x != ("scram-sha-256",) for x in methods):
            raise ValueError("fixture requires SCRAM host authentication")
    with psycopg.connect(**dict(admin, dbname="postgres"), autocommit=True, connect_timeout=4) as con:
        if con.execute("SELECT 1 FROM pg_database WHERE datname=%s", (CLONE,)).fetchone():
            raise ValueError("resume fixture database already exists; no mutation permitted")
        # Clone from the existing synthetic fixture; the ALTER TRIGGER in fixture.sql
        # is forbidden on BASE and the original SQL checks the clone name too.
        con.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(sql.Identifier(CLONE), sql.Identifier(BASE)))
        try:
            child = dict(os.environ)
            child["PYTHONPATH"] = os.pathsep.join(
                [str(RUNTIME)] + ([child["PYTHONPATH"]] if child.get("PYTHONPATH") else [])
            )
            for suffix in ROLE_BY_DSN:
                child["ABC_TEST_PG_" + suffix] = make_conninfo(**dict(values[suffix], dbname=CLONE))
            proc = subprocess.run(
                [sys.executable, str(RUNTIME / "experiments/consent_resume/run_acceptance.py")],
                cwd=RUNTIME, env=child, timeout=150, capture_output=True, text=True,
            )
            out = (proc.stdout or "") + (proc.stderr or "")
            # Never emit scoped credentials even in failure output.
            for cfg in values.values():
                out = out.replace(cfg["password"], "***")
            print(out, end="")
            if proc.returncode != 0:
                raise ValueError("isolated resume acceptance failed")
        finally:
            # No FORCE; a lingering session is a cleanup failure, not a reason to
            # terminate arbitrary connections or silently declare a pass.
            con.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(CLONE)))
    print("PASS: isolated #134 resume suite and clone cleanup; base fixture unchanged")


if __name__ == "__main__":
    try:
        run()
    except (ValueError, psycopg.Error, OSError, subprocess.SubprocessError):
        raise SystemExit("isolated #134 resume replay failed; inspect sanitized receipts") from None
