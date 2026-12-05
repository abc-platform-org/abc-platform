"""Compare the visible S13 locator in two saved OCC1273 captures, reference only."""
from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unicodedata

MAX_CAPTURE = 5_000_000
OFFICIAL_MAP = "https://occupational-maps.skillsengland.education.gov.uk/maps/occupation/OCC1273"
VERSION_LINK = "https://skillsengland.education.gov.uk/apprenticeships/st1273-v1-0"
TRIAGE = (Path(__file__).resolve().parents[4] /
          "governance/abc_phase06_haircut_source_rights_triage.v1.review.json")
BOUNDARIES = {
    "historical_snapshot_replaced":False,"historical_equivalence_established":False,
    "rights_approved":False,"professional_use_approved":False,
    "eng05_ingestion_authorized":False,"eng06_dispatch_authorized":False,
    "customer_release_authorized":False,
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def normal(txt):
    return " ".join(unicodedata.normalize("NFC",txt).split())


class Locator(HTMLParser):
    """Only an explicit visible S13-labeled DIV row, not embedded JSON."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.omit = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if self.omit:
            return
        if tag in {"script","style","template","noscript"}:
            self.omit = tag
        elif tag in {"div","span"}:
            attrs = dict(attrs)
            hidden = ((self.stack and self.stack[-1]["hidden"]) or
                      "hidden" in attrs or attrs.get("aria-hidden")=="true")
            self.stack.append({"tag":tag,"text":[],"label":False,"hidden":bool(hidden)})

    def handle_endtag(self, tag):
        if self.omit:
            if tag == self.omit:
                self.omit = None
            return
        if tag not in {"div","span"} or not self.stack or self.stack[-1]["tag"] != tag:
            return
        element = self.stack.pop()
        if element["hidden"]:
            return
        txt = normal("".join(element["text"]))
        if self.stack:
            parent = self.stack[-1]
            if tag == "span":
                parent["text"].append(" "+txt+" ")
                if txt == "S13:" and parent["tag"] == "div":
                    parent["label"] = True
        if tag == "div" and element["label"]:
            if not txt.startswith("S13: "):
                raise ValueError("ambiguous S13 locator")
            self.rows.append(normal(txt[5:]))

    def handle_data(self, data):
        if not self.omit and self.stack and not self.stack[-1]["hidden"]:
            self.stack[-1]["text"].append(data)


def inspect(raw):
    if len(raw) > MAX_CAPTURE:
        raise ValueError("capture exceeds local bound")
    parser = Locator()
    parser.feed(raw.decode("utf-8",errors="strict"))
    parser.close()
    if len(parser.rows) != 1 or not 10 <= len(parser.rows[0]) <= 400:
        raise ValueError("exactly one explicit S13 row required")
    return {"raw_sha256":sha(raw),"bytes":len(raw),
            "locator_sha256":sha(parser.rows[0].encode("utf-8"))}


def take(path):
    with path.open("rb") as f:
        return f.read(MAX_CAPTURE+1)


def compare(a,b,*,historical_sha256):
    if not isinstance(historical_sha256,str) or not re.fullmatch(r"[a-f0-9]{64}",historical_sha256):
        raise ValueError("invalid prior capture pin")
    first, second = inspect(a),inspect(b)
    agree = first["locator_sha256"] == second["locator_sha256"]
    return {"schema":"abc.phase06.occ1273-locator-recapture.v1.review",
            "scope":"REFERENCE_ONLY_NO_ACTIVATION",
            "public_source":OFFICIAL_MAP,"version_record":VERSION_LINK,"locator":"S13",
            "historical_pin":historical_sha256,"capture_pair":[first,second],
            "raw_captures_match":first["raw_sha256"] == second["raw_sha256"],
            "current_locator_fingerprints_match":agree,
            "historical_pin_matches_latest_capture":historical_sha256 == second["raw_sha256"],
            "diagnosis":("CURRENT_LOCATOR_CANDIDATE_CONSISTENT" if agree
                         else "CURRENT_LOCATOR_CHANGED_REVIEW_REQUIRED"),
            **BOUNDARIES}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("first",type=Path)
    p.add_argument("second",type=Path)
    args = p.parse_args()
    try:
        source=json.loads(TRIAGE.read_text())["sources"]["GB-ST1273"]
        if source["source_url"] != OFFICIAL_MAP:
            raise ValueError("source origin changed")
        report=compare(take(args.first),take(args.second),
                       historical_sha256=source["expected_sha256"])
    except (OSError,ValueError,KeyError,RecursionError):
        p.exit(2,"Rejected: unreadable, oversized or ambiguous OCC1273 capture\n")
    print(json.dumps(report,sort_keys=True,indent=2))
    return 3  # A reference report is never a professional authorization.


if __name__ == "__main__":
    raise SystemExit(main())
