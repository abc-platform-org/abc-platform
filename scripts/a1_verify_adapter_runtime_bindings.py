"""Fail-closed static evidence for six A1 adapter runtime bindings.

A conceptual registry edge is not evidence of a physical producer/consumer.
Never infer operational authorization from matching engine numbers.
"""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REGISTRY=ROOT/"governance/abc_v2_to_19_adapters.v0.review.json"
MIGRATIONS=ROOT/"runtime/phase04/migrations"
RUNTIME=ROOT/"runtime/phase04/abc_foundation"

def validate_migration_sequence(sql_files):
    expected = [f"{i:04d}" for i in range(1, len(sql_files) + 1)]
    found = [path.name.split("_", 1)[0] for path in sql_files]
    if len(found) < 31 or found != expected:
        raise ValueError("A1 migration IDs are missing, duplicated, or out of order")
    if sql_files[30].name != "0031_a1_six_adapter_bridge_quarantine.sql":
        raise ValueError("A1 migration 0031 quarantine anchor changed")


def build():
    registry=json.loads(REGISTRY.read_text())
    sql_files=sorted(MIGRATIONS.glob("*.sql"))
    # Require contiguous append-only IDs and preserve the 0031 quarantine anchor.
    validate_migration_sequence(sql_files)
    sources=[*sql_files,*sorted(RUNTIME.rglob("*.py"))]
    records=[]
    for adapter in registry["adapters"]:
        key=adapter["adapter_id"]
        occurrences=[]
        for source in sources:
            for line_no,line in enumerate(source.read_text(encoding="utf-8").splitlines(),1):
                if key in line:
                    occurrences.append({"file":str(source.relative_to(ROOT)),
                                        "line":line_no,"text":line.strip()[:240]})
        # No callsite is verified by a mere string match. Require explicit
        # separately-reviewed source and destination bindings.
        records.append({"adapter_id":key,"source_engine":adapter["source_engine"],
                        "target_engine":adapter["target_engine"],
                        "literal_references":occurrences,
                        "producer_write_callsite":"UNVERIFIED",
                        "consumer_read_callsite":"UNVERIFIED",
                        "source_table_or_queue":"UNVERIFIED",
                        "target_table_or_queue":"UNVERIFIED",
                        "service_principal":"UNVERIFIED",
                        "wire_schema":"UNVERIFIED",
                        "live_route":False})
    if len(records) != 6 or len({r["adapter_id"] for r in records}) != 6:
        raise ValueError("A1 review requires six distinct adapter IDs")
    # Quarantine storage is never proof of live engine routes.
    bridge_sql=(MIGRATIONS/"0031_a1_six_adapter_bridge_quarantine.sql").read_text()
    for table in ("a1_bridge_registry","a1_bridge_legacy","a1_bridge_shadow"):
        if "CREATE TABLE IF NOT EXISTS abc." + table not in bridge_sql:
            raise ValueError(f"missing quarantine table: {table}")
    for forbidden in ("enabled boolean NOT NULL DEFAULT true",
                      "dispatch_authorized boolean NOT NULL DEFAULT true",
                      "customer_release_approved boolean NOT NULL DEFAULT true"):
        if forbidden in bridge_sql:
            raise ValueError("quarantine defaults must not enable execution or release")
    if (any(a.get("runtime_enabled") is not False for a in registry["adapters"])
            or registry.get("live_dispatch_enabled") is not False
            or registry.get("customer_release_approved") is not False):
        raise ValueError("A1 quarantine or release boundary changed")
    return {"classification":"STATIC_SOURCE_ONLY_NOT_RUNTIME_PROOF",
            "migration_count":len(sql_files),"adapters":records,
            "complete_verified_runtime_bindings":0,"a1_closure_authorized":False}

if __name__=="__main__":
    print(json.dumps(build(),indent=2,sort_keys=True))
