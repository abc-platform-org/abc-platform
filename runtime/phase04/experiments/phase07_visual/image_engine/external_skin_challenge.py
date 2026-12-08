"""Offline evaluation of out-of-domain scalp-color preflight; no image outputs."""
import argparse
from base64 import b64decode
from contextlib import ExitStack
from hashlib import sha256
from importlib.metadata import version
import io
import json
from pathlib import Path
import subprocess
import sys
import numpy as np
from PIL import Image
from portrait_presence_gate import face_presence
from strand_independent_set import cohort,load_sources
from strand_learned import fit_score,rgb_features,zero_false_calibration
from segmentation_policy import fuse_masks
from validate_segmentation import HERE,LOCK,make_segmenter
import mediapipe as mp
from mediapipe.tasks import python as tasks
from mediapipe.tasks.python import vision

SOURCE_COMMIT="41142ef9fd04159fcca9606890c74b42d4decddd"
MODEL_HASH="b4578f35940bf5a1a655214a1cce5cab13eba73c1297cd78e1a04c2380b0152f"

def official_frames(root):
    # Only the official example gallery and its fixed commit. No medical/real-person photo input.
    commit=subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
    if commit!=SOURCE_COMMIT:raise ValueError("unpinned source revision")
    read=lambda rel:subprocess.check_output(["git","-C",str(root),"show",f"{SOURCE_COMMIT}:{rel}"])
    meta=json.loads(read("docs/metadata.json"))["images"]
    chosen={}
    for row in sorted(meta,key=lambda r:r["filename"]):chosen.setdefault(row["skin"],row)
    if len(chosen)!=17:raise ValueError("external sample manifest mismatch")
    for key,row in sorted(chosen.items()):
        raw=read("docs/images/"+row["filename"])
        with Image.open(io.BytesIO(raw)) as im:
            if im.size!=(1024,1024):raise ValueError("external dimensions changed")
            rgb=np.asarray(im.convert("RGB").resize((320,320),Image.Resampling.LANCZOS)).copy()
        yield row["filename"],rgb,sha256(raw).hexdigest()

def detect(c,rgb):
    im=mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb)
    candidates=[]
    for d in c.detect(im).detections:
        b=d.bounding_box
        candidates.append(dict(x=b.origin_x,y=b.origin_y,w=b.width,h=b.height,
             confidence=float(d.categories[0].score),points=[(float(k.x),float(k.y)) for k in d.keypoints]))
    return im,face_presence(candidates,rgb.shape[1],rgb.shape[0])

def frozen_learned(src):
    dev,cal=cohort("train",src),cohort("calibrate",src)
    x=[rgb_features(r["rgb"])[r["region"]] for r in dev]
    m=fit_score(np.concatenate([a.reshape(-1,a.shape[-1]) for a in x]),
                np.concatenate([r["truth"].ravel()==255 for r in dev]))
    cutoff=zero_false_calibration([(m.scores(rgb_features(r["rgb"])[r["region"]]),r["truth"]==255) for r in cal])
    digest=sha256(np.concatenate([m.center,m.scale,m.weight,[cutoff]]).astype("<f8").tobytes()).hexdigest()
    prev=json.loads((HERE/"strand-heldout.synthetic.v1.json").read_text())
    if digest!=prev["model_sha256"]:raise ValueError("learned baseline drift")
    return m,cutoff,digest

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model-dir",type=Path,required=True)
    p.add_argument("--official-ssynth-checkout",type=Path,required=True)
    args=p.parse_args()
    if version("mediapipe")!=LOCK["runtime"]["mediapipe"]:raise ValueError("runtime drift")
    face_bytes=(args.model_dir/"blaze_face_short_range.tflite").read_bytes()
    if sha256(face_bytes).hexdigest()!=MODEL_HASH:raise ValueError("face model drift")
    opt=vision.FaceDetectorOptions(base_options=tasks.BaseOptions(model_asset_buffer=face_bytes,
        delegate=tasks.BaseOptions.Delegate.CPU),min_detection_confidence=.5)
    src=load_sources()
    learned,cutoff,classifier_digest=frozen_learned(src)
    negatives=[];positives=[]
    with ExitStack() as stack:
        detector=stack.enter_context(vision.FaceDetector.create_from_options(opt))
        models=[make_segmenter(s,args.model_dir,stack) for s in LOCK["models"]]
        for name,rgb,asset in official_frames(args.official_ssynth_checkout):
            h,w=rgb.shape[:2]
            image,status=detect(detector,rgb)
            masks=[np.stack([c.numpy_view().copy().reshape(h,w) for c in model.segment(image).confidence_masks])
                   for model in models]
            diag,proposal=fuse_masks(*masks)
            hints=int((learned.scores(rgb_features(rgb))>=cutoff).sum())
            negatives.append(dict(id=name,source_sha256=asset,
                canonical_sha256=sha256(rgb.tobytes()).hexdigest(),presence=status,
                baseline_hair_proposals=int((proposal["matte"]>0).sum()) if proposal is not None else 0,
                baseline_hair_result=diag["reason"],baseline_learned_hints=hints,
                gated_learned_hints=hints if status=="PRESENCE_ONLY" else 0))
        for name,ref in src.items():
            h,w=ref["height"],ref["width"]
            rgb=np.frombuffer(b64decode(ref["rgb"]),np.uint8).reshape(h,w,3).copy()
            _,status=detect(detector,rgb)
            positives.append(dict(id=name,source_sha256=sha256(rgb.tobytes()).hexdigest(),presence=status))
    gate=all(r["presence"]!="PRESENCE_ONLY" for r in negatives) and all(r["presence"]=="PRESENCE_ONLY" for r in positives)
    print(json.dumps(dict(scope="EXTERNAL_SYNTHETIC_NON_PORTRAIT_PREFLIGHT",
        source_commit=SOURCE_COMMIT,face_detector_sha256=MODEL_HASH,learned_sha256=classifier_digest,
        runtime=LOCK["runtime"],hair_model_sha256={s["id"]:s["sha256"] for s in LOCK["models"]},
        positives=positives,negatives=negatives,presence_gate="PASS_SYNTHETIC_ONLY" if gate else "NO_GO",
        real_photo_ingest=False,render_executed=False,phase_07_accepted=False,customer_release_authorized=False),indent=2))
if __name__=="__main__":main()
