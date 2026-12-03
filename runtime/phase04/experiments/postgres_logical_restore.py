"""Run ABC logical backup/restore in two databases on one disposable PG instance."""
import json
import hashlib
import os
from pathlib import Path
import subprocess
import socket
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import psycopg
from psycopg.conninfo import make_conninfo
import pgserver

def main():
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path.insert(0, str(root / "tests"))
    from test_phase04_public_entry_recovery import PublicEntryRecovery, ENDPOINT

    pgbin = Path(pgserver.__file__).parent / "pginstall/bin"

    with TemporaryDirectory(prefix="abc-pg-") as directory:
        p = Path(directory)
        cluster = p / "cluster"
        subprocess.run([pgbin / "initdb", "-D", cluster, "--username=postgres", "--auth=trust"],
                       check=True, timeout=25)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        subprocess.run([pgbin / "pg_ctl", "-D", cluster, "-l", p/"postgres.log", "-w", "-t", "12",
                       "-o", f"-h 127.0.0.1 -p {port} -k ''", "start"], check=True, timeout=20)
        def uri(database):
            return f"postgresql://postgres@127.0.0.1:{port}/{database}"
        try:
            control = uri("postgres")
            with psycopg.connect(control, autocommit=True) as conn:
                version = conn.execute("SHOW server_version").fetchone()[0]
                conn.execute("CREATE DATABASE abc_source")
                conn.execute("CREATE DATABASE abc_restore")
            source = uri("abc_source")
            restored = uri("abc_restore")
            os.environ.update(
                ABC_ENV="LOCAL_INTEGRATION_ONLY",
                PYTHONPATH=str(root),
                ABC_TEST_PG_ADMIN_DSN=source,
                ABC_TEST_PG_DSN=make_conninfo(source, user="abc_app"),
                ABC_TEST_PG_WORKER_DSN=make_conninfo(source, user="abc_worker"),
            )
            subprocess.run([sys.executable, str(root / "tests/bootstrap_postgres.py")],
                           check=True, timeout=45)
            case = PublicEntryRecovery()
            case.setUp()
            intent = "phase04-disposable-backup"
            body = {"scope":"IN_SALON_SHARED_SCREEN", "branch_id":case.branch}
            with case.serve() as api:
                status, created = case.call(api, ENDPOINT, case.subject, body=body, intent=intent)
                case.assertEqual(status, 200)
                sid = created["session_id"]
                path = ENDPOINT + "/" + sid
                checkpoint = "/_foundation/v0/consultations/" + sid + "/pause"
                status, paused = case.call(api, checkpoint, case.subject, body={}, intent=intent+"-pause", version=0)
                case.assertEqual((status, paused["state"], paused["state_version"]), (200, "PAUSED", 1))
            backup = p / "archive.dump"
            t = perf_counter_ns()
            subprocess.run([pgbin / "pg_dump", "--no-password", "--format=custom", "--file", backup, "--dbname", source], check=True, timeout=45)
            dump_ms = round((perf_counter_ns() - t)/1_000_000, 3)
            t = perf_counter_ns()
            subprocess.run([pgbin / "pg_restore", "--exit-on-error", "--single-transaction", "--no-password", "--dbname", restored, backup], check=True, timeout=45)
            restore_ms = round((perf_counter_ns() - t)/1_000_000, 3)
            case.app = make_conninfo(restored, user="abc_app")
            with case.serve() as api:
                case.assertEqual(case.call(api, path, case.subject), (200, paused))
                case.assertEqual(case.call(api, ENDPOINT, case.subject, body=body, intent=intent), (200, created))
                case.assertEqual(case.call(api, checkpoint, case.subject, body={}, intent=intent+"-pause", version=0), (200, paused))
                case.assertEqual(case.call(api, path, None)[0], 401)
                case.assertEqual(case.call(api, path, case.other)[0], 404)
                case.assertEqual(case.call(api, checkpoint, case.other, body={}, intent=intent+"-pause", version=0)[0], 404)
            sql = {
                "sessions":"SELECT count(*) FROM abc.sessions",
                "outbox":"SELECT count(*) FROM abc.outbox",
                "audit":"SELECT count(*) FROM abc.state_audit",
                "idempotency":"SELECT count(*) FROM abc.idempotency",
            }
            def counts(dsn):
                with psycopg.connect(dsn, connect_timeout=4) as conn:
                    return {key: conn.execute(query).fetchone()[0] for key, query in sql.items()}
            one, two = counts(source), counts(restored)
            case.assertEqual(one, two)
            case.assertEqual(two, {"sessions":1,"outbox":1,"audit":1,"idempotency":2})
            with psycopg.connect(restored, connect_timeout=4) as conn:
                case.assertEqual(conn.execute("SELECT to_state,to_version FROM abc.state_audit").fetchone(),
                                 ("PAUSED", 1))
            print("PG_WITNESS", json.dumps({
                "postgresql":version,"dump_bytes":backup.stat().st_size,
                "dump_sha256":hashlib.sha256(backup.read_bytes()).hexdigest(),
                "dump_ms":dump_ms,"restore_ms":restore_ms,"equal_row_counts":two,
                "restored_http_assertions":6,"loopback_tcp_only":True,
                "pitr_verified":False,"managed_environment_verified":False,
                "production_release_approved":False,
            }, sort_keys=True))
            subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_a1_six_adapter_shadow.py",
                            "tests/test_a2_adr003_004_pg_roles.py"], check=True, timeout=35)
        finally:
            subprocess.run([pgbin / "pg_ctl", "-D", cluster, "-m", "immediate", "-w", "stop"],
                           check=True, timeout=15)


if __name__ == "__main__":
    main()
