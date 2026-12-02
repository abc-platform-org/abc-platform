"""Build a review-only inventory from one immutable ABC Git tree (Issue #80)."""
import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
G = "governance/"
R = "runtime/phase04/abc_foundation/"
M = "runtime/phase04/migrations/"
T = "runtime/phase04/tests/"
API = "docs/04-platform/API_IMPLEMENTATION_MATRIX.csv"
BASE = "fb70aa39bcc6e5cbd92d989aca6e06b7d4ae8a50"
EDGE_EVIDENCE = {
    ("ENG-02", "ENG-03"): ("test_eng02_eng06_five_process_chain.py", "SYNTHETIC_CHAIN_ONLY"),
    ("ENG-03", "ENG-04"): ("test_eng02_eng06_five_process_chain.py", "SYNTHETIC_CHAIN_ONLY"),
    ("ENG-04", "ENG-05"): ("test_eng19_actual_mtls_handoff_pg.py", "LEGACY_DURABLE_RECEIPT_ONLY"),
    ("ENG-05", "ENG-06"): ("test_eng02_eng06_five_process_chain.py", "SYNTHETIC_CHAIN_NOT_AUTO_DISPATCH"),
    ("ENG-06", "ENG-07"): ("test_engine_handoff_ownership_review.py", "CONTRACT_PREFLIGHT_ONLY"),
}
PATTERNS = {
    "objects": r"\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:TABLE|FUNCTION|VIEW|SEQUENCE|TYPE|INDEX)\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:abc\.)([a-z][a-z0-9_]*)",
    "roles": r"\b(?:CREATE|ALTER)\s+(?:ROLE|USER)\s+([a-z][a-z0-9_]*)",
    "legacy_names": r"\b(?:abc\.)?(eng(?:0[1-9]|1[0-9])_[a-z0-9_]+)\b",
}


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def build(revision):
    sha = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
    tree = git("rev-parse", sha + "^{tree}").decode().strip()
    paths = git("ls-tree", "-r", "--name-only", sha).decode().splitlines()

    def raw(path):
        return git("show", f"{sha}:{path}")

    def read(path):
        return json.loads(raw(path))

    def require(predicate, reason):
        if not predicate:
            raise ValueError(reason)

    registry = read(G + "abc_engine_registry_19.v0.review.json")
    workflow = read(G + "abc_workflow_19.v0.review.json")
    adapter = read(G + "abc_v2_to_19_adapters.v0.review.json")
    reviewed = read(G + "abc_engine_handoff_ownership.v0.review.json")
    quality = read(G + "abc_engine_quality_19.v0.review.json")
    trust = read(G + "abc_w1_workload_trust_boundaries.v0.review.json")
    workload = {row["engine_id"]: row for row in trust["workloads"]}
    api = read("contracts/v1/openapi.json")
    events = read("contracts/v1/events.json")
    design = read("contracts/v1/engine-io-registry.json")
    operations = list(csv.DictReader(io.StringIO(raw(API).decode())))
    operation_ids = {v["operationId"] for p in api["paths"].values()
                     for v in p.values() if isinstance(v, dict) and "operationId" in v}
    require(len(operation_ids) == len(operations) and
            operation_ids == {o["operation_id"] for o in operations},
            "API implementation matrix drift")
    engines = {e["engine_id"]: e for e in registry["engines"]}
    expected_ids = [f"ENG-{i:02}" for i in range(1, 20)]
    require(len(registry["engines"]) == 19 and sorted(engines) == expected_ids,
            "canonical engine ID set changed")
    require(len({e["logical_owner_key"] for e in engines.values()}) == 19, "duplicate logical owner")
    gates = {e["engine_id"]: e["gate_status"] for e in quality["engines"]}
    require(set(gates) == set(engines) and all(len(row) == 10 for row in gates.values()),
            "gate matrix dimensions changed")
    require(all(x == "OPEN" for row in gates.values() for x in row.values()), "gate approval requires review")
    legacy = {e["module"]: e for e in reviewed["legacy_bindings"]}
    for engine, record in reviewed["ownership"].items():
        require(engines[engine]["logical_owner_key"] == record["logical_owner_key"],
                f"reviewed ownership drift: {engine}")
    modules = []
    for path in [p for p in paths if p.startswith(R) and p.endswith(".py")]:
        name = path.rsplit("/", 1)[-1]
        known = legacy.get(name)
        canonical = [e for e, row in engines.items() if row["implementation_module"] == name]
        prefix = re.match(r"eng(0[1-9]|1[0-9])(?:_|\b)", name)
        references = sorted(set(re.findall(r"\babc\.(eng[a-z0-9_]+)\b", raw(path).decode())))
        modules.append({"path": path, "canonical_registry_bindings": canonical,
                        "lexical_sql_references_not_ownership": references,
                        "legacy_binding": known,
                        "filename_candidate_not_ownership": f"ENG-{prefix[1]}" if prefix and not known and not canonical else None})
    migrations = []
    for path in [p for p in paths if p.startswith(M) and p.endswith(".sql")]:
        data = raw(path)
        migrations.append({"path": path, "sha256": hashlib.sha256(data).hexdigest(),
                           **{name: sorted(set(re.findall(pattern, data.decode(), re.I)))
                              for name, pattern in PATTERNS.items()}})
    groups = []
    for engine_id, row in engines.items():
        module = row["implementation_module"]
        require(not module or R + module in paths, f"missing registry module: {engine_id}")
        groups.append({
            "engine_id": engine_id,
            "logical_owner": row["logical_owner_key"],
            "baseline_scope": row["observed_scope"],
            "implementation_module": R + module if module else None,
            "reviewed_legacy_bindings": [e for e in legacy.values() if e["canonical_owner"] == engine_id],
            "reviewed_physical_bindings": [e for e in reviewed["physical_bindings"] if e["owner"] == engine_id],
            "proposed_workload_identity": workload.get(engine_id),
            "design_contract": next(e for e in design["engines"] if e["engine_id"] == engine_id),
            "design_events": [e["event_type"] for e in events["event_types"]
                              if e["producer_engine_id"] == engine_id],
            "gates": gates[engine_id]})
    require(len(adapter["adapters"]) == 6 and
            all(not a["runtime_enabled"] and not a["customer_release_approved"] for a in adapter["adapters"]),
            "adapter quarantine changed")
    edges = []
    for edge in workflow["handoffs"]:
        key = (edge["from"], edge["to"])
        require(set(key) <= set(engines) and edge["status"] == "SPEC_ONLY_UNWIRED", "edge boundary changed")
        test, scope = EDGE_EVIDENCE.get(key, (None, "NO_RUNTIME_WITNESS_INDEXED"))
        require(not test or T + test in paths, f"missing evidence source: {test}")
        edges.append({**edge, "bounded_evidence_scope": scope,
                      "test_source": T + test if test else None,
                      "historical_ci": "https://github.com/abc-platform-org/abc-platform/actions/runs/44302271627"
                      if test and sha == BASE else None,
                      "canonical_dispatch_proven": False})
    require(len(edges) == len({(e["from"], e["to"]) for e in edges}) == 16, "edge inventory drift")
    require(all(edge in {(e["from"], e["to"]) for e in edges} for edge in EDGE_EVIDENCE),
            "configured test evidence lost its contract edge")
    return {
        "schema_version": "abc.phase04.ownership-inventory.v1",
        "source_commit": sha, "source_tree": tree,
        "scope": "STATIC_INVENTORY_AND_BOUNDED_EVIDENCE_NOT_ARCHITECTURAL_RATIFICATION",
        "runtime_files": modules, "static_migrations": migrations,
        "declared_physical_bindings": reviewed["physical_bindings"],
        "unresolved_legacy_transport": [e for e in legacy.values() if not e["canonical_owner"]],
        "engines": groups, "workflow_handoffs": edges, "v2_adapter_quarantine": adapter["adapters"],
        "design_events": events["event_types"], "http_inventory": operations,
        "engineering_evidence_reference": G + "ABC_A2_G01_G10_EVIDENCE_RECONCILIATION_v1.json",
        "limits": ["Physical inventory is lexical SQL, not deployed catalog introspection.",
                   "Filename candidates do not assign ownership.",
                   "API matrix and event registry are declared scope, not runtime probes.",
                   "A bounded test is not proof of a canonical v3 edge.",
                   "Owner review on PR #104 is limited; no operational gate is promoted."],
        "canonical_dispatch_authorized": False, "release_authorized": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default=BASE)
    args = parser.parse_args()
    print(json.dumps(build(args.ref), indent=2, sort_keys=True, ensure_ascii=False))
