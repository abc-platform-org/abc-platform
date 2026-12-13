"""Supplemental per-strand assay. No product integration or acceptance rule."""
import numpy as np
from scipy.ndimage import binary_dilation

TOLERANCE_PX = 1.0
CROSS = np.array([[False,True,False],[True,True,True],[False,True,False]])


def arc_samples(shape, vertices):
    """Uniform arc sampling at <=1 native-frame pixel; endpoints included."""
    p = np.asarray(vertices,dtype=float)
    if p.ndim!=2 or p.shape[1]!=2 or len(p)<2 or not np.isfinite(p).all():
        raise ValueError("INVALID_STRAND_PATH")
    if (p<0).any() or (p[:,0]>shape[1]-1).any() or (p[:,1]>shape[0]-1).any():
        raise ValueError("PATH_OUTSIDE_FRAME")
    d = np.linalg.norm(np.diff(p,axis=0),axis=1)
    if (d<=0).any():
        raise ValueError("DUPLICATE_VERTEX")
    a = np.r_[0,np.cumsum(d)]
    t = np.linspace(0,a[-1],int(np.ceil(a[-1]))+1)
    x,y = (np.floor(np.interp(t,a,p[:,j])+.5).astype(int) for j in (0,1))
    # Keep straight order while avoiding double credit for rounded repeats.
    look = np.r_[True,(np.diff(x)!=0)|(np.diff(y)!=0)]
    y,x=y[look],x[look]
    if len(set(zip(y,x))) != len(y):
        raise ValueError('SELF_OVERLAPPING_STRAND')
    return y,x


def compile_geometry(shape,segments,uncertain, protected):
    """Freeze all ambiguous support, independent of any candidate output."""
    if uncertain.shape!=shape or protected.shape!=shape:
        raise ValueError("MASK_SHAPE")
    if len({r['id'] for r in segments})!=len(segments):
        raise ValueError("DUPLICATE_STRAND_ID")
    rows=[]; counts=np.zeros(shape,np.uint32)
    forbidden = uncertain.astype(bool) | protected.astype(bool)
    for r in segments:
        y,x = arc_samples(shape,r['vertices'])
        gap=np.zeros(len(y),bool)
        for start,end in r.get('gaps',[]):
            if type(start) is not int or type(end) is not int or not 0<=start<end<=len(y):
                raise ValueError("INVALID_GAP_INDEX")
            gap[start:end]=True
        center=np.zeros(shape,bool)
        center[y[~gap],x[~gap]]=True
        # Gap pixels are unavailable to all tracks, even to a nearby track.
        forbidden[y[gap],x[gap]]=True
        neighborhood=binary_dilation(center,structure=CROSS)
        counts+=neighborhood
        rows.append((r['id'],y,x,gap,neighborhood))
    contested=(counts>1)
    # Ignore scoring samples at actual ambiguous crossings, not all adjacent
    # parallel strands. Contested support candidates cannot credit either track.
    return rows, forbidden, contested


def longest(mask):
    m=np.r_[False,mask,False].astype(np.int8)
    t=np.diff(m)
    return int(np.max(np.flatnonzero(t==-1)-np.flatnonzero(t==1),initial=0))


def score(shape,segments,uncertain,protected,proposal):
    if proposal.shape!=shape:
        raise ValueError("PROPOSAL_SHAPE")
    uncertain,protected=uncertain.astype(bool),protected.astype(bool)
    rows, forbidden, contested=compile_geometry(shape,segments,uncertain,protected)
    active=proposal.astype(bool)
    clean=active&~forbidden&~contested
    out=[]
    for id,y,x,gap,neighborhood in rows:
        known=~(forbidden[y,x]|contested[y,x]|gap)
        supporters=binary_dilation(clean&neighborhood,structure=CROSS)
        hits=known&supporters[y,x]
        n=int(known.sum());found=int(hits.sum());uninterrupted=longest(hits)
        out.append(dict(id=id,totalSamples=len(y),scoreableSamples=n,excludedSamples=len(y)-n,
            supportedSamples=found,longestSupportedRun=uninterrupted,
            recall=(found/n if n else None),longestRunFraction=(uninterrupted/n if n else None)))
    scoreable=[r for r in out if r['scoreableSamples']]
    return dict(tolerancePx=TOLERANCE_PX,segments=out,
                missedSegments=sum(r['supportedSamples']==0 for r in scoreable),
                scoreableSegments=len(scoreable),
                unknownSegments=len(out)-len(scoreable),
                protectedProposed=int((active&protected).sum()),
                uncertainProposed=int((active&uncertain).sum()),
                ambiguousCrossingProposed=int((active&contested).sum()),
                releaseAccepted=False)

