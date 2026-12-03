"""Build the ABC A1/A2 review packet from pinned source and recorded local test cases."""
import ast
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "3b33e135fd4f9ac50157cecf9c5af1e9865d9947"
G = "governance/"
R = "runtime/phase04/"
IN = G + "abc_phase04_shared_binding_map.v1.review.json"
HIST = G + "ABC_A2_G01_G10_EVIDENCE_RECONCILIATION_v1.json"
RECEIPT = G + "abc_phase04_a1_a2_local_receipt.v1.review.json"
GROUPS = {
    "FOUNDATION_TENANCY": (["ENG-01", "ENG-14"], "Shared actor/tenant scope registry, not an engine store.",
        "branches memberships tenants"),
    "FOUNDATION_CONSENT": (["ENG-14"], "Consent evidence and lifecycle audit consumed by policy, not professional approval.",
        "consent_evidence consent_status_audit"),
    "ENG01_CONSULTATION_SUPPORT": (["ENG-01"], "Session write, checkpoint receipts, audit and replay support.",
        "eng01_api_login_bindings eng01_command_receipts eng01_create_audit idempotency state_audit"),
    "ENG02_ANSWER_SOURCE": (["ENG-02"], "Answer and exact-command receipt persisted by the bounded writer.",
        "eng02_answers eng02_command_receipts"),
    "ENG03_INPUT_AND_EVIDENCE": (["ENG-03"], "Durable subject-scoped input and evidence lineage and its worker binding.",
        "eng03_evidence_ledger eng03_input_jobs eng03_worker_bindings"),
    "LEGACY_BOUNDED_PIPELINE": (["ENG-04", "ENG-05", "ENG-06"], "Shared job/result pipeline. Do not assign to ENG-04 by prefix.",
        "eng04_06_jobs eng04_06_results"),
    "ENG04_FIXTURE_BINDING": (["ENG-04"], "Reviewer worker identity for isolated synthetic execution.",
        "eng04_ci_worker_bindings"),
    "ENG05_FIXTURE_BINDING": (["ENG-05"], "Reviewer worker identity for the legacy-named synthetic queue.",
        "eng05_worker_bindings"),
    "ENG06_FIXTURE_BINDING": (["ENG-06"], "Synthetic decision worker binding, not technical planning.",
        "eng06_ci_worker_bindings"),
    "ENG05_PROFESSIONAL_SOURCE_REVIEW": (["ENG-05", "ENG-14"], "Capture and review provisional source metadata; no professional release.",
        "eng05_external_approval_requests eng05_external_document_acceptance_cases eng05_external_issuer_review_packets "
        "eng05_official_pdf_byte_receipts eng05_official_reference_discovery eng05_professional_conflict_dossiers "
        "eng05_professional_review_attestations eng05_professional_source_candidates eng05_trgs530_byte_observations"),
    "ENG14_POLICY_AUDIT_AND_REPLAY": (["ENG-14"], "Synthetic guard, policy audit, tenant workload mode and replay ledger.",
        "eng14_policy_audit eng14_state_guard_audit eng14_tenant_workload_mode eng14_v2_replay_ledger"),
    "FOUNDATION_IDENTITY_BROKERS": (["ENG-01", "ENG-02", "ENG-03", "ENG-14"], "Shared fixture grants and physical login bindings; not managed identities.",
        "engine_workload_grants worker_login_bindings"),
    "A2_SYNTHETIC_ADMISSION": (["ENG-14"], "Private synthetic identity binding, certificate grants and audit; no deployment authority.",
        "a2_private_synthetic_audit a2_private_synthetic_bindings g05_synthetic_cert_grants"),
    "A1_QUARANTINE": ([], "Review-only source/shadow registry, no production owner or dispatch.",
        "a1_bridge_legacy a1_bridge_registry a1_bridge_shadow"),
}
NEW_CASES = {
    "ENG-01": [("G02", "test_atomic_create_receipt_audit_and_replay")],
    "ENG-02": [("G03", "test_one_transaction_answer_event_version_and_receipt"),
               ("G05", "test_revoked_human_membership_denied_even_on_replay")],
    "ENG-03": [("G06", "test_crash_before_completion_and_stale_fencing")],
    "ENG-04": [("G04", "test_eng04_actual_separate_os_process_from_verified_eng03_ledger")],
    "ENG-05": [("G06", "test_eng05_verified_queue_retries_then_dlq_and_no_eng06_outbox")],
    "ENG-06": [("G06", "test_g06_02_actual_worker_process_crash_then_fenced_reclaim")],
    "ENG-14": [("G05", "test_eng04_dest_denies_revoked_consent_or_independent_policy")],
    "LEGACY_REVIEW_TRANSPORT": [("G05", "test_real_tls13_jwt_consent_and_pg_review_receipt"),
                                ("G06", "test_lost_reply_after_commit_retries_with_new_jwt_and_same_handoff")],
}
V3_TESTS = {
    "legacy_five_process": "test_01_full_five_process_chain_is_synthetic_only",
    "legacy_four_answer_durable_chain": "test_full_four_answer_pipeline_conditional_fixture_only",
    "held_boundaries": "test_eng07_denies_blocked_review_only_and_version_mutations",
}


