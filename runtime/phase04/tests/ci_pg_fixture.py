"""Hosted CI-only disposable PostgreSQL lifecycle and shared identity contract.

No production scope. Credentials are generated per job, never committed or passed
on the process command line. The existing PostgreSQL16 CI container is retained,
but restricted to a loopback port and exclusively owned by this hosted job.
"""
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import time
from urllib.parse import quote

import psycopg
from psycopg.conninfo import conninfo_to_dict

DB = "abc_phase04_ci"
ROLE_BY_DSN = {
    "ADMIN_DSN": "postgres", "DSN": "abc_app", "WORKER_DSN": "abc_worker",
    "ORCHESTRATOR_DSN": "abc_orchestrator", "ANSWER_WORKER_DSN": "abc_answer_worker",
    "ENG03_DSN": "abc_eng03_worker", "PIPELINE_DSN": "abc_pipeline_worker",
    "ENG04_LOGIN_DSN": "abc_eng04_ci_login", "ENG05_LOGIN_DSN": "abc_eng05_ci_login",
    "ENG06_LOGIN_DSN": "abc_eng06_ci_login",
}
OVERRIDES = frozenset({
    "PGHOST", "PGHOSTADDR", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD",
    "PGPASSFILE", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS", "PGSSLMODE",
    "PGSSLROOTCERT", "PGSSLCERT", "PGSSLKEY", "PGSYSCONFDIR",
})
DOCKER_OVERRIDES = ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH")
LABEL = "abc.ci.fixture-owner"

def uri(role, password, host="127.0.0.1", port=5432, database=DB):
    return f"postgresql://{quote(role,safe='')}:{quote(password,safe='')}@{host}:{port}/{quote(database,safe='')}"

def generate_fixture_env():
    return {"ABC_ENV":"LOCAL_INTEGRATION_ONLY", **{
        "ABC_TEST_PG_"+key:uri(role,secrets.token_urlsafe(32))
        for key,role in ROLE_BY_DSN.items()
    }}

def validate_fixture_env(env):
    if env.get("ABC_ENV") != "LOCAL_INTEGRATION_ONLY" or any(env.get(k) for k in OVERRIDES):
        raise ValueError("fixture environment outside permitted local scope or libpq override")
    values = {}
    for suffix, role in ROLE_BY_DSN.items():
        key = "ABC_TEST_PG_"+suffix
        try:
            cfg = conninfo_to_dict(env[key])
        except Exception:
            # Psycopg parser errors may contain input; never report their text.
            raise ValueError("missing or invalid fixture DSN: "+key) from None
        if (set(cfg) != {"host","port","dbname","user","password"}
                or cfg["host"] not in ("127.0.0.1","::1")
                or cfg["dbname"] != DB or cfg["user"] != role
                or not cfg["port"].isascii() or not cfg["port"].isdigit()
                or not 1 <= int(cfg["port"]) <= 65535
                or len(cfg["password"]) < 32 or any(c in cfg["password"] for c in "\r\n\x00")):
            raise ValueError("invalid fixture scope or credential: "+key)
        values[suffix]=cfg
    if len({(v["host"],v["port"]) for v in values.values()}) != 1:
        raise ValueError("fixture credentials target different endpoints")
    if len({v["password"] for v in values.values()}) != len(values):
        raise ValueError("fixture roles must not share credentials")
    return values

def require_local_dsns():
    """One fail-closed validation entry point for all #82 fixture helpers."""
    try:
        return validate_fixture_env(os.environ)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None

def verify_login_pair(cfg, swapped_password, connect=psycopg.connect):
    def positive():
        with connect(**cfg,connect_timeout=4) as con:
            if con.execute("SELECT session_user,current_database()").fetchone()!=(cfg["user"],DB):
                raise ValueError("fixture login identity mismatch")
    positive()
    try:
        with connect(**dict(cfg,password=swapped_password),connect_timeout=4):
            raise ValueError("swapped credential accepted by fixture")
    except psycopg.OperationalError as err:
        # Connection errors without SQLSTATE occur in libpq startup. Require
        # the specific authentication rejection, not an outage or timeout.
        if getattr(err,"sqlstate",None)!="28P01" and "password authentication failed" not in str(err).lower():
            raise ValueError("fixture negative result is not an authentication denial") from None
    positive()

