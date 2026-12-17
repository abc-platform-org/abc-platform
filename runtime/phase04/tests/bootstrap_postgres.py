"""Run migration against CI-only Postgres. Never use this script with real data."""
import os
from pathlib import Path

import psycopg
from psycopg import sql
from ci_pg_fixture import validate_fixture_env, verify_login_pair

def create_login(con, cfg, *, noinherit=False):
    flags=sql.SQL("NOINHERIT" if noinherit else "INHERIT")
    con.execute(sql.SQL("CREATE ROLE {} LOGIN {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}")
                .format(sql.Identifier(cfg["user"]),flags,sql.Literal(cfg["password"])))

def main():
    credentials=validate_fixture_env(os.environ)
    dsn=os.environ["ABC_TEST_PG_ADMIN_DSN"]
    with psycopg.connect(dsn,autocommit=True) as con:
        db,user,version=con.execute("SELECT current_database(), session_user, current_setting('server_version_num')").fetchone()
        if (db,user)!=("abc_phase04_ci","postgres") or not 160000<=int(version)<170000:
            raise ValueError("fixture database identity or PostgreSQL16 requirement failed")
        methods=con.execute("SELECT auth_method FROM pg_hba_file_rules WHERE type LIKE 'host%'").fetchall()
        if not methods or any(m!=("scram-sha-256",) for m in methods):
            raise ValueError("fixture requires SCRAM on all host authentication rules")
        for suffix in ("DSN","WORKER_DSN","ORCHESTRATOR_DSN","ANSWER_WORKER_DSN","ENG03_DSN","PIPELINE_DSN"):
            create_login(con,credentials[suffix])
        for role in ('abc_app', 'abc_worker', 'abc_orchestrator', 'abc_answer_worker', 'abc_eng03_worker', 'abc_pipeline_worker'):
            r=con.execute("SELECT rolsuper,rolbypassrls,rolcreaterole,rolcreatedb FROM pg_roles WHERE rolname=%s",(role,)).fetchone()
            if any(r):
                raise SystemExit(role+" role is not least-privilege")
        for migration in sorted((Path(__file__).resolve().parents[1]/"migrations").glob("*.sql")):
            con.execute(migration.read_text())
            print("Applied", migration.name)
        # ENG04 receives its own physical, NOINHERIT synthetic reviewer identity;
        # it cannot SET ROLE ENG05 or use ENG05's review broker.
        create_login(con,credentials["ENG04_LOGIN_DSN"],noinherit=True)
        con.execute("GRANT abc_eng04_worker TO abc_eng04_ci_login")
        assert con.execute("""SELECT rolcanlogin,rolsuper,rolbypassrls,rolinherit
            FROM pg_roles WHERE rolname='abc_eng04_ci_login'""").fetchone()==(True,False,False,False)
        assert con.execute("""SELECT pg_has_role('abc_eng04_ci_login',
            'abc_eng05_worker','MEMBER')""").fetchone()==(False,)
        # CI-only dedicated NOINHERIT physical LOGIN; the permission group itself
        # remains NOLOGIN as required by migration 0013. No hosted principal issued.
        create_login(con,credentials["ENG05_LOGIN_DSN"],noinherit=True)
        # Isolation: ENG05 no longer receives the ENG04 legacy pipeline group.
        con.execute("GRANT abc_eng05_worker TO abc_eng05_ci_login")
        flags=con.execute("""SELECT rolcanlogin,rolsuper,rolbypassrls,rolinherit
           FROM pg_roles WHERE rolname='abc_eng05_ci_login'""").fetchone()
        assert flags==(True,False,False,False),flags
        group=con.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname='abc_pipeline_worker'").fetchone()
        assert group==(False,),group
        assert con.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname='abc_eng04_worker'").fetchone()==(False,)
        assert con.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname='abc_eng05_worker'").fetchone()==(False,)
        assert con.execute("""SELECT pg_has_role('abc_eng05_ci_login',
                        'abc_pipeline_worker','MEMBER')""").fetchone()==(False,)
        assert con.execute("""SELECT pg_has_role('abc_eng05_ci_login',
                        'abc_eng05_worker','MEMBER')""").fetchone()==(True,)
        # A second physical identity is deliberately independent of ENG05.
        # No production issuer, service endpoint or managed credential is created.
        create_login(con,credentials["ENG06_LOGIN_DSN"],noinherit=True)
        con.execute("GRANT abc_eng06_review_worker TO abc_eng06_ci_login")
        # 0034: only dedicated physical CI logins may SET ROLE to execute the
        # narrow atomic ingress. Their original session_user is still checked
        # against an operator-owned scoped binding; shared credentials are denied.
        for login in ("abc_eng04_ci_login","abc_eng05_ci_login",
                      "abc_eng06_ci_login"):
            con.execute("GRANT abc_private_ingress_exec TO "+login)

        assert con.execute("""SELECT rolcanlogin,rolsuper,rolbypassrls,rolinherit
          FROM pg_roles WHERE rolname='abc_eng06_ci_login'""").fetchone()==(True,False,False,False)
        assert con.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname='abc_eng06_review_worker'").fetchone()==(False,)
        # Product-only calendar migrations are deliberately outside the frozen managed
        # staging migration sequence. Only this disposable test bootstrap opts in.
        for name in ("0001_appointment_core.sql","0002_branch_calendar_read.sql","0003_booking_choices.sql","0004_client_workspace.sql","0005_client_registration.sql","0006_appointment_consultation.sql","0007_synthetic_consent_lab.sql","0008_canonical_consent_preview.sql","0009_synthetic_original_custody.sql","0010_synthetic_private_preview.sql"):
            calendar=Path(__file__).resolve().parents[1]/"salon_migrations"/name
            con.execute(calendar.read_text(encoding="utf-8"))
            print("Applied isolated product calendar migration", calendar.name)
        for suffix,cfg in credentials.items():
            login=con.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname=%s",(cfg["user"],)).fetchone()
            if suffix in ("ENG03_DSN","PIPELINE_DSN"):
                if login!=(False,):
                    raise ValueError("fixture compatibility worker group unexpectedly permits login")
                continue
            if login!=(True,):
                raise ValueError("fixture expected physical login is absent")
            wrong=credentials["DSN" if suffix=="ADMIN_DSN" else "ADMIN_DSN"]["password"]
            verify_login_pair(cfg,wrong)
        print("PASS: 8 actual physical fixture logins accepted their own credential and rejected a swapped credential; 2 NOLOGIN groups")
    print("PASS: core PostgreSQL migrations and isolated ENG05/ENG06 physical CI logins; permission groups NOLOGIN")


if __name__=="__main__":
    try:
        main()
    except (ValueError,psycopg.Error) as err:
        # SQL error traces can contain the password literal. Report only a
        # sanitized validation reason or SQLSTATE; never emit the SQL text.
        reason=str(err) if isinstance(err,ValueError) else ("PostgreSQL bootstrap SQLSTATE "+str(err.sqlstate or "unknown"))
        raise SystemExit(reason) from None