def req(value, error):
    if not value:
        raise ValueError(error)


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True)


@lru_cache
def source(path):
    return git("show", f"{BASE}:{path}")


def doc(path):
    return json.loads(source(path))


def worktree_doc(path):
    return json.loads((ROOT / path).read_text())


def sql_pointers(paths, table):
    name = r"abc\." + re.escape(table) + r"\b"
    operations = {
        "declare": rf"\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?{name}",
        "write": rf"\b(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+{name}",
        "read": rf"\b(?:FROM|JOIN)\s+{name}",
        "grant_or_rls": rf"\b(?:ON|ALTER\s+TABLE)\s+{name}",
    }
    pointers = []
    for p in paths:
        for n, line in enumerate(source(p).splitlines(), 1):
            if line.lstrip().startswith(("#", "--")):
                continue
            for k, pattern in operations.items():
                if re.search(pattern, line, re.I):
                    pointers.append({"path": p, "line": n, "kind": k})
                    break
    return pointers


def verify_case(row, case):
    path = row["source"]
    req(path.startswith(R + "tests/") and path.endswith(".py"), "test source outside fixture")
    names = [x.name for x in ast.walk(ast.parse(source(path))) if isinstance(x, ast.FunctionDef)]
    req(names.count(case) == 1, "test identity missing or ambiguous")
    req(row["case_id"].endswith("::" + case) and row["result"] == "PASS", "test result not a named pass")
    return row


