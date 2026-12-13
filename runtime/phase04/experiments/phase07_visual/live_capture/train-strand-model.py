"""Fit a local two-dimensional high-resolution strand classifier.

No user photo or model download is needed. The caller supplies a pinned
manifest for already reviewed, licensed image labels. Split by photograph,
not pixel. Holdout predictions never set the thresholds.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

# Oriented neighborhoods at three radii retain fine contrast and the shape
# of a stripe; raw central RGB alone cannot distinguish a freckle or shadow.
OFFSETS = [(0, 0)] + [(d*x, d*y) for d in (1, 2, 4, 7)
                      for y, x in ((0, 1), (1, 1), (1, 0), (1, -1),
                                   (0, -1), (-1, -1), (-1, 0), (-1, 1))]
W = np.array([.2126, .7152, .0722], dtype=np.float32)
SEED = 84037


def features(rgb, y, x):
    h, w = rgb.shape[:2]
    patch = np.stack([rgb[np.clip(y+dy, 0, h-1), np.clip(x+dx, 0, w-1)]
                      for dx, dy in OFFSETS], axis=1).astype(np.float32) / 255
    luminance = patch @ W
    contrast = luminance[:, 1:] - luminance[:, :1]
    opponent = np.stack([patch[..., 0] - patch[..., 1],
                         patch[..., 1] - patch[..., 2]], axis=-1)
    sides = contrast.reshape(-1, 4, 8)
    symmetry = np.minimum(sides[..., :4], sides[..., 4:])
    divergence = sides[..., :4] - sides[..., 4:]
    # Opponent chroma context at the more stable larger neighborhood.
    context = (opponent[:, 1:] - opponent[:, :1]).reshape(-1, 4, 8, 2)
    return np.ascontiguousarray(np.concatenate([patch[:, 0], contrast,
                        symmetry.reshape(-1, 16), divergence.reshape(-1, 16),
                        context[:, 2:].reshape(-1, 32)], axis=1), dtype=np.float32)


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(root, item):
    p, y = (root / item[key] for key in ("source", "labels"))
    if file_hash(p) != item["sha256"] or file_hash(y) != item["labelsSha256"]:
        raise ValueError("manifest digest mismatch")
    rgb = np.asarray(Image.open(p).convert("RGB"), dtype=np.uint8)
    labels = np.asarray(Image.open(y).convert("L"), dtype=np.uint8)
    if labels.shape != rgb.shape[:2] or not np.isin(labels, [0, 1, 2, 3]).all():
        raise ValueError("invalid labels")
    return rgb, labels


def variants(img):
    yield "native", img
    rgb = Image.fromarray(img)
    stream = io.BytesIO()
    rgb.save(stream, format="JPEG", quality=45, subsampling=2)
    stream.seek(0)
    yield "jpeg45", np.asarray(Image.open(stream).convert("RGB"))
    yield "dim28", np.rint(img * .72).astype(np.uint8)


def rows(root, cohort, cap=None):
    for j, item in enumerate(cohort):
        im, labels = load(root, item)
        rng = np.random.default_rng(SEED + j)
        coords = []
        for k in (1, 2):
            yy, xx = np.nonzero(labels == k)
            if cap is not None and len(yy) > cap:
                take = rng.choice(len(yy), cap, replace=False)
                yy, xx = yy[take], xx[take]
            coords.append((yy, xx))
        for qual, rgb in variants(im):
            x = [features(rgb, yy, xx) for yy, xx in coords]
            yield item["id"], qual, x


def score(sets, cut):
    return [{"id": case, "variant": variant, "markedSkin": len(s),
             "skinPredictedHair": int((s >= cut).sum()), "markedFringe": len(h),
             "fringeFound": int((h >= cut).sum())}
            for case, variant, s, h in sets]


def audit(p):
    d = json.loads(p.read_text())
    items = d["items"]
    if len({r["id"] for r in items}) != len(items):
        raise ValueError("duplicate case")
    # Origin must be one partition only even if duplicate crops or encodings
    # are proposed. Origin keys are supplied from the original public source.
    for key in ("origin", "sha256"):
        seen = {}
        for r in items:
            if r[key] in seen and seen[r[key]] != r["partition"]:
                raise ValueError("cross-partition origin")
            seen[r[key]] = r["partition"]
    group = {k: [r for r in items if r["partition"] == k] for k in ("train", "calibrate", "test")}
    if not all(group.values()) or sum(map(len, group.values())) != len(items):
        raise ValueError("invalid split")
    return items, group


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--weights", type=Path, required=True)
    a = p.parse_args()
    items, g = audit(a.manifest)
    vec, classes = [], []
    for _, _, arrays in rows(a.manifest.parent, g["train"], cap=900):
        for y, x in enumerate(arrays):
            vec.append(x)
            classes.extend([y] * len(x))
    x, y = np.concatenate(vec), np.asarray(classes)
    tf = StandardScaler().fit(x)
    m = MLPClassifier(hidden_layer_sizes=(32, 12), max_iter=55, random_state=SEED,
                      batch_size=384, learning_rate_init=.002, early_stopping=False)
    m.fit(tf.transform(x), y)
    def logits(x):
        z = (x.astype(np.float64) - tf.mean_) / tf.scale_
        for k, (w, b) in enumerate(zip(m.coefs_, m.intercepts_)):
            z = z @ w.astype(np.float64) + b
            if k+1 < len(m.coefs_):
                z = np.maximum(z, 0)
        return z[:, 0]
    def infer(split):
        return [(key, qual, logits(s), logits(h)) for key, qual, (s, h) in rows(a.manifest.parent, g[split])]
    v = infer("calibrate")
    upper = max(float(s.max()) for _, _, s, _ in v if len(s))
    # Use pre-sigmoid logits and an explicit numeric margin shared by NumPy
    # and the JS port. Saturated float32 probabilities cannot be thresholded.
    target = upper + .002
    assert not any(x["skinPredictedHair"] for x in score(v,target))
    holdout = infer("test")
    weights = {"id": "ABC-L07-PATCH-MODEL-05", "featureSize": int(x.shape[1]), "offsets": OFFSETS,
               "mean": tf.mean_.tolist(), "scale": tf.scale_.tolist(),
               "layerWeights": [v.tolist() for v in m.coefs_],
               "layerBias": [v.tolist() for v in m.intercepts_], "strictLogit": target, "seed": SEED}
    a.weights.write_text(json.dumps(weights, separators=(",", ":"))+"\n")
    report = {"id": weights["id"], "fitExamples": int(len(y)),
              "trainPositive": int(y.sum()), "trainSteps": int(m.n_iter_),
              "strictLogit": target, "thresholdPolicy": "zero sampled skin on calibration only",
              "measuredArms": {"uncalibratedLogit": 0, "calibratedWithhold": target},
              "heldoutBlindToFit": True, "independentReview": False, "routedInStudio": False,
              "releaseAccepted": False, "weightsSha256": file_hash(a.weights),
              "calibration": score(v,target), "heldoutStrict": score(holdout,target),
              "heldoutAtHalf": score(holdout,0), "sources":items}
    a.output.write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n")


if __name__ == "__main__":
    main()
