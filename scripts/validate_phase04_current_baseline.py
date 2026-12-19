"""Verify the reconciled Phase04 source delta; provenance is not approval."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASE = "96a19c76b00e74656892fc08f6a3814a683e73d7"
PRIOR = "455f50354f2b433fa8c533f67a30a20d3c7c1025"
HISTORICAL = "982b4171c19e4ab538818072da8074c9ef0aee41"
SCOPE = ("runtime", "contracts", "prototypes", ".github/workflows")
MANIFEST = ROOT / "governance/abc_wp01_phase04_source_delta.v1.json"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def ancestor(old, new):
    return subprocess.run(["git", "merge-base", "--is-ancestor", old, new],
                          cwd=ROOT, check=False).returncode == 0


def delta(old, new):
    raw = subprocess.check_output(["git", "diff", "--raw", "--no-abbrev",
                                   "--no-renames", "-z", old, new, "--", *SCOPE], cwd=ROOT)
    tokens = raw.decode("utf-8").split("\0")
    require(tokens[-1] == "" and len(tokens) % 2 == 1, "invalid raw Git delta")
    rows = []
    for meta, path in zip(tokens[0:-1:2], tokens[1:-1:2]):
        old_mode, new_mode, old_blob, new_blob, status = meta[1:].split()
        rows.append(dict(path=path, status=status, old_mode=old_mode, new_mode=new_mode,
                         old_blob=old_blob, new_blob=new_blob))
    return rows


def expected():
    return {"schema": "abc.wp01.phase04-source-delta.v1",
            "historical_baseline": BASE, "historical_audit_commit": HISTORICAL,
            "reconciled_source_commit": PRIOR, "scope": list(SCOPE),
            "authority": "PROVENANCE_ONLY_REVIEW_REQUIRED", "changes": delta(BASE, PRIOR)}


def verify():
    require(ancestor(BASE, PRIOR) and ancestor(HISTORICAL, PRIOR) and ancestor(PRIOR, "HEAD"),
            "baseline ancestry broken")
    require(not git("status", "--porcelain", "--untracked-files=all", "--", *SCOPE,
                    str(MANIFEST.relative_to(ROOT))), "dirty source or manifest")
    recorded = json.loads(MANIFEST.read_text())
    require(recorded == expected(), "recorded historical delta differs from Git objects")
    require(delta(PRIOR, "HEAD") == [], "unreconciled new Phase04 source drift")
    require(delta(BASE, "HEAD") == recorded["changes"], "current delta differs from manifest")
    print(json.dumps({"status": "PASS", "scope": "PROVENANCE_ONLY",
                      "paths": len(recorded["changes"]), "head": git("rev-parse", "HEAD"),
                      "manifest_sha256": hashlib.sha256(MANIFEST.read_bytes()).hexdigest()}))


if __name__ == "__main__":
    verify()
