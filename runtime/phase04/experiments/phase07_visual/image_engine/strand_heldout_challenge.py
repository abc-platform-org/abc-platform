"""Fit and freeze on development crops, then evaluate on distinct pinned sources."""
import json
from hashlib import sha256
import numpy as np
from strand_independent_set import cohort,load_sources
from strand_learned import POLICY,fit_score,rgb_features,score_proposals,zero_false_calibration

def features(row):
    return rgb_features(row["rgb"])[row["region"]]

def manifest(row):
    return {k:row[k] for k in ("id","source","case","source_sha256","frame_sha256","truth_sha256","roi_xyxy")}

def challenge():
    sources=load_sources()
    dev,cal=cohort("train",sources),cohort("calibrate",sources)
    x=[features(r) for r in dev]
    model=fit_score(np.concatenate([a.reshape(-1,a.shape[-1]) for a in x]),
                    np.concatenate([r["truth"].ravel()==255 for r in dev]))
    calibration=[(model.scores(features(row)),row["truth"]==255) for row in cal]
    threshold=zero_false_calibration(calibration)
    # Freeze model and cutoff before touching any held-out features or labels.
    digest=sha256(np.concatenate([model.center,model.scale,model.weight,[threshold]])
                  .astype("<f8").tobytes()).hexdigest()
    heldout=cohort("heldout",sources)
    if {r["source_sha256"] for r in dev+cal}&{r["source_sha256"] for r in heldout}:
        raise ValueError("overlapping held-out source")
    if {r["frame_sha256"] for r in dev}&{r["frame_sha256"] for r in cal+heldout}:
        raise ValueError("overlapping development frame")
    rows=[]
    for r in heldout:
        scores=model.scores(features(r))
        # The unconstrained 0-logit operating point is printed only for diagnosis.
        # It cannot replace the cutoff frozen on calibration.
        rows.append(dict(**manifest(r),**score_proposals(scores,threshold,r["truth"]),
           ungated_diagnostic=score_proposals(scores,0.,r["truth"])))
    failed=[r["id"] for r in rows if r["picked_skin"] or r["picked_mixed"] or
            (r["opaque"] and r["picked_opaque"]*100<85*r["opaque"])]
    return dict(policy=POLICY,scope="SOURCE_HELD_OUT_SYNTHETIC_ONLY",model_sha256=digest,
        train=[manifest(r) for r in dev],calibrate=[manifest(r) for r in cal],cutoff=threshold,rows=rows,
        synthetic_gate="NO_GO" if failed else "PASS_SYNTHETIC_ONLY",failed=failed,
        real_media=False,render_executed=False,customer_release_authorized=False,phase_07_accepted=False)

if __name__=="__main__":
    print(json.dumps(challenge(),indent=2))