def ci_identity(env):
    if env.get("GITHUB_ACTIONS")!="true" or env.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("requires GitHub-hosted CI")
    if any(env.get(k) for k in DOCKER_OVERRIDES):
        raise ValueError("CI fixture requires local Docker socket, no endpoint override")
    run, attempt, job = (env.get(k,"") for k in ("GITHUB_RUN_ID","GITHUB_RUN_ATTEMPT","GITHUB_JOB"))
    if not (re.fullmatch(r"[0-9]{1,20}",run) and re.fullmatch(r"[0-9]{1,8}",attempt)
            and re.fullmatch(r"[A-Za-z0-9_-]{1,50}",job)):
        raise ValueError("invalid CI identity")
    return f"abc-pg-{run}-{attempt}-{job}"

def export_fixture_env(env, path, mask):
    parsed = validate_fixture_env(env)
    if any(any(c in env["ABC_TEST_PG_"+suffix] for c in "\r\n\x00") for suffix in ROLE_BY_DSN):
        raise ValueError("invalid fixture command value")
    for suffix in ROLE_BY_DSN:
        mask(parsed[suffix]["password"])
        mask(env["ABC_TEST_PG_"+suffix])
    # GITHUB_ENV is a runner-owned command file, not an artifact.
    fd=os.open(path,os.O_WRONLY|os.O_APPEND|os.O_NOFOLLOW)
    with os.fdopen(fd,"w",encoding="utf-8") as output:
        if not stat.S_ISREG(os.fstat(output.fileno()).st_mode):
            raise ValueError("invalid CI environment command file")
        os.fchmod(output.fileno(),0o600)
        for key in ("ABC_ENV", *("ABC_TEST_PG_"+s for s in ROLE_BY_DSN)):
            value=env[key]
            if any(c in value for c in "\r\n\x00"):
                raise ValueError("invalid fixture command value")
            output.write(f"{key}={value}\n")

def docker_start_spec(name, env, *, server_loopback=False):
    values=validate_fixture_env(env)
    inherited={k:os.environ[k] for k in ("PATH","HOME","LANG") if k in os.environ}
    inherited["POSTGRES_PASSWORD"]=values["ADMIN_DSN"]["password"]
    transport=(["--network","host"] if server_loopback else ["--publish","127.0.0.1:5432:5432"])
    args=["run","--detach","--name",name,"--label",LABEL+"="+name,
          *transport,"--env","POSTGRES_PASSWORD",
          "--env","POSTGRES_DB="+DB,"--env","POSTGRES_HOST_AUTH_METHOD=scram-sha-256",
          "--env","POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256 --auth-local=scram-sha-256","postgres:16"]
    if server_loopback:
        # Solely the hosted, isolated Foundation runner: Docker DNAT would make
        # inet_server_addr() the container bridge address and rightly fail #134.
        # Bind the server itself to IPv4 loopback, never to 0.0.0.0 or ::.
        args += ["postgres","-c","listen_addresses=127.0.0.1","-c","port=5432"]
    return args,inherited

def require_server_loopback(env, connect=psycopg.connect):
    cfg=validate_fixture_env(env)["ADMIN_DSN"]
    with connect(**cfg,connect_timeout=4) as con:
        row=con.execute("SELECT host(inet_server_addr()),host(inet_client_addr()),current_setting('listen_addresses'),current_database(),session_user").fetchone()
        if row!=("127.0.0.1","127.0.0.1","127.0.0.1",DB,"postgres"):
            raise ValueError("Foundation fixture server is not exclusively IPv4 loopback")


def docker(args,*,env=None,allow_missing=False,allow_failure=False):
    # Explicit local socket; do not print command, Docker environment, or raw errors.
    proc=subprocess.run(["docker","--host","unix:///var/run/docker.sock",*args],
                        env=env or {k:os.environ[k] for k in ("PATH","HOME","LANG") if k in os.environ},
                        capture_output=True,text=True,timeout=180)
    if proc.returncode:
        if allow_missing and ("No such object" in proc.stderr or "No such container" in proc.stderr):
            return None
        if allow_failure:
            return None
        raise ValueError("local CI fixture Docker operation failed: "+args[0])
    return proc.stdout.strip()

def owner(name):
    return docker(["inspect","--type","container","--format",
                   '{{index .Config.Labels "abc.ci.fixture-owner"}}',name],allow_missing=True)

def wait_ready(name):
    for _ in range(60):
        if docker(["exec",name,"pg_isready","-h","127.0.0.1","-U","postgres","-d",DB],allow_failure=True) is not None:
            return
        time.sleep(1)
    raise ValueError("disposable PG16 fixture did not become ready")

