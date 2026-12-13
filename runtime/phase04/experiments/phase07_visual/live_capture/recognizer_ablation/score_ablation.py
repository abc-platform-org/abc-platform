"""Stage-isolation replay; real development references are not training data."""
import argparse
import base64
import json
from pathlib import Path
import sys

import numpy as np

P = Path(__file__).resolve().parent
sys.path.insert(0, str(P.parent / "strand_segment"))
from replay import assay, details, mask, sha, score


def greatest_safe_threshold(values, forbidden):
    """Smallest byte threshold excluding every marked negative pixel.

    Looking at labels makes this an optimistic diagnostic, not an
    operating threshold. 256 means no byte level can pass.
    """
    return max(1, int(values[forbidden].max(initial=0)) + 1)


def audit(photos, fields):
    frozen = assay(photos, fields)
    if frozen != json.loads((P.parent / 'strand_segment/replay.v24.json').read_text()):
        raise ValueError("BASELINE_V24_DRIFT")
    refs, _ = details()
    refpath = P.parent / 'strand_segment/traces.v24.json'
    traces = json.loads(refpath.read_text())['cases']
    cases = []
    for ref, prior in zip(refs, frozen['rows'], strict=True):
        ident = ref['id']
        if ident != prior['id'] or prior['status'] != 'FROZEN_FIELDS':
            raise ValueError("PHOTO_NOT_ELIGIBLE_OR_MISALIGNED")
        raw = json.loads((fields / (ident+'.json')).read_text())
        shape = raw['height'], raw['width']
        marks = traces[ident]
        skin, protected, uncertain = (mask(shape,marks[k]) for k in ('skin','protected','uncertain'))
        forbidden = skin | protected | uncertain
        def read(row, key):
            return np.frombuffer(base64.b64decode(row[key],validate=True),np.uint8).reshape(shape)
        def summarize(proposal):
            r = score(shape, marks['segments'], uncertain, skin | protected, proposal)
            return dict(strands=[
                dict(id=q['id'], available=q['scoreableSamples'], hits=q['supportedSamples'],
                     longestRun=q['longestSupportedRun']) for q in r['segments']],
                skin=int((proposal & skin).sum()), protected=int((proposal & protected).sum()),
                uncertain=r['uncertainProposed'])
        base_lock = read(raw,'lock') != 0
        hair = {k:read(raw,k) for k in ('hair','binary','multiclass')}
        if not np.array_equal(hair['hair'],np.minimum(hair['binary'],hair['multiclass'])):
            raise ValueError("CONSERVATIVE_FUSION_DRIFT")
        row = dict(id=ident,role=ref['role'],passesOfKnownBaselineLock=summarize(~base_lock)['strands'],
                   realMatte={},optimisticConfidenceOnly={})
        for k in ('hair','binary','multiclass'):
            v=hair[k]
            floor=greatest_safe_threshold(v,forbidden)
            valid=v>=floor
            locked_floor=greatest_safe_threshold(v,forbidden & ~base_lock)
            row['optimisticConfidenceOnly'][k]=dict(threshold=floor,
                beforeExistingLock=summarize(valid),afterExistingLock=summarize((v>=locked_floor) & ~base_lock),
                thresholdWithExistingLock=locked_floor)
            q=raw if k=='hair' else raw['solo'][k]
            if 'reason' in q:
                row['realMatte'][k]=dict(withheld=q['reason'])
                continue
            a,l=read(q,'alpha'),read(q,'lock')!=0
            if (l & (a>0)).any():
                raise ValueError("VARIANT_WROTE_OWN_LOCK")
            row['realMatte'][k]=dict(anyAlpha=summarize(a>0),fractional=summarize((a>=26)&(a<243)),
                existingLockPixelsProposed=int((base_lock & (a>0)).sum()))
        cases.append(row)
    return dict(id="ABC-L07-RECOGNIZER-ABLATION-25",baselineMatched=True,
                sourceSha256=frozen['sourceSha256'],traceSha256=sha(refpath.read_bytes()),rows=cases,
                releaseAccepted=False, independentReview=False, physicalIphone=False,
                rendered=False, training=False, routedInStudio=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('photos',type=Path)
    p.add_argument('fields',type=Path)
    args = p.parse_args()
    print(json.dumps(audit(args.photos,args.fields),indent=2))
