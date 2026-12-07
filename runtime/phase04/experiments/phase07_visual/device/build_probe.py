"""Bundle exact local Stage 07 fixtures, not live image processing, in one HTML."""
import argparse
import base64
import json
import subprocess
from pathlib import Path

from PIL import Image

from abc_foundation.synthetic_capture_quality import _measure, _sample
from abc_foundation.synthetic_preview_visual import (
    PALETTES,
    PROFILE,
    SIZE,
    calibration_masks,
    png_bytes,
    render_calibration,
)

HERE = Path(__file__).resolve().parent
BASELINE = "1d5be4cc10f9f6ce48a882eb769a60ca56307e84"
PROBE_VERSION = "ABC-L07-DEVICE-0.1.0"


def encode(image):
    """Keep every input bundled; the device never needs a network request."""
    return "data:image/png;base64," + base64.b64encode(png_bytes(image)).decode("ascii")


def manifest():
    editable, protected = calibration_masks()
    sources, cases = {}, {}
    for fixture in ("REFERENCE", "REFERENCE_ALT"):
        source = _sample(fixture).convert("RGB")
        sources[fixture] = encode(source)
        for variant in PALETTES:
            rendered = render_calibration(source.tobytes(), variant)
            cases[f"{fixture}:{variant}"] = {
                "fixture": fixture,
                "image": encode(Image.frombytes("RGB", SIZE, rendered.pixels)),
                "expected": [rendered.changed_inside, 0, 0],
                "decision": "REVIEW_ONLY",
            }

    # Render a protected-pixel corruption control, but never expose it as a result.
    source = _sample("REFERENCE").convert("RGB")
    normal = render_calibration(source.tobytes())
    invalid = Image.frombytes("RGB", SIZE, normal.pixels)
    point = (100, 170)
    r, g, b = source.getpixel(point)
    invalid.putpixel(point, ((r + 1) % 256, g, b))
    cases["PROTECTED_CONTROL"] = {
        "fixture": "REFERENCE",
        "image": encode(invalid),
        "expected": [normal.changed_inside, 1, 1],
        "decision": "REJECTED",
    }
    intake = {}
    for fixture in ("LOW_LIGHT", "SOFT_FOCUS", "TOO_SMALL", "OVEREXPOSED"):
        report = _measure(fixture)
        if report["status"] != "RETAKE_REQUIRED":
            raise RuntimeError(f"expected a retake for fixture {fixture}")
        intake[fixture] = {"decision": report["status"], "issues": report["issues"]}
    return {
        "baseline": BASELINE,
        "version": PROBE_VERSION,
        "profile": PROFILE,
        "size": list(SIZE),
        "masks": [encode(editable), encode(protected)],
        "sources": sources,
        "cases": cases,
        "intake": intake,
    }


def verify_engine_snapshot():
    """Reject drift in shipped engine modules rather than mislabeling the baseline."""
    root = HERE.parents[4]
    command = ["git", "-C", str(root), "diff", "--quiet", BASELINE, "--", "runtime/phase04/abc_foundation"]
    subprocess.run(command, check=True)
    # Include staged changes as well as changes between committed trees.
    subprocess.run(
        ["git", "-C", str(root), "diff", "--cached", "--quiet", BASELINE, "--", "runtime/phase04/abc_foundation"],
        check=True,
    )


def build():
    verify_engine_snapshot()
    template = (HERE / "probe.html").read_text(encoding="utf-8")
    script = (HERE / "probe.js").read_text(encoding="utf-8")
    data = json.dumps(manifest(), ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return template.replace("@@MANIFEST@@", data.replace("<", "\\u003c")).replace("@@SCRIPT@@", script)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(build(), encoding="utf-8")
