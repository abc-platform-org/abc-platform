"""Run the locked local models on tracked synthetic inputs. No photo path or network API."""
import argparse
import json
from base64 import b64decode, b64encode
from contextlib import ExitStack
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import subprocess
import sys

import mediapipe as mp
from mediapipe.tasks import python as tasks
from mediapipe.tasks.python import vision
import numpy as np
from segmentation_policy import fuse_masks

HERE = Path(__file__).resolve().parent
LOCK = json.loads((HERE / "model_lock.json").read_text())

def make_segmenter(spec, model_dir, stack):
    data = (model_dir / spec["file"]).read_bytes()
    if sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError("unrecognized model: " + spec["id"])
    opts = vision.ImageSegmenterOptions(
        base_options=tasks.BaseOptions(model_asset_buffer=data, delegate=tasks.BaseOptions.Delegate.CPU),
        output_confidence_masks=True, output_category_mask=False)
    model = stack.enter_context(vision.ImageSegmenter.create_from_options(opts))
    if list(model.labels) != spec["labels"]:
        raise ValueError("unrecognized output label order")
    return model

def geometric_reference_zones(support, locked, alpha):
    """Synthetic geometry proxies: fixed rules use only existing author annotations.

    The part-adjacent band is a roots proxy, not a semantic label on real hair.
    No output, model mask or selected color informs these boundaries.
    """
    hair = support & ~locked & (alpha >= 64)
    result = np.zeros(hair.shape, dtype=np.uint8)
    ys, xs = np.nonzero(support)
    if not len(ys):
        return result
    ymin, ymax = int(ys.min()), int(ys.max())
    xmin, xmax = int(xs.min()), int(xs.max())
    center = (xmin + xmax) / 2
    for y in range(ymin, ymax + 1):
        row = np.flatnonzero(support[y])
        if not len(row):
            continue
        depth = (y - ymin) / max(1, ymax - ymin)
        for x in np.flatnonzero(hair[y]):
            if depth <= .16:
                result[y,x] = 1
            elif depth >= .83:
                result[y,x] = 5
            elif depth <= .42 and abs(x-center) <= .30*(xmax-xmin):
                result[y,x] = 4
            elif x-row[0] <= 18:
                result[y,x] = 2
            elif row[-1]-x <= 18:
                result[y,x] = 3
    return result

def examine(case, models, protected_replay=False, signed_replay=False):
    width, height = case["width"], case["height"]
    rgb_bytes = b64decode(case["rgb"])
    rgb = np.frombuffer(rgb_bytes, dtype=np.uint8).reshape((height, width, 3)).copy()
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    masks = [np.stack([ch.numpy_view().copy().reshape((height, width)) for ch in model.segment(image).confidence_masks])
             for model in models]
    diagnostic, proposal = fuse_masks(*masks)
    support = np.frombuffer(b64decode(case["support"]), dtype=np.uint8).reshape((height, width)) != 0
    locked = np.frombuffer(b64decode(case["locked"]), dtype=np.uint8).reshape((height, width)) != 0
    reference_alpha = np.frombuffer(b64decode(case["matte"]), dtype=np.uint8).reshape((height, width))
    core = reference_alpha >= 150
    row = dict(case=case["name"], input_sha256=sha256(rgb_bytes).hexdigest(), width=width, height=height, **diagnostic)
    if proposal is None:
        return row | {"decision": "WITHHOLD_NO_QUALIFIED_MASK"}
    chosen = proposal["matte"] > 0
    # Oracle hard locks are used only to score, never to improve model output.
    conflict = int(np.count_nonzero(chosen & locked))
    outside = int(np.count_nonzero(chosen & ~support))
    raw = dict(width=width, height=height, rgb=case["rgb"],
               reference=as64(locked.astype(np.uint8) | (support.astype(np.uint8) << 1)),
               **{k: as64(b) for k, b in proposal.items()})
    composed = json.loads(subprocess.check_output(["node", str(HERE / "compose_probe.mjs")], input=json.dumps(raw), text=True))
    coverage = int(np.count_nonzero(chosen & core)) / max(1, int(core.sum()))
    decision = "REVIEW_ONLY" if not conflict and not outside and coverage >= .90 and composed["engine_status"] == "REVIEW_ONLY" else "WITHHOLD_REFERENCE_OR_RENDER_QA"
    row |= {"reference_core_overlap": round(coverage, 4), "proposal_overlaps_reference_locks": conflict,
            "proposal_outside_reference_envelope": outside, **composed, "decision": decision}
    if protected_replay:
        raw["reference_zones"] = as64(geometric_reference_zones(support, locked, reference_alpha))
        raw["source_hash"] = row["input_sha256"]
        row["protected_host_replay"] = json.loads(subprocess.check_output(
            ["node", str(HERE / "protected_probe.mjs")], input=json.dumps(raw), text=True))
    if signed_replay and case["name"] == "light":
        raw["source_hash"] = row["input_sha256"]
        row["signed_review_replay"] = json.loads(subprocess.check_output(
            ["node", str(HERE / "reviewed_probe.mjs")], input=json.dumps(raw), text=True))
    return row

def as64(array):
    return b64encode(array.tobytes()).decode("ascii")

def no_person():
    w = h = 128
    pixels = np.zeros((h, w, 3), dtype=np.uint8)
    pixels[:] = [128, 114, 100]
    zero = np.zeros((h, w), dtype=np.uint8)
    return dict(name="negative-blank", width=w, height=h, rgb=as64(pixels),
                support=as64(zero), matte=as64(zero), locked=as64(zero+1))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--protected-replay", action="store_true",
                        help="also test enforcement using the known synthetic reference locks")
    parser.add_argument("--signed-replay", action="store_true",
                        help="also test reviewer-signed geometry on the pinned light fixture")
    args = parser.parse_args()
    if version("mediapipe") != LOCK["runtime"]["mediapipe"]:
        raise ValueError("unrecognized runtime version")
    cases = json.loads(subprocess.check_output([sys.executable,str(HERE / "portrait_benchmark.py")],text=True))
    with ExitStack() as stack:
        models = [make_segmenter(spec,args.model_dir,stack) for spec in LOCK["models"]]
        rows = [examine(case,models,args.protected_replay,args.signed_replay) for case in [*cases,no_person()]]
    accepted = sum(row["decision"] == "REVIEW_ONLY" for row in rows[:-1])
    negative_rejected = rows[-1]["decision"] == "WITHHOLD_NO_QUALIFIED_MASK"
    protection = {}
    if args.protected_replay:
        evaluated = [row["protected_host_replay"] for row in rows if "protected_host_replay" in row]
        shown = [row for row in evaluated if row["status"] == "REVIEW_ONLY"]
        protection["reference_lock_enforcement_only"] = dict(
            evaluated=len(evaluated), review_only=len(shown), withheld=len(evaluated)-len(shown),
            published=False, automatic_independent_lock_provider_validated=False,
            all_shown_respect_locks=bool(shown) and all(row["changed_locked"]==0 and row["changed_outside"]==0 for row in shown))
    print(json.dumps(dict(scope="CPU_LOCAL_SYNTHETIC_ONLY", runtime=LOCK["runtime"],
        models={s["id"]:s["sha256"] for s in LOCK["models"]}, rows=rows, review_count=accepted,
        negative_rejected=negative_rejected,
        candidate_gate="PASS_SYNTHETIC_ONLY" if accepted == len(rows)-1 and negative_rejected else "NO_GO",
        iphone_observed=False, real_photos_authorized=False, customer_release_authorized=False, **protection),
        ensure_ascii=False,indent=2))

if __name__ == "__main__":
    main()
