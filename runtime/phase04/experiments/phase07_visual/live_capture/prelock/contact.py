"""Pre-lock evidence for hair on skin. Off-route research only.

Return independent proposals before a final lock; do not remove a protected
pixel from the shipped camera renderer or pass reference marks to inference.
"""
import numpy as np
from scipy.ndimage import distance_transform_edt, binary_propagation, maximum_filter

def linear(image):
    r=np.asarray(image,dtype=np.float32)/255
    return np.where(r<=.04045,r/12.92,((r+.055)/1.055)**2.4)

def prelock(picture, fields, face):
    rgb=linear(picture)
    H,W=rgb.shape[:2]
    y,x=np.mgrid[:H,:W]
    fx,fy,fw,fh=(face[k] for k in ("x","y","width","height"))
    box=(x>=fx-.40*fw)&(x<=fx+1.4*fw)&(y>=fy-.55*fh)&(y<=fy+.53*fh)
    central=(x>fx+.15*fw)&(x<fx+.85*fw)&(y>fy+.28*fh)&(y<fy+1.12*fh)
    native_lock=fields["lock"];skin=fields["skin"];hair=fields["hair"];other=fields["other"]
    body=box&~central
    core=(fields["alpha"]>.97)&(hair>.84)&(skin<.15)&~native_lock
    result=np.zeros((H,W),np.float32)
    if not core.any():return dict(alpha=result,ambiguous=np.zeros_like(native_lock),matched=0,rooted=0)
    d,(sy,sx)=distance_transform_edt(~core,return_indices=True)
    region=body & (d>=1)&(d<=min(25,max(7,fw*.17))) & (other<.62)
    yy,xx=np.nonzero(region)
    nearest=rgb[sy[yy,xx],sx[yy,xx],:]
    observed=rgb[yy,xx]
    est=np.zeros(len(yy),np.float32);best=np.full(len(yy),np.inf)
    for dx,dy in ((1,0),(1,-1),(0,1),(1,1)):
        for step in (2,3,5):
            ax=xx-dx*step;ay=yy-dy*step;bx=xx+dx*step;by=yy+dy*step
            valid=(ax>=0)&(ax<W)&(bx>=0)&(bx<W)&(ay>=0)&(ay<H)&(by>=0)&(by<H)
            ax=np.clip(ax,0,W-1);ay=np.clip(ay,0,H-1)
            bx=np.clip(bx,0,W-1);by=np.clip(by,0,H-1)
            valid &= (skin[ay,ax]>=.58)&(skin[by,bx]>=.58)&(hair[ay,ax]<.48)&(hair[by,bx]<.48)
            left=rgb[ay,ax];right=rgb[by,bx]
            # Color and luminance of both exposed sides must agree. A lone
            # contour or flat variation should not count as a strand.
            agreement=np.linalg.norm(left-right,axis=1)
            mid=(left+right)*.5
            delta=nearest-mid;w=np.sum(delta*delta,axis=1)
            pr=np.sum((observed-mid)*delta,axis=1)/np.maximum(w,1e-5)
            e=np.linalg.norm(observed-mid-pr[:,None]*delta,axis=1)
            n=np.linalg.norm(observed-mid,axis=1)
            quality=e+.25*agreement+.0025*step
            ok=valid&(agreement<.055)&(w>.014)&(pr>.17)&(pr<.89)&(e<.019)&(n>.027)&(quality<best)
            est[ok]=pr[ok];best[ok]=quality[ok]
    raw=np.zeros((H,W),np.float32);raw[yy,xx]=est
    matches=raw>0
    # A skin crease not connected to an opaque hair root is rejected even
    # when it has the same signed color residual in a local window.
    candidates=body&matches
    bridge=body&~native_lock&(hair>.58)&(skin<.39)
    roots=core & maximum_filter(body.astype(np.uint8),size=3).astype(bool)
    connected=binary_propagation(roots,mask=(roots|bridge|candidates),structure=np.ones((3,3)))
    accepted=candidates&connected
    result[accepted]=raw[accepted]
    uncertain=(matches&~connected) | (region&(hair>=.20)&(skin>=.50)&~accepted)
    return dict(alpha=result,ambiguous=uncertain,matched=int(matches.sum()),rooted=int(accepted.sum()))
