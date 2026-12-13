"""Photo-disjoint ablation of fine strands, whole-head context, and fusion.

The context matrices come from the same pinned local browser detector as
Studio. Label masks determine scoring/training coordinates, not features.
No case labels, mask shapes or filenames are passed to the classifier.
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import numpy as np
from PIL import Image
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("patch", HERE / "train-strand-model.py")
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)
CONTEXT = 57
SEED = 47039


def inspect(root, where):
    manifest = json.loads(root.read_text())
    extracted = json.loads((where / "results.json").read_text())
    if extracted["requests"] != 0 or extracted["manifestSha256"] != patch.file_hash(root):
        raise ValueError("invalid detector provenance")
    groups = {"train": [], "calibrate": [], "test": []}
    identities = {}
    photos = {}
    for s in manifest["sources"]:
        if s["id"] in photos:
            raise ValueError("duplicate source")
        photos[s["id"]] = s
        patch.load(root.parent, s)
        for key in ["sha256", "origin"]:
            value = s[key]
            if value in identities and identities[value] != s["partition"]:
                raise ValueError("same subject/source origin crossed a partition")
            identities[value] = s["partition"]
    found = {}
    for r in extracted["out"]:
        key = r["id"], r["variant"]
        if key in found:
            raise ValueError("duplicate feature matrix")
        found[key] = r
    if len(found) != len(manifest["frames"]):
        raise ValueError("missing or unexpected detector results")
    stops = []
    for f in manifest["frames"]:
        r = found[(f["id"], f["variant"])]
        s = photos[f["id"]]
        if s["partition"] != f["partition"]:
            raise ValueError("partition tampering")
        if r["stopped"]:
            stops.append({"id":f["id"],"variant":f["variant"],"partition":f["partition"],"reason":r["stopped"]})
            continue
        fpath, ppath = (root.parent / f[k] for k in ("file", "positions"))
        if patch.file_hash(fpath) != f["sha256"] or patch.file_hash(ppath) != f["positionsSha256"]:
            raise ValueError("prepared frame versus manifest mismatch")
        xy = np.array(json.loads(ppath.read_text()), dtype=np.int32).reshape(-1, 2)
        with gzip.open(where / r["matrix"], "rb") as z:
            raw = z.read()
        if hashlib.sha256(raw).hexdigest() != r["sha256"]:
            raise ValueError("context matrix integrity error")
        context = np.frombuffer(raw, dtype="<f4").reshape(-1, CONTEXT)
        x, y = xy.T
        im = np.asarray(Image.open(fpath).convert("RGB"), dtype=np.uint8)
        _, labels = patch.load(root.parent, s)
        ns, nh = f["counts"]
        target = np.r_[np.zeros(ns, np.int32), np.ones(nh, np.int32)]
        if len(context)!=len(xy) or len(xy)!=len(target) or not np.array_equal(labels[y,x],target+1):
            raise ValueError("matrix correspondence or label ordering error")
        if not np.isfinite(context).all():
            raise ValueError("nonfinite features")
        high = patch.features(im, y, x)
        groups[f["partition"]].append((f["id"],f["variant"],np.concatenate([high,context],axis=1),target))
    return manifest["sources"], groups, stops


def fit(rows, indices):
    train = rows["train"]
    X = np.concatenate([x[:,indices] for _,_,x,_ in train])
    y = np.concatenate([y for *_,y in train])
    sc = StandardScaler().fit(X)
    model = MLPClassifier(hidden_layer_sizes=(32,12),max_iter=55,random_state=SEED,
                          batch_size=384,learning_rate_init=.002)
    model.fit(sc.transform(X), y)
    def logits(x):
        h = (x[:,indices].astype(np.float64)-sc.mean_)/sc.scale_
        for k,(w,b) in enumerate(zip(model.coefs_,model.intercepts_)):
            h = h@w.astype(np.float64)+b
            if k+1<len(model.coefs_):
                h=np.maximum(h,0)
        return h[:,0]
    def p(split):
        ans=[]
        for ident,qual,x,y in rows[split]:
            z=logits(x)
            ans.append((ident,qual,z[y==0],z[y==1]))
        return ans
    cal = p("calibrate")
    threshold = max(float(s.max()) for _,_,s,_ in cal if len(s))+.002
    calibration=patch.score(cal,threshold)
    assert not any(r["skinPredictedHair"] for r in calibration)
    blind = p("test")
    holdout=patch.score(blind,threshold)
    return {"fitSamples":int(len(y)),"strictLogit":threshold,"calibration":calibration,
            "heldoutStrict":holdout,"diagnosticUncalibrated":patch.score(blind,0),
            "summary":{"frames":len(holdout),"skin":sum(x["markedSkin"] for x in holdout),
                "skinMisclassified":sum(x["skinPredictedHair"] for x in holdout),
                "fringe":sum(x["markedFringe"] for x in holdout),
                "fringeFound":sum(x["fringeFound"] for x in holdout),
                "belowTarget":sum(100*x["fringeFound"]<85*x["markedFringe"] for x in holdout)},
            "weights":{"mean":sc.mean_.tolist(),"scale":sc.scale_.tolist(),
                 "w":[a.tolist() for a in model.coefs_],"b":[a.tolist() for a in model.intercepts_],
                 "inputs":len(X[0]),"strictLogit":threshold}}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("manifest",type=Path);ap.add_argument("detector",type=Path)
    ap.add_argument("--report",type=Path,required=True);ap.add_argument("--weights",type=Path,required=True)
    a=ap.parse_args()
    sources,groups,stops=inspect(a.manifest,a.detector)
    result={"id":"ABC-L07-HEAD-CONTEXT-FUSION-06","physicalIphone":False,"independentReview":False,
            "releaseAccepted":False,"routedInStudio":False,"detectorRequests":0,"sources":sources,
            "frameCounts":{k:len(v) for k,v in groups.items()},"stops":stops,"arms":{}}
    for k,features in (("patch",slice(0,99)),("wholeHead",slice(99,156)),("fusion",slice(0,156))):
        r=fit(groups,features)
        weights=r.pop("weights")
        if k=="fusion":
            a.weights.write_text(json.dumps(weights,separators=(",",":"))+chr(10))
            r["weightsSha256"]=patch.file_hash(a.weights)
        result["arms"][k]=r
    a.report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+chr(10))


if __name__=="__main__":
    main()
