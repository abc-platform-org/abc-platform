"""Assemble a single no-network HTML test from pinned synthetic model proposals."""
import argparse
import json
import re
import subprocess
import sys
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from base64 import b64decode, b64encode
from importlib.metadata import version

import numpy as np
import mediapipe as mp

HERE = Path(__file__).resolve().parent
VISUAL = HERE.parent
sys.path.insert(0, str(VISUAL / "image_engine"))
from validate_segmentation import LOCK, make_segmenter
from segmentation_policy import fuse_masks

APP_VERSION = "ABC-L07-DEVICE-QUAL-0.1.0"

def json_safe(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")

def wrapped(name, path, bind, export):
    src = path.read_text(encoding="utf-8")
    imports = re.findall(r"^import [^\n]+$", src, re.M)
    if len(imports) != len(bind):
        raise ValueError("unexpected inline dependency: "+name)
    src = re.sub(r"^import [^\n]+\n", "", src, flags=re.M)
    src = re.sub(r"^export (?=function |const )", "", src, flags=re.M)
    if re.search(r"^\s*(?:export|import)\s", src, re.M) or "</script" in src.lower():
        raise ValueError("unsupported inline code")
    return f"const {name}=(()=>{{\n" + "\n".join(bind) + "\n" + src + "\nreturn {" + ",".join(export) + "};})();"

def prepare(model_dir):
    if version("mediapipe") != LOCK["runtime"]["mediapipe"]:
        raise ValueError("use the pinned model runtime")
    raw_cases = json.loads(subprocess.check_output([sys.executable,str(VISUAL/"image_engine"/"portrait_benchmark.py")],text=True))
    cases = []
    anno = json.loads((VISUAL/"studio_safari"/"cohort"/"light.json").read_text())
    with ExitStack() as stack:
        models = [make_segmenter(spec,model_dir,stack) for spec in LOCK["models"]]
        for row in raw_cases:
            w,h=row["width"],row["height"]
            src=b64decode(row["rgb"])
            rgb=np.frombuffer(src,np.uint8).reshape(h,w,3).copy()
            im=mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb)
            masks=[np.stack([ch.numpy_view().copy().reshape(h,w) for ch in m.segment(im).confidence_masks]) for m in models]
            stats,proposal=fuse_masks(*masks)
            if proposal is None:
                raise ValueError("pinned fixture proposal unexpectedly absent")
            fixture={"id":row["name"],"width":w,"height":h,"sourceHash":sha256(src).hexdigest(),
                     "rgb":row["rgb"],"support":row["support"],"locked":row["locked"],
                     "modelAgreement":stats["agreement_iou"],
                     "proposal":{k:b64encode(v.tobytes()).decode("ascii") for k,v in proposal.items()}}
            if row["name"]=="light":
                bg,face_neck,clothes=anno["protected"]
                fixture["review"]={"envelope":anno["ash_hair"],"regions":{
                  "face":{"status":"protected","polygons":[face_neck]},
                  "neck":{"status":"protected","polygons":[face_neck]},
                  "background":{"status":"protected","polygons":[bg]},
                  "clothes":{"status":"protected","polygons":[clothes]},
                  "scalp_part":{"status":"protected","polygons":anno["ash_part_lock"]}
                }}
            cases.append(fixture)
    return {"version":APP_VERSION,"scope":"PINNED_SYNTHETIC_PRECOMPUTED_MODEL_PROPOSALS",
            "models":{m["id"]:m["sha256"] for m in LOCK["models"]},"fixtures":cases}

def build(model_dir, output):
    lib=VISUAL/"image_engine"
    parts=[
        wrapped("Audit",VISUAL/"live_device"/"engine.mjs",[],["auditOutput"]),
        wrapped("Ash",lib/"ash.mjs",["const {auditOutput}=Audit;"],["ASH_CONTRACT","renderNaturalAsh"]),
        wrapped("Protection",lib/"protected_host.mjs",["const {ASH_CONTRACT,renderNaturalAsh}=Ash;"],["createIndependentLockHost","LOCK_DOMAINS"]),
        wrapped("Reviewed",lib/"reviewed_acquisition.mjs",["const {createIndependentLockHost,LOCK_DOMAINS}=Protection;"],["createReviewedAcquisition","REVIEW_CONTRACT"])
    ]
    parts.append((HERE/"qualification.js").read_text())
    body="\n".join(parts)
    if "</script" in body.lower():
        raise ValueError("unexpected script terminator")
    template=(HERE/"index.html").read_text()
    html=template.replace("<!--PAYLOAD-->",'<script type="application/json" id="data">'+json_safe(prepare(model_dir))+"</script>")
    html=html.replace("<!--CODE-->","<script>\n"+body+"\n</script>")
    output.write_text(html,encoding="utf-8")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model-dir",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    build(args.model_dir,args.out)