def manage_fixture(action, env):
    name=ci_identity(env)
    transport=env.get("ABC_CI_SERVER_LOOPBACK","")
    if transport not in ("","1") or (transport=="1" and env.get("GITHUB_JOB")!="foundation"):
        raise ValueError("server-loopback transport reserved for hosted Foundation job")
    server_loopback=transport=="1"
    existing=owner(name)
    if existing is not None and existing != name:
        raise ValueError("CI fixture container ownership mismatch")
    if action=="stop":
        if existing is not None:
            docker(["rm","--force",name])
        return
    if action=="restart":
        if existing is None:
            raise ValueError("owned CI fixture missing")
        docker(["restart","--time","2",name])
        wait_ready(name)
        if server_loopback:
            require_server_loopback(env)
        return
    if action!="start" or existing is not None:
        raise ValueError("CI fixture start requires fresh job container")
    temp=Path(env.get("RUNNER_TEMP","")).resolve()
    file=Path(env.get("GITHUB_ENV",""))
    if (not env.get("RUNNER_TEMP") or not env.get("GITHUB_ENV") or not file.is_absolute()
            or not file.resolve().is_relative_to(temp) or not file.is_file() or file.is_symlink()):
        raise ValueError("invalid CI environment command file")
    values=generate_fixture_env()
    args, childenv=docker_start_spec(name,values,server_loopback=server_loopback)
    try:
        docker(args,env=childenv)
        wait_ready(name)
        if server_loopback:
            require_server_loopback(values)
        export_fixture_env(values,file,lambda value:print("::add-mask::"+value,flush=True))
    except BaseException:
        if owner(name)==name:
            docker(["rm","--force",name])
        raise

def sensitive_strings(env):
    parsed=validate_fixture_env(env)
    return sorted({v["password"] for v in parsed.values()} |
                  {env["ABC_TEST_PG_"+suffix] for suffix in ROLE_BY_DSN},key=len,reverse=True)

def audit_artifacts(env, root, paths):
    tokens=[v.encode() for v in sensitive_strings(env)]
    root=root.resolve()
    count=0
    for path in paths:
        item=root/path
        if item.is_symlink() or not item.resolve().is_relative_to(root):
            raise ValueError("artifact scope violation")
        candidates=item.rglob("*") if item.is_dir() else [item]
        for file in candidates:
            if file.is_symlink() or not file.resolve().is_relative_to(root):
                raise ValueError("artifact scope violation")
            if not file.is_file():
                continue
            count+=1
            # Scan literal values, even when a match spans blocks. Never print them.
            carry=b""
            with file.open("rb") as stream:
                while block:=stream.read(65536):
                    chunk=carry+block
                    if any(value in chunk for value in tokens):
                        raise ValueError("artifact sensitive fixture value detected; upload blocked")
                    carry=chunk[-max(map(len,tokens)):]
    return count

def run_sanitized(argv, env):
    tokens=sensitive_strings(env)
    proc=subprocess.run(argv,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                        text=True,errors="replace")
    output=proc.stdout or ""
    for value in tokens:
        output=output.replace(value,"***")
    print(output,end="")
    return proc.returncode

def main():
    try:
        action=sys.argv[1] if len(sys.argv)>1 else ""
        if action=="audit-artifacts" and len(sys.argv)==2:
            # The workflow passes artifact paths via environment, never shell interpolation.
            paths=os.environ.get("ABC_ARTIFACT_PATHS","").splitlines()
            if not paths or any(not path.strip() for path in paths):
                raise ValueError("artifact scope must be explicit")
            count=audit_artifacts(os.environ,Path.cwd(),paths)
            print(f"PASS: {count} artifact files checked for literal generated fixture credentials")
        elif action=="exec" and len(sys.argv)>3 and sys.argv[2]=="--":
            raise SystemExit(run_sanitized(sys.argv[3:],dict(os.environ)))
        elif len(sys.argv)==2 and action in ("start","stop","restart"):
            manage_fixture(action,os.environ)
            print("PASS: disposable hosted CI fixture "+action+" (no managed or production resources)")
        else:
            raise SystemExit("usage: ci_pg_fixture.py start|stop|restart|audit-artifacts|exec -- command")
    except (ValueError,OSError,subprocess.SubprocessError) as err:
        # No command/env/DSN traceback in CI; known ValueError messages are sanitized.
        raise SystemExit(str(err) if isinstance(err,ValueError) else "CI fixture operation failed") from None

if __name__=="__main__":
    main()
