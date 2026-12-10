"""Restricted color-line alpha solver for research; runs on the original raster.

Implements a Levin/Lischinski/Weiss-style 3x3 local matting Laplacian. Known
cells are eliminated exactly, not enforced by an approximate penalty. No
pixel labels from a human reviewer are passed to the solver.
"""
import numpy as np
from scipy.ndimage import binary_dilation, binary_erosion
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from numpy.lib.stride_tricks import sliding_window_view

def solve(rgb, foreground, background, prior, *, epsilon=1e-5, prior_weight=.068):
    h,w=prior.shape
    if rgb.shape!=(h,w,3) or foreground.shape!=(h,w) or background.shape!=(h,w):
        raise ValueError("INVALID_TRIMAP_SHAPE")
    if (foreground&background).any() or not foreground.any() or not background.any():
        raise ValueError("CONFLICTING_OR_MISSING_ANCHORS")
    unknown=~(foreground|background)
    out=foreground.astype(np.float32)
    n=int(unknown.sum())
    if not n:return out
    if n>32000:raise ValueError("UNKNOWN_REGION_TOO_LARGE")
    index=np.full((h,w),-1,np.int32);index[unknown]=np.arange(n)
    ids=sliding_window_view(index,(3,3)).reshape(-1,9)
    use=(ids>=0).any(1)
    ids=ids[use]
    known=sliding_window_view(foreground,(3,3)).reshape(-1,9)[use].astype(np.float64)
    patches=sliding_window_view(rgb,(3,3),axis=(0,1)).transpose(0,1,3,4,2).reshape(-1,9,3)[use].astype(np.float64)
    centered=patches-patches.mean(1,keepdims=True)
    var=(centered.transpose(0,2,1)@centered+(np.eye(3)*epsilon))/9
    block=np.eye(9)-(1+centered@np.linalg.solve(var,centered.transpose(0,2,1)))/9
    rows=np.broadcast_to(ids[:,:,None],block.shape)
    cols=np.broadcast_to(ids[:,None,:],block.shape)
    valid=(rows>=0)&(cols>=0)
    grid=coo_matrix((block[valid],(rows[valid],cols[valid])),shape=(n,n)).tocsr()
    ii=np.arange(n)
    system=grid+coo_matrix((np.full(n,prior_weight),(ii,ii)),shape=(n,n)).tocsr()
    rhs=prior_weight*prior[unknown].astype(np.float64)
    rowmask=ids>=0
    known_contrib=(block@known[...,None])[...,0]
    np.add.at(rhs,ids[rowmask],-known_contrib[rowmask])
    result=spsolve(system,rhs)
    if not np.isfinite(result).all():raise ValueError("NONFINITE_EDGE_SOLUTION")
    out[unknown]=np.clip(result,0,1)
    return out

def decompose(srgb):
    f=np.asarray(srgb,dtype=np.float32)/255
    return np.where(f<=.04045,f/12.92,((f+.055)/1.055)**2.4)

def refine(image,base,sam,face):
    a=base["alpha"].astype(np.float32)
    lock=base["lock"]
    if sam is None:return {}
    h,w=a.shape
    fx,fy,fw,fh=(face[k] for k in ("x","y","width","height"))
    x0=max(0,int(fx-.50*fw)); x1=min(w,int(fx+1.48*fw))
    y0=max(0,int(fy-.64*fh)); y1=min(h,int(fy+.59*fh))
    area=np.s_[y0:y1,x0:x1]; width=max(5,min(14,round(fw*.054)))
    S=sam[area]; L=lock[area]
    A=a[area]; H=base["hair"][area]; B=base["skin"][area]
    rgb=decompose(np.asarray(image)[area])
    # The broad model supports locating, not resolving, the contact strip.
    # Require both high hair confidence and an eroded interior, and fix every
    # original protected cell to zero even if the new model wants to paint it.
    fg=binary_erosion(S & (A>.90) & (H>.78),iterations=2,border_value=0)&~L
    band=binary_dilation(S | (A>.12),iterations=width)
    bg=(L|~band|((B>.87)&(H<.19)))&~fg
    bg[[0,-1],:]=True;bg[:,[0,-1]]=True
    fg &= ~bg
    prior=np.clip(.78*A + .16*S+.06*H,0,1).astype(np.float32)
    first=solve(rgb,fg,bg,prior,epsilon=1e-5,prior_weight=.068)
    second=solve(rgb,fg,bg,prior,epsilon=7e-5,prior_weight=.12)
    # Reject unstable alphas and preserve compositing only where the two
    # solutions have consistent evidence. Neither policy modifies the face lock.
    common=np.minimum(first,second)
    consistent=np.where(abs(first-second)<=.13,common,0)
    strict=np.where(consistent>=.18,consistent,0)
    outer=a.copy();outer[area]=first;outer[lock]=0
    guard=a.copy();guard[area]=strict;guard[lock]=0
    # Compare a strength-based fractional proposal; unchanged outer region
    # and semantically locked cells never move. No color renderer is wired.
    labels=np.zeros_like(lock,dtype=np.uint8)
    labels[area]=np.where(fg,2,np.where(bg,3,1))
    labels[lock]=4
    return {"masks":{"colorLine":outer,"agreement":guard}, "anchoring":labels}
