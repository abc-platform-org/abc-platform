"""Check pinned candidate provenance offline; never adjudicate rights or approval."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


CATALOG = Path(__file__).with_name("haircut_knowledge.json")
CATALOG_SHA256 = "a8478ef5eac02f76b3512786d81be009dcf8f57a0bf539e6c86d6858b865236d"
SOURCE_MAX = 1024 * 1024
CATALOG_MAX = 16 * 1024


class CatalogError(ValueError):
    """The reviewed catalog cannot be used with this receipt."""


def _read(path, limit):
    if path.is_symlink() or not path.is_file():
        raise OSError("expected a regular local file")
    with path.open("rb") as stream:
        return stream.read(limit + 1)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _snapshot_status(folder, source):
    if folder is None:
        return "SNAPSHOT_NOT_SUPPLIED"
    path = folder / source["filename"]  # never chosen from receipt or CLI input
    if not path.exists() and not path.is_symlink():
        return "SNAPSHOT_MISSING"
    try:
        payload = _read(path, SOURCE_MAX)
    except OSError:
        return "SNAPSHOT_UNREADABLE"
    if len(payload) > SOURCE_MAX:
        return "SNAPSHOT_OVERSIZED"
    if _sha(payload) != source["sha256"]:
        return "SNAPSHOT_DIGEST_MISMATCH"
    return "EXACT_CAPTURE_MATCH"


def audit(report, snapshots=None):
    """Add advisory provenance to a verified synthetic receipt report."""
    try:
        data = _read(CATALOG, CATALOG_MAX)
    except OSError:
        raise CatalogError("KNOWLEDGE_CATALOG_UNAVAILABLE") from None
    if _sha(data) != CATALOG_SHA256:
        raise CatalogError("KNOWLEDGE_CATALOG_DIGEST_MISMATCH")
    catalog = json.loads(data)
    if (catalog["service"] != report["service"]
            or catalog["profile_sha256"] != report["profile_file_sha256"]):
        raise CatalogError("KNOWLEDGE_PROFILE_BINDING_MISMATCH")

    entered = {row["field"] for row in report["checked_inputs"]}
    skipped = set(report["not_required_for_fixture_path"])
    claims = catalog["claims"]
    covered = {field for claim in claims for field in claim["fields"]}
    unsupported = catalog["unsupported_fields"]
    if covered | set(unsupported) != entered | skipped or covered & set(unsupported):
        raise CatalogError("KNOWLEDGE_FIELD_BINDING_MISMATCH")

    sources = {
        source_id: {
            **source,
            "capture_check": _snapshot_status(snapshots, source),
            "approved_for_product": False,
        }
        for source_id, source in catalog["sources"].items()
    }
    return {
        "schema": catalog["schema"],
        "catalog_version": catalog["catalog_version"],
        "catalog_sha256": CATALOG_SHA256,
        "captured_on": catalog["captured_on"],
        "scope": catalog["scope"],
        "status": "BLOCKED_NO_APPROVED_KNOWLEDGE",
        "sources": sources,
        "claims": [
            {
                **claim,
                "reference_state": sources[claim["source"]]["capture_check"],
                "validates_pilot_field_choices": False,
                "approved_for_product": False,
            }
            for claim in claims
        ],
        "unsupported_pilot_fields": [
            {"field": field, "reason": reason, "applicable": field in entered}
            for field, reason in unsupported.items()
        ],
    }
