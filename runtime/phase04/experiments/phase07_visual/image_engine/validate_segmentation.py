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

def examine(case, models):
    width, height = case["width"], case["height"]
    rgb_bytes = b64decode(case["rgb"])
    rgb = np.frombuffer(rgb_bytes, dtype=np.uint8).reshape((height, width, 3)).copy()
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    masks = [np.stack([ch.numpy_view().copy().reshape((height, width)) for ch in model.segment(image).confidence_masks])
             for model in models]
    diagnostic, proposal = fuse_masks(*masks)
    support = np.frombuffer(b64decode(case["support"]), dtype=np.uint8).reshape((height, width)) != 0
    locked = np.frombuffer(b64decode(case["locked"]), dtype=np.uint8).reshape((height, width)) != 0
    core = np.frombuffer(b64decode(case["matte"]), dtype=np.uint8).reshape((height, width)) >= 150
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
    return row | {"reference_core_overlap": round(coverage, 4), "proposal_overlaps_reference_locks": conflict,
                  "proposal_outside_reference_envelope": outside, **composed, "decision": decision}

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
    args = parser.parse_args()
    if version("mediapipe") != LOCK["runtime"]["mediapipe"]:
        raise ValueError("unrecognized runtime version")
    cases = json.loads(subprocess.check_output([sys.executable,str(HERE / "portrait_benchmark.py")],text=True))
    with ExitStack() as stack:
        models = [make_segmenter(spec,args.model_dir,stack) for spec in LOCK["models"]]
        rows = [examine(case,models) for case in [*cases,no_person()]]
    accepted = sum(row["decision"] == "REVIEW_ONLY" for row in rows[:-1])
    negative_rejected = rows[-1]["decision"] == "WITHHOLD_NO_QUALIFIED_MASK"
    print(json.dumps(dict(scope="CPU_LOCAL_SYNTHETIC_ONLY", runtime=LOCK["runtime"],
        models={s["id"]:s["sha256"] for s in LOCK["models"]}, rows=rows, review_count=accepted,
        negative_rejected=negative_rejected,
        candidate_gate="PASS_SYNTHETIC_ONLY" if accepted == len(rows)-1 and negative_rejected else "NO_GO",
        iphone_observed=False, real_photos_authorized=False, customer_release_authorized=False),
        ensure_ascii=False,indent=2))

if __name__ == "__main__":
    main()
