"""A1.2 review crosswalk, regenerated from the exact integration source in #107."""
import ast
import csv
import io
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "c427d7b6285ee915d3f8fd044492762a5273a780"
F = "runtime/phase04/abc_foundation/"
T = "runtime/phase04/tests/"
M = "runtime/phase04/migrations/"
G = "governance/"
C = "contracts/v1/"
API = "docs/04-platform/API_IMPLEMENTATION_MATRIX.csv"
REGISTRY = G + "abc_engine_registry_19.v0.review.json"
WORKFLOW = G + "abc_workflow_19.v0.review.json"
PRIOR_A1 = G + "abc_phase04_a1_catalog_boundary_evidence.v1.review.json"
INVENTORY = G + "abc_phase04_ownership_inventory.v1.review.json"
PG_CATALOG = G + "abc_phase04_synthetic_acceptance.v1.review.json"
PG = "LOCAL_DISPOSABLE_POSTGRES_SYNTHETIC"
NO_WITNESS = "NO_RUNTIME_WITNESS_INDEXED"
GROUPS = {
    "consultation_http": ("FOUNDATION_API", "LOCAL_HARNESS", ["ENG-01"],
        ["http_api.py", "server.py", "server_oidc.py", "auth.py", "oidc.py", "consultation_workflow.py",
         "store.py", "pg_store.py", "eng01_gateway.py", "eng01_pg.py", "eng14_transition_policy.py"],
        ("test_oidc_pg_http.py",)),
    "delivery_and_read_models": ("FOUNDATION_OUTBOX", PG, ["ENG-01", "ENG-02", "ENG-03", "ENG-14"],
        ["pg_outbox.py", "session_index_consumer.py", "service_session_index.py",
         "answer_index_consumer.py", "staging_worker.py", "staging_answer_worker.py",
         "eng02_pg_outbox.py", "eng01_internal_http.py"],
        ("test_pg_outbox.py", "test_eng02_signed_pg.py", "test_answer_consumer_eng14.py", "test_eng03_durable_pipeline.py")),
    "transport_trust": ("FOUNDATION_TRUST_TRANSPORT", "ISOLATED_PRIVATE_TRANSPORT_REHEARSAL",
        ["ENG-01", "ENG-03", "ENG-04", "ENG-05", "ENG-06", "ENG-14"],
        ["private_api_mtls.py", "private_engine_transport.py", "private_v2_engine_transport.py",
         "service_mesh_identity.py", "distributed_replay.py", "g05_postgres_admission.py",
         "private_pg_atomic_admission.py", "managed_db_identity.py", "managed_pg_store.py",
         "managed_engine_client.py", "eng01_service_identity.py", "eng01_v2_authenticated_ingress.py"],
        ("test_private_v2_mtls_pg_e2e.py",)),
    "isolated_execution": ("FOUNDATION_EXECUTION", "ISOLATED_CI_NOT_A_CANONICAL_ROUTER",
        ["ENG-03", "ENG-04", "ENG-05", "ENG-06"],
        ["engine_v2_contracts.py", "engine_v2_runtime.py", "engine_v2_worker.py",
         "isolated_engine_runner.py", "isolated_engine_service.py", "eng04_06_pipeline.py",
         "eng04_review_worker.py", "eng05_review_worker.py", "eng06_review_worker.py"],
        ("test_eng03_durable_pipeline.py", "test_a2_process_boundary.py")),
    "legacy_review_transport": ("FOUNDATION_LEGACY_REVIEW_TRANSPORT", "LOCAL_REVIEW_ONLY", ["ENG-04", "ENG-05", "ENG-06"],
        ["eng19_review_producer.py", "eng19_review_consumer.py", "eng19_review_transport.py",
         "engine19_handoff_preflight.py"], ("test_eng19_actual_mtls_handoff_pg.py", "test_engine_handoff_ownership_review.py")),
    "review_projection": ("FOUNDATION_QUARANTINED_ADAPTERS", "UNMIGRATED_NO_AUTOMATIC_ROUTING",
        ["ENG-06", "ENG-07", "ENG-11", "ENG-15", "ENG-16"],
        ["v2_to_19_projection.py", "v2_to_19_pixel_projection.py", "v2_to_19_source_projection.py"],
        ("test_a1_catalog_binding_acceptance.py", "test_v2_to_19_offline_contract_chain.py")),
    "held_launchers": ("FOUNDATION_PLATFORM", "NO_APPROVED_DEPLOYMENT", [],
        ["staging_api.py", "staging_migrate.py", "staging_engine_workers.py",
         "staging_mtls_smoke.py", "staging_smoke.py", "private_engine_service_server.py"],
        ("test_a2_staging_api_owner_hold.py", "test_phase04_readiness_policy.py")),
    "professional_source_review": ("FOUNDATION_PROFESSIONAL_SOURCE_REVIEW", "REVIEW_ONLY_AUTHORITY_NOT_GRANTED",
        ["ENG-05", "ENG-14", "ENG-16"],
        ["eng05_external_authority.py", "eng05_external_authority_gate.py", "eng05_first_source_acceptance.py",
         "eng05_professional_sources.py", "eng14_professional_gate.py"],
        ("test_eng05_external_authority_gate.py", "test_eng14_professional_gate.py")),
    "bounded_evidence": ("FOUNDATION_SYNTHETIC_EVIDENCE", "LOCAL_FIXTURES_NO_CUSTOMER_RELEASE",
        ["ENG-03", "ENG-04", "ENG-11"], ["eng03_evidence.py", "eng04_scoped_visual.py"],
        ("test_eng03_durable_pipeline.py", "test_eng04_scoped_real_visual.py")),
    "quality_signoff": ("FOUNDATION_EVIDENCE_GOVERNANCE", "FORMAL_ACCEPTANCE_OPEN", [],
        ["engine_quality_evaluator.py", "engine_quality_signatures.py", "independent_signoff_gate.py"],
        ("test_engine_quality_governance.py", "test_phase04_readiness_policy.py")),
}
EVENTS = {
    "SESSION_CREATED": ("ENG-01", "1.0.0-draft", F + "store.py", "\"event_type\": \"SESSION_CREATED\"",
        F + "session_index_consumer.py", "class SessionIndexConsumer", "abc_worker",
        ["outbox", "event_delivery", "worker_subscriptions", "session_index_projection"],
        "test_pg_outbox.py", "test_independent_session_index_consumer_projects_once"),
    "ANSWER_RECORDED": ("ENG-02", "1.0.0-draft", F + "eng02_pg_outbox.py", "\"event_type\":\"ANSWER_RECORDED\"",
        F + "answer_index_consumer.py", "class AnswerIndexConsumer", "abc_answer_worker",
        ["outbox", "event_delivery", "worker_subscriptions", "answer_index_projection", "eng03_input_jobs"],
        "test_answer_consumer_eng14.py", "test_real_outbox_to_dedicated_worker_and_projection"),
}
EXTRA_HTTP = [
    ("GET /healthz", F + "http_api.py", 'self.path == "/healthz"', "LOCAL_DIAGNOSTIC"),
    ("POST /_foundation/v0/consultations/{id}/pause|resume", F + "http_api.py", "COMMAND_RE =", "INTERNAL_CHECKPOINT_ONLY"),
    ("POST /v1/consultations/{session_id}/media", F + "http_api.py", "MEDIA_RE =", "DENY_ONLY_NO_MEDIA_INGEST"),
    ("POST /_internal/eng01/v0/eng02/answers", F + "eng01_internal_http.py", "PATH=", "DUAL_IDENTITY_LOOPBACK_PROOF"),
    ("GET/POST /_studio/consultations/{id}/…", "runtime/phase04/studio_preview/questions.py", "QUESTION_ROUTE =", "LOOPBACK_STUDIO_FIXTURE"),
]
EDGE_WITNESSES = {
    ("ENG-02", "ENG-03"): ("test_answer_consumer_eng14.py", "test_real_outbox_to_dedicated_worker_and_projection",
                           "LEGACY_V1_DURABLE_QUEUE_NOT_CANONICAL_V3"),
    ("ENG-03", "ENG-04"): ("test_eng03_durable_pipeline.py", "test_eng04_actual_separate_os_process_from_verified_eng03_ledger",
                           "LEGACY_DISPOSABLE_PG_DISTINCT_WORKER"),
    ("ENG-04", "ENG-05"): ("test_eng03_durable_pipeline.py", "test_eng04_actual_persisted_bytes_to_eng05_tls13_jwt_and_durable_receipt",
                           "LEGACY_REVIEW_RECEIPT_NOT_CANONICAL_DISPATCH"),
    ("ENG-05", "ENG-06"): ("test_eng19_actual_mtls_handoff_pg.py", "test_eng05_to_eng06_mtls_review_only_durable_receipt",
                           "REVIEW_RECEIPT_ONLY_NO_AUTOMATIC_DISPATCH"),
    ("ENG-06", "ENG-07"): ("test_engine_handoff_ownership_review.py", "test_eng07_denies_blocked_review_only_and_version_mutations",
                           "PREFLIGHT_DENIAL_ONLY"),
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True)


