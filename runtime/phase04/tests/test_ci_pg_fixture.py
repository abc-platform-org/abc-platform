"""Adversarial CI fixture tests. No real secrets, remote DB or external resources."""
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github/workflows"
from psycopg.conninfo import conninfo_to_dict

def fixture_module():
    path = Path(__file__).with_name("ci_pg_fixture.py")
    spec = importlib.util.spec_from_file_location("ci_pg_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class SourceCredentialTests(unittest.TestCase):
    def test_no_literal_database_credentials_in_workflows(self):
        offenders = []
        for f in WORKFLOWS.glob("*.yml"):
            raw = f.read_text()
            if (re.search(r"postgres(?:ql)?://[^\s/:]+:[^\s@]+@", raw)
                    or re.search(r"(?m)^\s*POSTGRES_PASSWORD:\s*(?!\$\{\{)[^\n]+", raw)):
                offenders.append(f.name)
        self.assertEqual(offenders, [], "workflow literal credentials found (paths only)")

    def test_every_bootstrap_job_has_owned_start_cleanup_and_artifact_admission(self):
        import yaml
        migrated=0
        for path in sorted(WORKFLOWS.glob("*.yml")):
            jobs=yaml.safe_load(path.read_text()).get("jobs",{})
            for name,job in jobs.items():
                steps=job.get("steps",[])
                bootstrap=[i for i,step in enumerate(steps) if "bootstrap_postgres.py" in step.get("run","")]
                if not bootstrap:
                    continue
                migrated+=1
                with self.subTest(workflow=path.name,job=name):
                    starts=[i for i,step in enumerate(steps) if "ci_pg_fixture.py start" in step.get("run","")]
                    self.assertEqual(len(starts),1)
                    self.assertLess(starts[0],bootstrap[0])
                    self.assertFalse(job.get("services"))
                    self.assertTrue("ci_pg_fixture.py stop" in steps[-1].get("run",""))
                    self.assertIn("always()",steps[-1].get("if",""))
                    for i,step in enumerate(steps):
                        if "actions/upload-artifact@" not in step.get("uses",""):
                            continue
                        previous=steps[i-1]
                        self.assertIn("ci_pg_fixture.py audit-artifacts",previous.get("run",""))
                        self.assertIn(f"steps.{previous['id']}.outcome == 'success'",step.get("if",""))
        self.assertEqual(migrated,9,"nine fixture jobs in eight workflows, check changes intentionally")

    def test_foundation_pins_owner_pqe_and_requires_strict_replay(self):
        import yaml
        job=yaml.safe_load((WORKFLOWS/"phase04-foundation.yml").read_text())["jobs"]["foundation"]
        refs=[s["with"]["ref"] for s in job["steps"] if s.get("with",{}).get("repository")=="hypermindedd/Project-quallity-engine"]
        self.assertEqual(refs,["b6065ee7c613a3f3f4d67311718cdf14a9dd85ad"])
        strict=[s for s in job["steps"] if "scripts/run_pqe_issue82.py" in s.get("run","")]
        self.assertEqual(len(strict),1)
        self.assertNotIn("continue-on-error",strict[0])

    def test_strict_suite_imports_all_twelve_with_owner_only_pythonpath(self):
        # Actions executes a script from tests/ with PYTHONPATH pointing
        # to the owner PQE checkout, without the ABC runtime directory.
        runtime = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            script = r"""
import importlib, os, runpy, subprocess, sys, unittest
from pathlib import Path
runner = Path(sys.argv[1])
sys.path[0] = str(runner.parent)
namespace = runpy.run_path(str(runner), run_name="strict_inventory_probe")
loader = unittest.TestLoader()
suite = loader.loadTestsFromNames(namespace["TEST_MODULES"])
assert not loader.errors, loader.errors
assert suite.countTestCases() == 12, suite.countTestCases()
assert Path(importlib.import_module("abc_foundation").__file__).resolve().parent == runner.parent.parent / "abc_foundation"
assert str(Path(sys.argv[2])) in os.environ["PYTHONPATH"].split(os.pathsep)
subprocess.run([sys.executable, "-c", "import abc_foundation"], cwd=sys.argv[2], check=True)
print("Twelve test identities resolved; fresh child imports ABC. No DB cases executed.")
"""
            env = dict(os.environ, PYTHONPATH=temp)
            command = [sys.executable, "-c", script, str(runtime / "tests/run_issue82_local.py"), temp]
            result = subprocess.run(command, cwd=runtime, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Twelve test identities resolved", result.stdout)

    def test_bootstrap_no_literal_login_password(self):
        raw = Path(__file__).with_name("bootstrap_postgres.py").read_text()
        self.assertFalse(bool(re.search(r"(?i)\bPASSWORD[ \t]+['\"][^'\"\r\n]+['\"]", raw)),
                          "bootstrap contains literal role password; do not print source")

    def test_literal_sql_password_detector_selectivity(self):
        detector=r"(?i)\bPASSWORD[ \t]+['\"][^'\"\r\n]+['\"]"
        sample="CREATE ROLE demo PASSWORD '"+secrets.token_urlsafe(32)+"'"
        self.assertTrue(bool(re.search(detector,sample)))
        self.assertFalse(bool(re.search(detector,'cfg["password"]')))
        self.assertFalse(bool(re.search(detector,"PASSWORD {}")))

    def test_no_literal_admin_password_replacement_in_migrator_probe(self):
        raw = Path(__file__).with_name("verify_staging_migration_ci.py").read_text()
        self.assertNotIn("ADMIN.replace(", raw)

class DisposableFixtureTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture_module()
        self.env = self.f.generate_fixture_env()

    def test_ten_roles_have_distinct_high_entropy_values(self):
        values = self.f.validate_fixture_env(self.env)
        self.assertEqual(len(values), 10)
        self.assertEqual(len({v["password"] for v in values.values()}), 10)
        self.assertTrue(all(len(v["password"]) >= 32 for v in values.values()))
        self.assertNotEqual(self.env, self.f.generate_fixture_env())

    def test_redrive_guard_accepts_only_exact_validated_fixture_admin(self):
        import issue82_redrive_fixture as operator
        with patch.dict(os.environ, self.env, clear=True):
            admin = self.env["ABC_TEST_PG_ADMIN_DSN"]
            try:
                operator._require_fixture_admin(admin)
            except ValueError:
                self.fail("validated exact fixture administrator was incorrectly denied")
            for bad in (self.env["ABC_TEST_PG_DSN"], admin.replace("127.0.0.1", "example.invalid"), ""):
                with self.assertRaises(ValueError):
                    operator._require_fixture_admin(bad)
        invalid = dict(self.env, ABC_TEST_PG_DSN="")
        with patch.dict(os.environ, invalid, clear=True), self.assertRaises(SystemExit):
            operator._require_fixture_admin(self.env["ABC_TEST_PG_ADMIN_DSN"])

    def test_reject_non_loopback_endpoint_before_connect(self):
        self.env["ABC_TEST_PG_ADMIN_DSN"] = self.env["ABC_TEST_PG_ADMIN_DSN"].replace("127.0.0.1", "example.invalid")
        with self.assertRaisesRegex(ValueError, "fixture"):
            self.f.validate_fixture_env(self.env)

    def test_reject_hostaddr_and_options_and_service_overrides(self):
        base = self.env["ABC_TEST_PG_ADMIN_DSN"]
        for query in ("?hostaddr=192.0.2.1", "?options=-csearch_path%3Dfoo", "?service=unexpected"):
            with self.subTest(query=query):
                env = dict(self.env, ABC_TEST_PG_ADMIN_DSN=base+query)
                with self.assertRaisesRegex(ValueError, "fixture"):
                    self.f.validate_fixture_env(env)
        for key in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "PGPASSWORD"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "fixture"):
                self.f.validate_fixture_env(dict(self.env, **{key: "test-override"}))

    def test_reject_wrong_database_role_port_missing_and_shared_values(self):
        for change in (
            {"ABC_TEST_PG_ADMIN_DSN":self.env["ABC_TEST_PG_ADMIN_DSN"].replace("/abc_phase04_ci","/other")},
            {"ABC_TEST_PG_ADMIN_DSN":self.env["ABC_TEST_PG_ADMIN_DSN"].replace("postgres:", "other:")},
            {"ABC_TEST_PG_DSN":self.env["ABC_TEST_PG_DSN"].replace(":5432/", ":5433/")},
            {"ABC_TEST_PG_DSN":""},
            {"ABC_ENV":"STAGING_MIGRATION_PRIVATE"},
        ):
            with self.subTest(keys=list(change)), self.assertRaisesRegex(ValueError, "fixture"):
                self.f.validate_fixture_env(dict(self.env, **change))
        values=self.f.validate_fixture_env(self.env)
        shared=values["ADMIN_DSN"]["password"]
        app=values["DSN"]["password"]
        with self.assertRaisesRegex(ValueError, "fixture"):
            self.f.validate_fixture_env(dict(self.env, ABC_TEST_PG_DSN=self.env["ABC_TEST_PG_DSN"].replace(app,shared)))

    def test_mask_before_writing_and_never_emit_unmasked_values(self):
        with tempfile.TemporaryDirectory() as temp:
            target=Path(temp)/"envfile"
            target.touch(mode=0o600)
            calls=[]
            def mask(value):
                self.assertEqual(target.read_text(), "")
                calls.append(value)
            self.f.export_fixture_env(self.env,target,mask)
            written=target.read_text()
            for key,val in self.env.items():
                self.assertIn(f"{key}={val}\n",written)
                if key.startswith("ABC_TEST_PG_"):
                    self.assertIn(val,calls)
                    self.assertIn(conninfo_to_dict(val)["password"],calls)
            self.assertEqual(len(calls),20)

    def test_live_login_probe_rejects_success_with_swapped_password(self):
        parsed=self.f.validate_fixture_env(self.env)
        role=parsed["DSN"]
        class Conn:
            def __enter__(self): return self
            def __exit__(self,*_): pass
            def execute(self, _): return self
            def fetchone(self): return (role["user"], "abc_phase04_ci")
        def connect(**_): return Conn()
        with self.assertRaisesRegex(ValueError,"swapped credential accepted"):
            self.f.verify_login_pair(role,parsed["ADMIN_DSN"]["password"],connect)

    def test_login_probe_unrelated_network_error_cannot_satisfy_denial(self):
        import psycopg
        parsed=self.f.validate_fixture_env(self.env)
        role=parsed["DSN"]
        class Conn:
            def __enter__(self): return self
            def __exit__(self,*_): pass
            def execute(self, _): return self
            def fetchone(self): return (role["user"], "abc_phase04_ci")
        def connect(**kwargs):
            if kwargs["password"]!=role["password"]:
                raise psycopg.OperationalError("connection refused")
            return Conn()
        with self.assertRaisesRegex(ValueError,"not an authentication denial"):
            self.f.verify_login_pair(role,parsed["ADMIN_DSN"]["password"],connect)

    def test_artifact_gate_rejects_raw_role_passwords_and_full_dsns_without_printing_them(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            output=root/"evidence"
            output.mkdir()
            log=output/"result.log"
            log.write_text("safe synthetic result")
            self.assertEqual(self.f.audit_artifacts(self.env,root,["evidence"]),1)
            ds=self.env["ABC_TEST_PG_DSN"]
            for sensitive in (conninfo_to_dict(ds)["password"],ds):
                log.write_text("failure diagnostic "+sensitive)
                with self.assertRaisesRegex(ValueError,"artifact sensitive"):
                    self.f.audit_artifacts(self.env,root,["evidence"])
            log.write_text("safe")
            (output/"escape").symlink_to(root.parent)
            with self.assertRaisesRegex(ValueError,"artifact scope"):
                self.f.audit_artifacts(self.env,root,["evidence"])

    def test_sanitized_command_preserves_exit_and_never_emits_fixture_credential(self):
        token=conninfo_to_dict(self.env["ABC_TEST_PG_DSN"])["password"]
        with patch.object(self.f.subprocess,"run",return_value=subprocess.CompletedProcess([],7,stdout="error "+token)) as run:
            with patch("builtins.print") as printer:
                result=self.f.run_sanitized(["python","fake.py"],self.env)
                self.assertEqual(result,7)
                self.assertNotIn(token,str(printer.call_args_list))
                self.assertIn("***",str(printer.call_args_list))
                self.assertEqual(run.call_args.kwargs["env"],self.env)

    def test_start_refuses_non_hosted_or_unowned_environment(self):
        with self.assertRaisesRegex(ValueError, "hosted"):
            self.f.ci_identity({"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"self-hosted"})
        with self.assertRaisesRegex(ValueError, "identity"):
            self.f.ci_identity({"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted",
                                "GITHUB_RUN_ID":"invalid/id","GITHUB_RUN_ATTEMPT":"1","GITHUB_JOB":"foundation"})

    def test_docker_arguments_loopback_and_secret_only_in_env(self):
        admin=self.f.validate_fixture_env(self.env)["ADMIN_DSN"]["password"]
        args, environ=self.f.docker_start_spec("abc-pg-1-1-foundation", self.env)
        self.assertIn("127.0.0.1:5432:5432",args)
        self.assertNotIn(admin," ".join(args))
        self.assertEqual(environ["POSTGRES_PASSWORD"],admin)
        self.assertNotIn("ABC_TEST_PG_ADMIN_DSN",environ)
        self.assertIn("postgres:16",args)
        self.assertIn("POSTGRES_HOST_AUTH_METHOD=scram-sha-256",args)

    def test_foundation_server_loopback_is_explicit_and_not_published(self):
        args, environ=self.f.docker_start_spec("abc-pg-1-1-foundation", self.env, server_loopback=True)
        self.assertEqual(args[args.index("--network")+1],"host")
        self.assertNotIn("--publish",args)
        self.assertEqual(args[-5:],["postgres","-c","listen_addresses=127.0.0.1","-c","port=5432"])
        self.assertNotIn(environ["POSTGRES_PASSWORD"]," ".join(args))

    def test_postgres_address_guard_rejects_nat_and_wildcard(self):
        class Conn:
            def __init__(self,row): self.row=row
            def __enter__(self): return self
            def __exit__(self,*_): pass
            def execute(self,_): return self
            def fetchone(self): return self.row
        for row in (
            ("172.17.0.2","172.17.0.1","*",self.f.DB,"postgres"),
            ("127.0.0.1","127.0.0.1","*",self.f.DB,"postgres"),
            ("127.0.0.1","127.0.0.1","127.0.0.1","other","postgres"),
        ):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError,"loopback"):
                self.f.require_server_loopback(self.env,connect=lambda **_:Conn(row))
        self.f.require_server_loopback(self.env,connect=lambda **_:Conn(("127.0.0.1","127.0.0.1","127.0.0.1",self.f.DB,"postgres")))

    def test_server_loopback_transport_rejects_other_job(self):
        env=dict(GITHUB_ACTIONS="true",RUNNER_ENVIRONMENT="github-hosted",GITHUB_RUN_ID="1",
                 GITHUB_RUN_ATTEMPT="1",GITHUB_JOB="other",ABC_CI_SERVER_LOOPBACK="1")
        with patch.object(self.f,"docker") as docker, self.assertRaisesRegex(ValueError,"Foundation"):
            self.f.manage_fixture("start",env)
        docker.assert_not_called()

    def test_malformed_or_foreign_container_not_restarted_or_removed(self):
        env={"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_RUN_ID":"123",
             "GITHUB_RUN_ATTEMPT":"1","GITHUB_JOB":"foundation"}
        with patch.object(self.f,"docker", return_value="unowned") as docker:
            for action in ("restart","stop"):
                with self.subTest(action=action), self.assertRaisesRegex(ValueError,"ownership"):
                    self.f.manage_fixture(action,env)
            self.assertTrue(all(call.args[0][0]=="inspect" for call in docker.call_args_list))

if __name__=="__main__":
    unittest.main()
