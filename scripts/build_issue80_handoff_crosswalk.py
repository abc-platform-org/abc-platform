"""Produce a review-only crosswalk from the pinned ABC workflow and local evidence."""
import argparse
import ast
import hashlib
import json
from pathlib import Path

from build_phase04_ownership_audit import build as build_inventory
from build_phase04_ownership_audit import git

BASE = "141253d440d3c80da4a22aceac666f6222441980"
G = "governance/"
T = "runtime/phase04/tests/"
R = "runtime/phase04/abc_foundation/"
F = "abc_issue80_handoff_crosswalk.v1.review.json"
WORKFLOW = G + "abc_workflow_19.v0.review.json"
REGISTRY = G + "abc_engine_registry_19.v0.review.json"
LEGACY = G + "abc_legacy_namespace_reconciliation.v1.json"
ADAPTERS = G + "abc_v2_to_19_adapters.v0.review.json"
SCHEMA = "contracts/review/engine19_handoff.v0.schema.json"
HISTORICAL_INVENTORY = G + "abc_phase04_ownership_inventory.v1.review.json"
E82 = T + "test_issue82_eng06_correlated_boundary.py"
EDGE_TEST = T + "test_engine_handoff_ownership_review.py"
OWNERS = {
    "ENG-04": "BEAUTY_ANALYSIS",
    "ENG-05": "KNOWLEDGE_ONTOLOGY",
    "ENG-06": "DECISION_RECOMMENDATION",
    "ENG-07": "LOOK_SPECIFICATION",
    "ENG-13": "SERVICE_FEASIBILITY",
    "ENG-14": "SAFETY_POLICY",
    "ENG-15": "TECHNICAL_PLANNING",
    "ENG-16": "SPECIALIST_VALIDATION",
    "ENG-19": "OPPORTUNITY_AUTOMATION",
}
# Only these bounded links are under review; the complete graph stays authoritative.
EDGES = (
    ("ENG-04","ENG-05","BEAUTY_ANALYSIS_REPORT","BOUNDED_LEGACY_REVIEW",
     ("GATE_P0_CONSENT",),E82,"assert_entry_to_review_trace",
     ("CURRENT_PURPOSE_CONSENT","OBSERVATION_LINEAGE_ONLY","PRESERVE_UNKNOWN")),
    ("ENG-05","ENG-06","PROFESSIONAL_KNOWLEDGE_BUNDLE","BLOCKED_WITH_MANUAL_FIXTURE_REVIEW",
     ("GATE_P2_DECISION",),E82,"test_existing_artifact_yields_only_a_blocked_receipt_in_a_separate_process",
     ("SAME_ANALYSIS_DIGEST","CURRENT_SIGNED_KNOWLEDGE","RIGHTS_AND_APPLICABILITY","INDEPENDENT_ENG14")),
    ("ENG-06","ENG-07","AUDITABLE_RECOMMENDATION_DECISION","CONTRACT_PREFLIGHT_ONLY",
     ("GATE_P2_DECISION",),EDGE_TEST,"test_eng07_denies_blocked_review_only_and_version_mutations",
     ("DECISION_NOT_BLOCKED","SAME_VALIDATED_KNOWLEDGE","NO_LEGACY_PROJECTION")),
    ("ENG-13","ENG-15","EVIDENCE_GATED_FEASIBILITY_REPORT","DESIGN_ONLY_NO_EXECUTION_WITNESS",
     ("GATE_P3_SELECTED_LOOK_LOCK","GATE_P4_TECHNICAL_SOP"),None,None,
     ("LOCKED_LOOK_REVISION","CURRENT_FEASIBILITY","EXACT_SIGNED_SOP","CURRENT_SPECIALIST_CAPABILITY")),
    ("ENG-15","ENG-16","SPECIALIST_REVIEWABLE_TECHNICAL_PLAN","DESIGN_ONLY_NO_EXECUTION_WITNESS",
     ("GATE_P4_TECHNICAL_SOP",),None,None,
     ("PLAN_FOR_SEPARATE_HUMAN_REVIEW","SAME_LOOK_FEASIBILITY_AND_SOP","NO_AUTO_TREATMENT")),
)
STOP = {
    "BLOCKED": "INTERNAL_EVIDENCE_ONLY",
    "BLOCKED_PENDING_AUTHORITY": "INTERNAL_EVIDENCE_ONLY",
    "BLOCKED_PROFESSIONAL_SOURCE": "INTERNAL_EVIDENCE_ONLY",
    "REVIEW_ONLY": "INTERNAL_EVIDENCE_ONLY",
    "REVIEW_ONLY_UNWIRED": "INTERNAL_EVIDENCE_ONLY",
    "CONTRACT_PREFLIGHT_ONLY": "NO_DISPATCH",
    "UNKNOWN_VERSION": "REJECT",
    "STALE_OR_REVOKED_SCOPE": "REJECT",
}
PRIOR_SCOPE = "MAPPING_AND_REVIEW_CONTRACT_ONLY"
CANDIDATE_SCOPE = "PROPOSED_FOR_EXACT_REVISION_REVIEW_NO_RUNTIME_AUTHORITY"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def need(condition, message):
    if not condition:
        raise ValueError(message)


