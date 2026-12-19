"""WP01 review admission: only live GitHub review and permission state can admit.

Offline checks establish provenance, not independent approval. No receipt-file
or API-origin override is exposed by the executable.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import urllib.request

from validate_phase04_current_baseline import ROOT, MANIFEST, PRIOR, ancestor, git, require

REPO = "abc-platform-org/abc-platform"
PR = 229
REVIEWER_ID = 311761464
REVIEWER = "hypermindedd"
LEDGER = ROOT / "governance/abc_wp01_pr_dispositions.v1.json"
NUMBERS = (73,75,76,93,102,118,119,120,121,122,123,124,130,131,134,135,136,164,165,219)
ORIGINAL_ROW_IDENTITY_SHA256 = "fa58381a775653bc87d7c8a47b1d4ac5398e339c2bd7e05f8775720eb62d295d"
INVENTORY_IDENTITY_SHA256 = "5c49b99f86b705a3aa24a80e67e55b62ac696e7ad203ac79a24d823e7c1ffde3"
DISPOSITIONS = {"EXACT_BYTES", "ORIGINAL_HISTORICAL_REF", "RECOVERED_ADAPTED",
                "RECOVERED_HISTORICAL_VALIDATOR_RELOCATED", "SUPERSEDED_OR_EVOLVED_WITH_REVIEW",
                "HISTORICAL_DISTINCT_SQL_NOT_ACTIVATED"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def blob(revision, path):
    result = subprocess.run(["git", "rev-parse", "--verify", f"{revision}:{path}"],
                            cwd=ROOT, capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def identity_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def public_provenance():
    require(not git("status", "--porcelain", "--untracked-files=all", "--",
                    str(LEDGER.relative_to(ROOT))), "dirty public review index")
    d = json.loads(LEDGER.read_text())
    require(d["schema"] == "abc.wp01.public-review-index.v1" and d["prior_candidate"] == PRIOR
            and ancestor(PRIOR, "HEAD") and d["review_status"] == "PENDING"
            and d["divergent_pr_numbers"] == list(NUMBERS) and d["historical_pr_count"] == 168
            and d["original_file_count"] == 108 and d["pr75_distinct_sql"] == "HISTORICAL_ONLY_NOT_ACTIVATED",
            "public index invalid")
    require(len(d["private_ledger_sha256"]) == 64 and all(c in "0123456789abcdef"
            for c in d["private_ledger_sha256"]), "invalid private ledger digest")
    return d


def provenance(private_ledger):
    require(not git("status", "--porcelain", "--untracked-files=all", "--",
                    str(LEDGER.relative_to(ROOT))), "dirty PR ledger")
    public = public_provenance()
    require(sha(private_ledger) == public["private_ledger_sha256"], "private ledger digest mismatch")
    d = json.loads(private_ledger.read_text())
    require(d["prior_candidate"] == PRIOR and ancestor(PRIOR, "HEAD"), "wrong prior candidate")
    require(d["review_status"] == "PENDING", "source ledger cannot confer review authority")
    inv = d["inventory"]
    require(len(inv) == len({r["number"] for r in inv}) == 168, "inventory incomplete")
    require({r["number"] for r in inv if r["category"] == "DIVERGED"} == set(NUMBERS),
            "divergent PR inventory mismatch")
    require(sum(r["category"] == "ANCESTOR" for r in inv) == 148, "ancestor inventory mismatch")
    require(identity_digest(sorted((r["number"], r["head"], r["category"]) for r in inv))
            == INVENTORY_IDENTITY_SHA256, "historical inventory identity changed")
    heads = {r["number"]: r["head"] for r in inv}
    for r in inv:
        require(ancestor(r["head"], "HEAD") == (r["category"] == "ANCESTOR"), "PR ancestry changed")
    rows = d["rows"]
    require(len(rows) == len({(r["number"], r["path"]) for r in rows}) == 108
            and {r["number"] for r in rows} == set(NUMBERS), "PR-file rows incomplete")
    require(identity_digest(sorted((r["number"], r["path"], r["head"], r["original_blob"]) for r in rows))
            == ORIGINAL_ROW_IDENTITY_SHA256, "historical row identity changed")
    for r in rows:
        require(r["head"] == heads[r["number"]] and blob(r["head"], r["path"]) == r["original_blob"]
                and ancestor(r["head"], r["original_ref"]), "original source object/ref missing")
        require(blob(PRIOR, r["path"]) == r["candidate_blob"], "prior candidate blob drift")
        require(blob("HEAD", r["path"]) == r.get("current_blob", r["candidate_blob"]),
                "current candidate blob drift")
        require(r["disposition"] in DISPOSITIONS and r["rationale"]
                and r["independent_review"] == "PENDING", "invalid engineering disposition")
    hold = [r for r in rows if r["disposition"] == "HISTORICAL_DISTINCT_SQL_NOT_ACTIVATED"]
    require(len(hold) == 1 and hold[0]["number"] == 75 and hold[0]["candidate_blob"] is None
            and blob("HEAD", hold[0]["path"]) is None, "distinct historical SQL hold violated")
    return d


def expected_body():
    return {"schema": "abc.wp01.independent-review.v1", "ledger_sha256": public_provenance()["private_ledger_sha256"],
            "phase04_delta_sha256": sha(MANIFEST),
            "pr_dispositions": {str(n): "ACCEPT" for n in NUMBERS},
            "pr75_distinct_sql": "ACCEPT_HISTORICAL_ONLY_NOT_ACTIVATED"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def api(path):
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "ABC-WP01-review-admission"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request("https://api.github.com/repos/" + REPO + path, headers=headers)
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=20) as response:
        raw = response.read(8_000_001)
        require(len(raw) <= 8_000_000, "API response too large")
        return json.loads(raw)


def open_pr_inventory(fetch, head, ledger):
    expected = {r["number"]: r["head"] for r in ledger["inventory"]}
    expected[PR] = head
    actual = {}
    for page in range(1, 101):
        batch = fetch(f"/pulls?state=open&per_page=100&page={page}")
        require(isinstance(batch, list) and len(batch) <= 100, "invalid PR inventory response")
        for r in batch:
            require(r["number"] not in actual, "duplicate PR inventory entry")
            actual[r["number"]] = r["head"]["sha"]
        if len(batch) < 100:
            require(actual == expected, "live PR inventory changed; reconcile again")
            return
    raise ValueError("PR inventory pagination incomplete")


def review_pages(fetch):
    reviews = []
    for page in range(1, 101):
        batch = fetch(f"/pulls/{PR}/reviews?per_page=100&page={page}")
        require(isinstance(batch, list) and len(batch) <= 100, "invalid review response")
        reviews.extend(batch)
        if len(batch) < 100:
            require(len({r["id"] for r in reviews}) == len(reviews), "duplicated review pages")
            return reviews
    raise ValueError("review pagination incomplete")


def evaluate(fetch, head, body):
    # fetch is injectable for tests only; the executable always uses the live API.
    p = fetch(f"/pulls/{PR}")
    require(p["number"] == PR and p["state"] == "open" and p["head"]["sha"] == head
            and p["head"]["repo"]["full_name"] == REPO and p["base"]["repo"]["full_name"] == REPO,
            "wrong repository, PR state or candidate")
    require(p["user"]["id"] != REVIEWER_ID, "PR author cannot self-approve")
    perm = fetch(f"/collaborators/{REVIEWER}/permission")
    require(perm["user"]["id"] == REVIEWER_ID and perm["user"]["login"] == REVIEWER
            and perm["permission"] in ("write", "admin", "maintain"), "reviewer lacks write authority")
    reviews = review_pages(fetch)
    own = [r for r in reviews if r.get("user") and r["user"]["id"] == REVIEWER_ID]
    decisive = [r for r in own if r["state"] not in ("COMMENTED", "PENDING")]
    require(bool(decisive), "independent review missing")
    require(all(r.get("submitted_at") and type(r["id"]) is int for r in decisive), "invalid review identity")
    latest = max(decisive, key=lambda r: (r["submitted_at"], r["id"]))
    require(latest["user"]["login"] == REVIEWER and latest["state"] == "APPROVED"
            and latest["commit_id"] == head and latest["id"] > 0, "review stale, dismissed or not approved")
    require(json.loads(latest["body"]) == body, "review does not explicitly accept exact 20 PRs and #75 hold")
    # Recheck identity after pagination to reject concurrent head change.
    final = fetch(f"/pulls/{PR}")
    require(final["state"] == "open" and final["head"]["sha"] == head, "PR changed during review check")
    return {"status": "PASS", "review_id": latest["id"], "reviewer": REVIEWER,
            "commit": head, "ledger_sha256": body["ledger_sha256"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("public-provenance", "provenance", "review-template", "independent"))
    p.add_argument("--private-ledger", type=Path)
    args = p.parse_args()
    try:
        if args.mode == "public-provenance":
            public_provenance()
            print("PASS: public review index; private object replay and independent review NOT asserted")
            return
        if args.mode == "review-template":
            print(json.dumps(expected_body(), indent=2, sort_keys=True))
            return
        require(args.private_ledger is not None, "private ledger required; never upload it to public GitHub")
        ledger = provenance(args.private_ledger)
        if args.mode == "provenance":
            print("PASS: 168 historical PR heads, 108 file dispositions; independent review pending/live only")
        else:
            head = git("rev-parse", "HEAD")
            open_pr_inventory(api, head, ledger)
            print(json.dumps(evaluate(api, head, expected_body())))
    except Exception as exc:
        # Avoid printing API credentials or untrusted response payloads.
        print("BLOCKED:", str(exc) if type(exc) is ValueError else type(exc).__name__)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
