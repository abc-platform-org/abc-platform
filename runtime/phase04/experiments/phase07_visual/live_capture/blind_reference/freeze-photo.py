"""Rebuild the exact review PNG from the pinned licensed original, offline."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageOps

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("cohort", type=Path)
p.add_argument("case")
p.add_argument("original", type=Path)
p.add_argument("out", type=Path)
a = p.parse_args()
m = json.loads(a.cohort.read_text())
c = next(x for x in (m["cases"] + m["controls"]) if x["id"] == a.case)
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
if sha(a.original) != c["originalSha256"]:
    raise SystemExit("incorrect original; do not update the frozen manifest")
with Image.open(a.original) as original:
    im = ImageOps.exif_transpose(original).convert("RGB")
im.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
if im.size != (c["width"], c["height"]):
    raise SystemExit("shape mismatch")
with a.out.open("xb") as f:
    im.save(f, format="PNG")
if sha(a.out) != c["photoSha256"]:
    a.out.unlink()
    raise SystemExit("derived PNG digest mismatch; match the recorded Pillow version")
