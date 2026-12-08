"""Experimental preflight only. A face detection never authorizes pixel edits."""
from math import isfinite

def face_presence(candidates,width,height):
    if not (type(width) is int and type(height) is int and 32<=width<=2048 and 32<=height<=2048):
        return "WITHHOLD_INVALID_FRAME"
    if len(candidates)!=1:
        return "WITHHOLD_NO_UNAMBIGUOUS_FACE"
    c=candidates[0]
    try:
        x,y,w,h=(c[k] for k in ("x","y","w","h"))
        confidence=c["confidence"]
        points=c["points"]
        nums=(x,y,w,h,confidence,*(k for p in points for k in p))
        if any(type(v) not in (float,int) or not isfinite(v) for v in nums):
            return "WITHHOLD_INVALID_GEOMETRY"
        if not(0.60<=confidence<=1. and .12*width<=w<=width and .12*height<=h<=height and
               0<=x and 0<=y and x+w<=width and y+h<=height and len(points)==6 and
               all(len(p)==2 and all(0<=v<=1 for v in p) for p in points)):
            return "WITHHOLD_INVALID_GEOMETRY"
        lx,ly=points[0];rx,ry=points[1];nx,ny=points[2];mx,my=points[3]
        # Only clear, upright single portraits qualify for evaluation here.
        # Rejection is preferable to guessing on a tilted or cropped head.
        if not(.10*w<=abs(rx-lx)*width<=.85*w and abs(ry-ly)*height<=.35*h and
               max(ly,ry)<ny<my and abs(nx-mx)*width<=.45*w):
            return "WITHHOLD_INVALID_GEOMETRY"
        return "PRESENCE_ONLY"
    except (KeyError,TypeError,ValueError):
        return "WITHHOLD_INVALID_GEOMETRY"