@lru_cache
def source(path):
    return git("show", f"{BASE}:{path}")


def document(path):
    return json.loads(source(path))


def pointer(path, needle):
    for n, line in enumerate(source(path).splitlines(), 1):
        if needle in line:
            return {"path": path, "line": n}
    raise ValueError(f"source witness missing: {path} / {needle}")


def test_pointer(name, case):
    path = T + name
    require(case in {n.name for n in ast.walk(ast.parse(source(path))) if isinstance(n, ast.FunctionDef)},
            f"unknown case: {case}")
    return {"case": case, **pointer(path, f"def {case}(")}


def build():
    files = set(git("ls-tree", "-r", "--name-only", BASE).splitlines())
    inv = document(INVENTORY)
    registry = document(REGISTRY)
    fields = [e["engine_id"] for e in registry["engines"]]
    require(len(fields) == len(set(fields)) == 19, "canonical engine set changed")
    work = document(WORKFLOW)
    require(work["environment"] == "SPEC_ONLY_NO_CUSTOMER_EXECUTION", "canonical runtime authorization changed")
    adapter = document(G + "abc_v2_to_19_adapters.v0.review.json")
    require(len(adapter["adapters"]) == 6 and not adapter["live_dispatch_enabled"]
            and all(x.get("runtime_enabled") is False for x in adapter["adapters"]), "adapter quarantine changed")
    groups = {}
    for key, (capability, scope, users, mods, tests) in GROUPS.items():
        paths = [F + m for m in mods]
        require(set(paths) <= files and set(users) <= set(fields), f"shared group drift: {key}")
        require(not any(p in groups for p in paths), "duplicate responsibility")
        require(all(T + p in files for p in tests), "missing suite")
        for p in paths:
            groups[p] = key
    modules = []
    prior = {r["path"]: r for r in inv["runtime_files"]}
    actual = sorted(p for p in files if p.startswith(F) and p.endswith(".py"))
    require(set(prior) == set(actual), "module inventory differs")
    for path in actual:
        p = prior[path]
        state = ("SHARED_SOURCE_MAPPED" if path in groups else "CANONICAL_REFERENCE_ONLY"
                 if p["canonical_registry_bindings"] else "LEGACY_COMPATIBILITY_REFERENCE"
                 if p["legacy_binding"] else "PACKAGE_MARKER_NO_CAPABILITY" if path == F + "__init__.py"
                 else "UNRESOLVED_OWNERSHIP")
        modules.append({"path": path, "disposition": state, "shared_group": groups.get(path),
                        "canonical_registry_bindings": p["canonical_registry_bindings"],
                        "historical_binding": p["legacy_binding"],
                        "filename_is_not_proof": p["filename_candidate_not_ownership"]})
    event_doc = document(C + "events.json")
    known_events, schema = set(), event_doc["version"]
    event_rows = []
    for e in event_doc["event_types"]:
        name = e["event_type"]
        require(name not in known_events and e["producer_engine_id"] in fields, "event registry drift")
        known_events.add(name)
        row = {"event_type": name, "design_producer": e["producer_engine_id"], "design_version": schema,
               "payload_reference_schema": e["payload_reference_schema"], "disposition": NO_WITNESS,
               "canonical_v3": False}
        if name in EVENTS:
            origin, version, path, clue, target, symbol, role, tables, suite, case = EVENTS[name]
            require(origin == e["producer_engine_id"] and version == schema, f"event scope drift: {name}")
            row.update(disposition=PG, producer=pointer(path, clue), consumer=pointer(target, symbol),
                       fixture_db_role=role, tables=tables, regression=test_pointer(suite, case))
            if e["event_type"] == "SESSION_CREATED":
                sql = sorted(p for p in files if p.startswith(M) and p.split("/")[-1].startswith(("0016_", "0017_")))
                require(len(sql) == 2, "session creation broker migration changed")
                row["postgres_producer_sources"] = [
                    pointer(F + "pg_store.py", "SELECT abc.eng01_create_session"),
                    *(pointer(p, "'event_type','SESSION_CREATED'") for p in sql),
                ]
        event_rows.append(row)
    require(set(EVENTS) <= known_events and len(event_rows) == 25, "event inventory changed")
    matrix = list(csv.DictReader(io.StringIO(source(API))))
    api = document(C + "openapi.json")
    declar = {(method.upper(), path, op["operationId"]): op.get("tags", [])
              for path, methods in api["paths"].items() for method, op in methods.items()
              if isinstance(op, dict) and "operationId" in op}
    require(len(matrix) == len(declar) == 41 and
            {(x["method"], x["path"], x["operation_id"]) for x in matrix} == set(declar),
            "API matrix and OpenAPI operation bindings disagree")
    api_witnesses = {
        "createConsultation": ("POST", "/v1/consultations", "store.create(actor, body", "ENG-01"),
        "getConsultation": ("GET", "/v1/consultations/{session_id}", "store.get(actor, match.group(1))", "ENG-01"),
    }
    actual_witnesses = set()
    for row in matrix:
        k = (row["method"], row["path"], row["operation_id"])
        row["design_tags_not_runtime_owner"] = declar[k]
        row["runtime_owner_evidence"] = None
        if row["operation_id"] in api_witnesses:
            method, route, marker, engine = api_witnesses[row["operation_id"]]
            require(k[:2] == (method, route) and row["implementation"] == "LOCAL_HARNESS_ONLY", "API runtime scope drift")
            row["runtime_owner_evidence"] = {"capability": engine, "handler": pointer(F + "http_api.py", marker)}
            actual_witnesses.add(row["operation_id"])
        else:
            require(row["implementation"] == "NOT_IMPLEMENTED", "new runtime operation requires review")
        require(row["release"] == "NOT_RELEASED", "release unexpectedly changed")
    require(actual_witnesses == set(api_witnesses), "public route evidence lost")

    prev = {(r["from"], r["to"]): r for r in document(PRIOR_A1)["workflow_coverage"]}
    edges = []
    for e in work["handoffs"]:
        key = (e["from"], e["to"])
        require(e["status"] == "SPEC_ONLY_UNWIRED" and key in prev, "canonical transition drift")
        row = {"from": key[0], "to": key[1], "artifact": e["artifact"], "version": e["contract_version"],
               "status": e["status"], "canonical_execution_verified": False,
               "previous_evidence_scope": prev[key]["boundary_evidence"], "bounded_witness": None}
        if key in EDGE_WITNESSES:
            file, case, bound = EDGE_WITNESSES[key]
            row["bounded_witness"] = {"scope": bound, **test_pointer(file, case)}
        edges.append(row)
    require(len(edges) == len({(r["from"],r["to"]) for r in edges}) == len(prev) == 16, "handoff inventory drift")

    pg = document(PG_CATALOG)["postgres_catalog"]
    migrations = [r["path"] for r in inv["static_migrations"]]
    created = {p: re.findall(r"\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?abc\.([a-z][a-z0-9_]*)",
                            source(p), re.I) for p in migrations}
    bound_tables = {name.removeprefix("abc."): r["owner"] or "FOUNDATION_LEGACY_REVIEW_TRANSPORT"
                    for r in document(PRIOR_A1)["binding_groups"] for name in r["objects"]}
    new_catalog_binding = {
        "outbox": ("FOUNDATION_OUTBOX", F + "pg_outbox.py", "FROM abc.outbox"),
        "event_delivery": ("FOUNDATION_OUTBOX", F + "pg_outbox.py", "INSERT INTO abc.event_delivery"),
        "worker_subscriptions": ("FOUNDATION_OUTBOX", F + "pg_outbox.py", "FROM abc.worker_subscriptions"),
        "session_index_projection": ("ENG-01_READ_MODEL", F + "session_index_consumer.py", "INSERT INTO abc.session_index_projection"),
        "answer_index_projection": ("ENG-02_READ_MODEL", F + "answer_index_consumer.py", "INSERT INTO abc.answer_index_projection"),
        "sessions": ("FOUNDATION_CONSULTATION", F + "pg_store.py", "FROM abc.sessions"),
    }
    catalog = []
    for t in pg["tables"]:
        name = t["table"]
        who = bound_tables.get(name)
        callsite = None
        if name in new_catalog_binding:
            require(who is None, "duplicate prior and new table binding")
            who, path, marker = new_catalog_binding[name]
            callsite = pointer(path, marker)
        matches = [p for p, tables in created.items() if t["table"] in tables]
        require(matches, f"catalog table without indexed creation: {t['table']}")
        catalog.append({**t, "ownership_witness": who, "source_callsite": callsite, "creation_migrations": matches,
                        "owner_status": "PROVISIONAL_SHARED_SOURCE_BINDING" if callsite else
                        "SCOPED_PG_FIXTURE_BINDING" if who else "REVIEW_REQUIRED_NOT_ASSIGNED_BY_PREFIX"})
    require(len(catalog) == 57 and len(pg["roles"]) == 13, "catalog baseline was replaced")
    return {"schema_version": "abc.phase04.shared_binding_map.v1.review", "base_commit": BASE,
            "base_tree": git("rev-parse", BASE+"^{tree}").strip(),
            "source_and_disposable_fixture_only": True, "release_approved": False,
            "canonical_v3_execution_proven": False,
            "shared_capabilities": [{"id": k, "responsibility": v[0], "scope": v[1],
               "associated_engines_not_deployed_identity": v[2], "regression_suites": list(v[4])} for k,v in GROUPS.items()],
            "runtime_modules": modules, "events": event_rows, "public_api": matrix,
            "other_http_surfaces": [{"surface": k, "scope": s, **pointer(p, marker)} for k,p,marker,s in EXTRA_HTTP],
            "workflow_edges": edges, "disposable_pg_catalog": catalog, "disposable_pg_roles": pg["roles"],
            "not_attested": ["full formal ownership ratification", "deployed queue routes and managed service identities",
                             "one integrated canonical v3 workflow", "customer authorization or professional release"]}


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False, indent=2, sort_keys=True))