def build():
    inventory = build_inventory(BASE)

    def raw(path):
        return git("show", f"{BASE}:{path}")

    def read(path):
        return json.loads(raw(path))

    workflow, registry, legacy, adapters, schema, old = map(
        read, (WORKFLOW, REGISTRY, LEGACY, ADAPTERS, SCHEMA, HISTORICAL_INVENTORY))
    by_owner = {row["engine_id"]: row for row in registry["engines"]}
    need(registry["future_protocol_executable"] is False
         and registry["customer_release_approved"] is False, "registry approval drift")
    for k, value in OWNERS.items():
        need(by_owner[k]["logical_owner_key"] == value, f"canonical owner drift: {k}")
    schema_fields = schema["properties"]
    need(all(schema_fields[k]["const"] is False for k in
             ("execution_authorized","customer_release_approved")), "schema authority drift")
    need(schema_fields["status"]["const"] == "CANDIDATE_FOR_EXTERNAL_AUTHORIZATION",
         "candidate status drift")
    routes = {(r["from"],r["to"]):r for r in workflow["handoffs"]}
    gates = {r["gate_id"]:r for r in workflow["required_policy_gates"]}
    edges = []
    for source,target,artifact,status,gate_ids,path,method,extra in EDGES:
        r=routes[(source,target)]
        need(r["artifact"]==artifact==by_owner[source]["canonical_output"]
             and r["status"]=="SPEC_ONLY_UNWIRED", "canonical edge ownership or schema drift")
        need(set(r["scope_keys"]) <= set(schema["required"]), "scope key missing from review schema")
        needed_gates=[gates[k] for k in gate_ids]
        need(all(g["verification_status"]=="UNPROVISIONED" and g["skip_allowed"] is False
                 for g in needed_gates), "gate approval is not review evidence")
        witness=None
        if path:
            blob=raw(path)
            names={n.name for n in ast.walk(ast.parse(blob)) if isinstance(n,ast.FunctionDef)}
            need(method in names, "evidence method is absent from pinned tree")
            witness={"path":path,"symbol":method,"file_sha256":digest(blob),
                     "kind":"LOCAL_FIXTURE_OR_PREFLIGHT_NOT_MANAGED"}
        edges.append({"from":source,"to":target,"artifact":artifact,
                      "wire_contract":r["contract_version"],"scope_keys":r["scope_keys"],
                      "canonical_guards":r["required_guards"],"review_requirements":list(extra),
                      "policy_prerequisites":needed_gates,"witness":witness,
                      "observed_status":status,"runtime_dispatch_authorized":False})
    bindings=legacy["entries"]
    transport=[x for x in bindings if x["historical_role"]=="REVIEW_TRANSPORT"]
    need(len(transport)==3 and all(x["canonical_owner"] is None
                                  and x["migration_status"]=="LEGACY_TRANSPORT_ONLY"
                                  for x in transport), "historical transport cannot own automation")
    adapter=next(a for a in adapters["adapters"] if a["adapter_id"]=="A06_TO_15_PLAN_CANDIDATE")
    need(adapter["source_engine"]=="ENG-06" and adapter["target_engine"]=="ENG-15"
         and adapter["source_role"]=="TECHNICAL_PLANNING_INTELLIGENCE", "legacy plan owner drift")
    need(len(adapters["adapters"])==6 and all(a["migration_status"]=="UNMIGRATED"
         and a["runtime_enabled"] is False and a["customer_release_approved"] is False
         for a in adapters["adapters"]), "legacy adapter must remain quarantined")
    current={r["path"] for r in inventory["runtime_files"]}
    previous={r["path"] for r in old["runtime_files"]}
    delta=R+"eng02_conflict_review.py"
    need(current-previous=={delta} and not previous-current,"review inventory delta must be adjudicated")
    entry=next(r for r in inventory["runtime_files"] if r["path"]==delta)
    need(entry["filename_candidate_not_ownership"]=="ENG-02","new review module role drift")
    need("eng02_conflict_review" in raw(R+"eng02_consultation.py").decode(),"local integration anchor missing")
    return {
        "schema_version":"abc.issue80.handoff-crosswalk.v1.review",
        "status":CANDIDATE_SCOPE,
        "source_commit":BASE,"source_tree":inventory["source_tree"],
        "source_files":{p:digest(raw(p)) for p in (WORKFLOW,REGISTRY,LEGACY,ADAPTERS,SCHEMA)},
        "prior_review":{"pr":104,"commit":"fb70aa39bcc6e5cbd92d989aca6e06b7d4ae8a50",
                        "decision_url":"https://github.com/abc-platform-org/abc-platform/issues/80#issuecomment-7003332321",
                        "scope":PRIOR_SCOPE,"applies_to_this_sha":False},
        "current_review":{"architecture_approval":None,"independent_security_approval":None,
                          "professional_source_approval":None},
        "owners":{k:{f:by_owner[k][f] for f in
                    ("logical_owner_key","canonical_output","implementation_module","port_status")}
                  for k in OWNERS},
        "inventory":{"counts":{k:len(inventory[k]) for k in
                        ("runtime_files","static_migrations","engines","workflow_handoffs",
                         "http_inventory","design_events","v2_adapter_quarantine")},
                     "historical_inventory":HISTORICAL_INVENTORY,
                     "added_runtime_file":{"path":delta,"sha256":digest(raw(delta)),
                                          "proposal":"ENG-02_SYNTHETIC_CONFLICT_REVIEW_ONLY",
                                          "reviewed_runtime_ownership":False},
                     "module_rows_without_registry_or_review_binding":sum(
                         not x["canonical_registry_bindings"] and not x["legacy_binding"]
                         for x in inventory["runtime_files"]),
                     "classification_limit":"NOT_A_LIST_OF_UNOWNED_CAPABILITIES"},
        "legacy_transport":transport,
        "technical_plan_adapter":{"mapping":adapter,"source_protocol":adapters["source_protocol"],
                                  "target_protocol":adapters["target_protocol"],
                                  "output_status":"REVIEW_ONLY_UNWIRED","implicit_routing":False},
        "edges":edges,"operational_disposition_by_state":STOP,
        "eng01_role":"ORCHESTRATION_AND_STATE_CAS",
        "eng14_role":"INDEPENDENT_CURRENT_POLICY_NOT_PRODUCER_SELF_ATTESTATION",
        "managed_canonical_execution_proven":False,"runtime_dispatch_authorized":False,
        "professional_plan_authorized":False,"customer_release_approved":False,
    }


def render():
    return json.dumps(build(),sort_keys=True,indent=2,ensure_ascii=False)+"\n"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    result=render()
    if args.check:
        path=Path(__file__).resolve().parents[1]/G/F
        need(path.read_text()==result,"review crosswalk differs from pinned source")
        print("PASS: deterministic Issue #80 crosswalk; no authority or dispatch")
    else:
        print(result,end="")


if __name__ == "__main__":
    main()
