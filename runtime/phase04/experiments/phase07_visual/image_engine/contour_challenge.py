"""Synthetic-only, pinned-image stress run. Reports counters, never image bytes."""
import argparse
import json
from base64 import b64decode
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path
import subprocess
import sys
import numpy as np

from promotion_gate import BASES, VARIANTS, adjudicate
from validate_segmentation import HERE, LOCK, as64, examine, make_segmenter, no_person

def variant(case, kind):
    # Transform original RGB before inference. A mirror transports all
    # independently authored reference planes with exactly the same mapping.
    if kind not in VARIANTS:
        raise ValueError("unknown variant")
    h, w = case["height"],case["width"]
    result = dict(case, name=f"{case['name']}:{kind}")
    if kind == "ORIGINAL":
        return result
    rgb = np.frombuffer(b64decode(case["rgb"]),dtype=np.uint8).reshape(h,w,3)
    if kind == "MIRROR":
        result["rgb"] = as64(rgb[:,::-1])
        for k in ("support","locked","matte"):
            result[k] = as64(np.frombuffer(b64decode(case[k]),dtype=np.uint8).reshape(h,w)[:,::-1])
    else:
        transformed = rgb.astype(np.float32)
        if kind == "DIM":
            transformed *= .78
        else:
            transformed += np.array([10,3,-6],dtype=np.float32)
        result["rgb"] = as64(np.rint(transformed).clip(0,255).astype(np.uint8))
    return result

def texture_negative():
    case = no_person()
    y,x = np.indices((case["height"],case["width"]))
    value = np.clip(90+34*np.sin(x/2.1+.7*np.sin(y/12))+17*np.sin(y/2.7),0,210)
    pixels = np.stack((value+38,value+18,value),axis=-1).astype(np.uint8)
    return dict(case,name="negative-hairlike-texture",rgb=as64(pixels))

def summary(row):
    # Do not allow the proposal or source buffers into a published receipt.
    keep = ("case","input_sha256","width","height","decision","agreement_iou","proposal_pixels",
            "proposal_overlaps_reference_locks","proposal_outside_reference_envelope",
            "protected_host_replay")
    result = {k:row[k] for k in keep if k in row}
    regions = row.get("protected_host_replay", {}).get("regional", {}).get("rows", [])
    # An optimistic ceiling: even perfect color cannot improve an excluded
    # pixel. This is a diagnostic, not permission to edit locked regions.
    result["proposal_ceiling"] = [
        dict(region=z["region"], eligible=z["eligible"],
             maximum_covered=z["eligible"] - z["locked"] - z["not_proposed"])
        for z in regions
    ]
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model-dir",type=Path,required=True)
    args=p.parse_args()
    if version("mediapipe") != LOCK["runtime"]["mediapipe"]:
        raise ValueError("unrecognized runtime version")
    sources=json.loads(subprocess.check_output([sys.executable,str(HERE/"portrait_benchmark.py")],text=True))
    if tuple(c["name"] for c in sources) != BASES:
        raise ValueError("synthetic source manifest mismatch")
    cases=[variant(c,v) for c in sources for v in VARIANTS]+[no_person(),texture_negative()]
    with ExitStack() as stack:
        models=[make_segmenter(spec,args.model_dir,stack) for spec in LOCK["models"]]
        rows=[summary(examine(c,models,protected_replay=True)) for c in cases]
    report=dict(scope="PINNED_SYNTHETIC_STRESS_ONLY",runtime=LOCK["runtime"],
                model_sha256={s["id"]:s["sha256"] for s in LOCK["models"]},
                rows=rows,verdict=adjudicate(rows))
    print(json.dumps(report,indent=2))

if __name__ == "__main__":
    main()
