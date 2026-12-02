"""Read-only reconciliation of reviewed bindings with disposable PG catalogs."""
from pathlib import Path
from urllib.parse import urlsplit
import json
import os
import unittest


REVIEW = Path(__file__).resolve().parents[3] / "governance"
TABLE_PERMISSIONS = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
BRIDGE_TABLES = ["a1_bridge_registry", "a1_bridge_legacy", "a1_bridge_shadow"]
WORKERS = {
    "ENG-04": ("abc_eng04_worker", "abc_eng04_ci_login", "abc.eng04_ci_claim(text,integer)"),
    "ENG-05": ("abc_eng05_worker", "abc_eng05_ci_login", "abc.eng19_claim_synthetic(text,integer)"),
    "ENG-06": ("abc_eng06_review_worker", "abc_eng06_ci_login", "abc.eng06_ci_claim(text,integer)"),
}


def require_disposable_dsn(value):
    dsn = urlsplit(value)
    if (dsn.scheme != "postgresql" or dsn.hostname != "127.0.0.1"
            or dsn.username != "postgres" or not dsn.port
            or dsn.path != "/abc_phase04_ci" or dsn.query or dsn.fragment):
        raise ValueError("expected named disposable PostgreSQL over IPv4 loopback")
    return value


class DisposableDSNTests(unittest.TestCase):
    def test_only_literal_loopback_and_disposable_database_are_accepted(self):
        ok = "postgresql://postgres:fixture@127.0.0.1:5432/abc_phase04_ci"
        self.assertEqual(require_disposable_dsn(ok), ok)
        for bad in (ok.replace("127.0.0.1", "db.example.invalid"), ok.replace("abc_phase04_ci", "postgres"),
                    ok + "?service=override", ok.replace(":5432", "")):
            with self.subTest(dsn=bad), self.assertRaises(ValueError):
                require_disposable_dsn(bad)


class A1CatalogBindingAcceptance(unittest.TestCase):
    def setUp(self):
        dsn = os.getenv("ABC_TEST_PG_ADMIN_DSN")
        if os.getenv("ABC_ENV") != "LOCAL_INTEGRATION_ONLY" or not dsn:
            if os.getenv("ABC_A1_REQUIRE_PG") == "1":
                self.fail("required disposable PostgreSQL not configured")
            self.skipTest("disposable PostgreSQL only")
        import psycopg

        self.con = psycopg.connect(require_disposable_dsn(dsn), hostaddr="127.0.0.1",
                                   options="-c default_transaction_read_only=on")
        self.addCleanup(self.con.close)
        self.assertEqual(self.con.execute("SHOW transaction_read_only").fetchone(), ("on",))
        self.assertEqual(self.con.execute("SELECT current_database()").fetchone(), ("abc_phase04_ci",))
        self.review = json.loads((REVIEW / "abc_engine_handoff_ownership.v0.review.json").read_text())

    def test_reviewed_tables_are_present_with_expected_rls_and_no_direct_legacy_grants(self):
        bindings = self.review["physical_bindings"]
        names = [obj.removeprefix("abc.") for row in bindings for obj in row["objects"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(names), 10)
        rows = self.con.execute(
            """SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity
                 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                 WHERE n.nspname='abc' AND c.relkind IN ('r','p') AND c.relname=ANY(%s)""", (names,)
        ).fetchall()
        actual = {name: (rls, force) for name, rls, force in rows}
        self.assertEqual(set(actual), set(names))
        for name in names:
            with self.subTest(table=name):
                flags = (False, False) if name == "eng19_review_edges" else (True, True)
                self.assertEqual(actual[name], flags)
        for table in ("eng19_review_edges", "eng19_review_inbox"):
            for role in ("abc_app", "abc_worker", *(w[0] for w in WORKERS.values())):
                self.assert_no_direct_access(role, table)

    def assert_no_direct_access(self, role, table):
        grants = self.con.execute(
            """SELECT privilege FROM unnest(%s::text[]) AS privilege
               WHERE has_table_privilege(%s, %s, privilege) ORDER BY privilege""",
            (list(TABLE_PERMISSIONS), role, f"abc.{table}"),
        ).fetchall()
        self.assertFalse(grants, (role, table, grants))

    def test_claim_authority_matches_the_physical_role_not_legacy_number(self):
        for engine, (group, login, claim) in WORKERS.items():
            with self.subTest(engine=engine):
                row = next(x for x in self.review["physical_bindings"] if x["owner"] == engine)
                self.assertEqual(row["roles"], [group])
                flags = self.con.execute(
                    """SELECT rolname,rolcanlogin,rolsuper,rolbypassrls,rolinherit
                       FROM pg_roles WHERE rolname IN (%s,%s)""", (group, login)
                ).fetchall()
                by_role = {name: (login, superuser, bypass, inherit) for name, login, superuser, bypass, inherit in flags}
                self.assertEqual(by_role[login], (True, False, False, False))
                self.assertEqual(by_role[group][:3], (False, False, False))
                for other_engine, (other_group, other_login, _) in WORKERS.items():
                    expected = other_engine == engine
                    self.assertEqual(self.con.execute(
                        "SELECT pg_has_role(%s,%s,'MEMBER'), has_function_privilege(%s,%s,'EXECUTE')",
                        (other_login, group, other_group, claim),
                    ).fetchone(), (expected, expected), (engine, other_engine))
                for table in row["objects"]:
                    self.assert_no_direct_access(group, table.removeprefix("abc."))

    def test_six_adapter_rows_and_review_transport_stay_non_executable(self):
        registry = json.loads((REVIEW / "abc_v2_to_19_adapters.v0.review.json").read_text())
        expected = sorted((row["adapter_id"], registry["source_protocol"], registry["target_protocol"], False, False)
                          for row in registry["adapters"])
        self.assertEqual(self.con.execute(
            """SELECT adapter_id,source_protocol,target_protocol,enabled,customer_release_approved
               FROM abc.a1_bridge_registry ORDER BY adapter_id"""
        ).fetchall(), expected)
        self.assertEqual(len(expected), 6)
        for table in BRIDGE_TABLES:
            for role in ("abc_app", *(w[0] for w in WORKERS.values())):
                self.assert_no_direct_access(role, table)
        transport = next(row for row in self.review["physical_bindings"]
                         if row.get("legacy_queue_namespace") == "eng19_review")
        self.assertIsNone(transport["owner"])
        self.assertEqual(transport["ingress"], "LOCAL_REVIEW_ONLY")
        self.assertFalse(self.review["live_dispatch_enabled"])
        self.assertFalse(self.review["eng07_boundary"]["runtime_dispatch_authorized"])