def build():
    previous, hist = doc(IN), doc(HIST)
    receipt = worktree_doc(RECEIPT)
    req(receipt["tested_commit"] == BASE and receipt["failures"] == receipt["skips"] == receipt["errors"] == 0,
        "bounded local receipt not valid for this case map")
    req(receipt["migrations_applied"] == 34 and receipt["postgres_version"] == "16.2", "unexpected lab baseline")
    db_rows = {x["table"]: x for x in receipt["tables"]}
    prev = {x["table"]: x for x in previous["disposable_pg_catalog"]}
    req(set(prev) == set(db_rows) and len(prev) == 57, "catalog scope mismatch")
    symbols = {}
    for family, (engines, meaning, tables) in GROUPS.items():
        for table in tables.split():
            req(table not in symbols, "duplicate table responsibility: " + table)
            symbols[table] = {"candidate_responsibility": family, "associated_engines": engines, "meaning": meaning}
    req(set(symbols) == {t for t, r in prev.items() if not r["ownership_witness"]} and len(symbols) == 41,
        "review does not exactly cover the 41 unresolved prior rows")
    paths = [p for p in git("ls-tree", "-r", "--name-only", BASE).splitlines()
             if ((p.startswith(R + "abc_foundation/") and p.endswith(".py"))
                 or (p.startswith(R + "migrations/") and p.endswith(".sql")))]
    catalog = []
    for name, p in sorted(prev.items()):
        q = db_rows[name]
        req(all(q[k] == p[k] for k in ("rls", "force_rls", "database_object_owner")), "catalog drift: " + name)
        row = {"table": name, "physical_fixture_owner": q["database_object_owner"],
               "rls": q["rls"], "force_rls": q["force_rls"], "formal_owner_approval": False}
        if name in symbols:
            refs = sql_pointers(paths, name)
            req(any(x["kind"] == "declare" and x["path"] in p["creation_migrations"] for x in refs),
                "original declaration not resolved: " + name)
            # Keep representative anchors from each reference kind; the generator counts all.
            bounded = [r for kind in ("declare", "write", "read", "grant_or_rls")
                       for r in [q for q in refs if q["kind"] == kind][:3]]
            row.update(symbols[name], evidence=bounded, lexical_reference_count=len(refs), status="PROPOSED_ON_SOURCE_AND_LAB_EVIDENCE")
        else:
            row.update(candidate_responsibility=p["ownership_witness"], status="CARRIED_FORWARD_FROM_PR108",
                       prior_pointer=p.get("source_callsite"))
        catalog.append(row)

    actual = receipt["named_evidence"]
    grid = []
    req(len(hist["required_gates"]) == 10 and set(NEW_CASES) == {s["scope_id"] for s in hist["scopes"]},
        "historical gate scope changed")
    for scope in hist["scopes"]:
        sid = scope["scope_id"]
        req([g["gate_id"] for g in scope["gates"]] == hist["required_gates"], "gate coverage mismatch")
        for g in scope["gates"]:
            req(g["operational_status"] == "OPEN", "refuse to overwrite changed gate disposition")
            links = [verify_case(actual[case], case) for gate, case in NEW_CASES[sid] if g["gate_id"].startswith(gate + "_")]
            grid.append({"scope": sid, "gate": g["gate_id"], "status": "OPEN", "prior_scope": g["ci_evidence_class"],
                         "historical_case_count": len(g["covered_by_tests"]),
                         "example_historical_cases": [{"path": t["path"], "assertion": t["assertion"],
                                               "sha": t["observed_code_sha"], "job_url": t["job_url"]}
                                              for t in g["covered_by_tests"][:1]],
                         "fresh_bounded_cases": links, "expected_reviewer": g["reviewer_role"],
                         "reviewer_acceptance": None, "still_required": g["missing_evidence"]})
    required_edges = {("ENG-02", "ENG-03"), ("ENG-03", "ENG-04"), ("ENG-04", "ENG-05"), ("ENG-05", "ENG-06")}
    actual_edges = {(e["from"], e["to"]): e for e in previous["workflow_edges"]}
    req(required_edges <= set(actual_edges) and len(grid) == 80, "canonical graph / A2 coverage drift")
    waiting = [f"{a}→{b}" for a,b in sorted(required_edges)
               if not actual_edges[(a,b)]["canonical_execution_verified"]]
    req(len(waiting)==4, "canonical scope changed; manual review required")
    return {"schema_version":"abc.phase04.ownership_gate_packet.v1.review","commit":BASE,
            "packet_scope":"SOURCE_AND_DISPOSABLE_SYNTHETIC_ONLY", "tables":catalog,
            "a2_historical_ledger":HIST, "a2_gate_rows":grid, "release_approved":False,"adapters_quarantined":True,
            "issue82":{"status":"BLOCKED_AT_CANONICAL_PREFLIGHT_NOT_RUN",
                       "unverified_canonical_edges":waiting,
                       "rehearsals":{key:verify_case(actual[case],case) for key,case in V3_TESTS.items()},
                       "still_required":["Single PostgreSQL-backed versioned chain over real isolated stages",
                         "ENG-01 orchestration and independent ENG-14 evidence at all required gates",
                         "Common correlation and persisted receipts across authorized canonical transitions",
                         "Replay, stale version, consent revocation, retry, DLQ/re-drive and crash recovery on that same chain"],
                       "legacy_results_must_not_promote_canonical_acceptance":True}}


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False, sort_keys=True, indent=2))
