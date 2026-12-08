"""Native-resolution, source-guided review hints. This module never grants edit authority."""
from collections import deque
import numpy as np

POLICY = "abc.l07.single-frame.strand-ridge.v1"
SCALES = (2, 3, 5, 7)
MIN_CONTRAST = 13
MIN_PATH = 7

def _binary(mask,shape):
    return (isinstance(mask,np.ndarray) and mask.shape==shape and mask.dtype==np.uint8
            and not np.any(mask>1))

def locate_strand_hints(rgb,corridor,anchor,excluded):
    """Propose dark ridges continuous with a supplied, independently marked hair anchor.

    Anchor/corridor are geometry inputs, not automatically approved pixels. The
    result is a diagnostic hint for boundary reviewers; it never changes locks.
    """
    if not (isinstance(rgb,np.ndarray) and rgb.dtype==np.uint8 and rgb.ndim==3 and rgb.shape[-1]==3):
        raise ValueError("invalid canonical RGB")
    h,w=rgb.shape[:2]
    if not (16<=h<=2048 and 16<=w<=2048 and h*w<=1024**2):
        raise ValueError("invalid frame dimensions")
    if not all(_binary(m,(h,w)) for m in (corridor,anchor,excluded)):
        raise ValueError("invalid guide planes")
    candidate=np.zeros((h,w),dtype=np.uint8)
    allowed=(corridor==1)&(excluded==0)
    if not np.any(allowed&anchor.astype(bool)):
        return candidate
    # Linear RGB weights used here only to compare local brightness; normalize
    # differences against nearby brightness so exposure shifts are less disruptive.
    luma=np.sum(rgb.astype(np.float32)*np.array([.30,.59,.11],np.float32),axis=2)
    ridge=np.zeros((h,w),dtype=bool)
    for dx,dy in ((1,0),(1,1),(1,-1)):
        for r in SCALES:
            sx,sy=r*dx,r*dy
            l,t=max(abs(sx),1),max(abs(sy),1)
            if l*2>=w or t*2>=h:continue
            center=luma[t:h-t,l:w-l]
            low=luma[t-sy:h-t-sy,l-sx:w-l-sx]
            high=luma[t+sy:h-t+sy,l+sx:w-l+sx]
            min_drop=np.minimum(low-center,high-center)
            local=(low+high)*.5
            # Two-sided valleys rather than one-sided edges or global darkness.
            ridge[t:h-t,l:w-l] |= (min_drop>=MIN_CONTRAST)&(min_drop>=.12*local)
    ridge &= allowed

    seen=np.zeros_like(ridge)
    # An anchor can touch a ridge in its 8-neighborhood, but is not a seed
    # through an excluded pixel, and no gap may be bridged.
    anchors=allowed&anchor.astype(bool)
    starts=np.argwhere(ridge)
    for y,x in starts:
        y,x=int(y),int(x)
        if seen[y,x]:continue
        queue=deque([(y,x)])
        seen[y,x]=True
        component=[]
        attached=False
        while queue:
            v,u=queue.popleft();component.append((v,u))
            for ny in range(max(v-1,0),min(v+2,h)):
                for nx in range(max(u-1,0),min(u+2,w)):
                    attached |= bool(anchors[ny,nx])
                    if ridge[ny,nx] and not seen[ny,nx]:
                        seen[ny,nx]=True
                        queue.append((ny,nx))
        if attached and max(v for v,_ in component)-min(v for v,_ in component)+1>=MIN_PATH:
            yy,xx=zip(*component)
            candidate[yy,xx]=1
    return candidate
