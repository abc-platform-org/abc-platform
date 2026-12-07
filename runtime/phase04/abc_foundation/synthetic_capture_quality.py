"""Deterministic, bounded input-quality rehearsal for allowlisted calibration cards.

No function in this adapter accepts user images, external references or pixels.
Thresholds describe the calibration fixture, not human hair or clinical quality.
"""
from uuid import UUID

from .store import DomainError

FIXTURES=("REFERENCE","REFERENCE_ALT","LOW_LIGHT","SOFT_FOCUS","TOO_SMALL","OVEREXPOSED")
ALGORITHM="abc.synthetic-capture-quality.v1"


def _authorized(store, actor, sid, version):
    answer=store.authorize_capture_preflight(actor,sid,version,synthetic_preview=True,fixture_only=True)
    if (not isinstance(answer,dict) or answer.get("consent_checked") is not True
        or answer.get("capture_authorized") is not False or answer.get("customer_media_accepted") is not False
        or answer.get("session_id")!=sid or answer.get("state_version")!=version):
        raise DomainError(403,"synthetic_quality_not_authorized")


def _sample(code):
    from PIL import Image, ImageDraw, ImageFilter

    if code not in FIXTURES:
        raise ValueError("unsupported_calibration_fixture")
    side=64 if code=="TOO_SMALL" else 256
    img=Image.new("L",(side,side))
    draw=ImageDraw.Draw(img)
    cell=side//16
    for y in range(16):
        for x in range(16):
            light=(x+y)%2==0
            level=((245 if light else 255) if code=="OVEREXPOSED" else
                   (5 if light else 16) if code=="LOW_LIGHT" else
                   (176 if light else 72) if code=="REFERENCE_ALT" else
                   (190 if light else 66))
            draw.rectangle((x*cell,y*cell,(x+1)*cell-1,(y+1)*cell-1),fill=level)
    if code=="SOFT_FOCUS":
        img=img.filter(ImageFilter.GaussianBlur(radius=8))
    return img


def _measure(code):
    from PIL import ImageChops, ImageStat
    from .eng04_visual_qa import _pixel_digest

    image=_sample(code)
    w,h=image.size
    # Use only actual adjacent pixel differences; do not count any synthetic
    # frame border as a sharp edge. Integer values are stable across the UI.
    horizontal=ImageChops.difference(image.crop((0,0,w-1,h)),image.crop((1,0,w,h)))
    vertical=ImageChops.difference(image.crop((0,0,w,h-1)),image.crop((0,1,w,h)))
    luminance=int(round(ImageStat.Stat(image).mean[0]))
    edge=int(round((ImageStat.Stat(horizontal).mean[0]+ImageStat.Stat(vertical).mean[0])/2*100))
    failures=[]
    if min(w,h)<128:
        failures.append("INSUFFICIENT_RESOLUTION")
    if luminance<45:
        failures.append("UNDEREXPOSED")
    elif luminance>220:
        failures.append("OVEREXPOSED")
    elif edge<230:
        failures.append("INSUFFICIENT_DETAIL")
    return {"fixture":code,"source_pixel_digest":_pixel_digest(image.convert("RGB")),
            "algorithm":ALGORITHM,"width":w,"height":h,"mean_luminance":luminance,"edge_score":edge,
            "issues":failures,"status":"RETAKE_REQUIRED" if failures else "READY_FOR_SYNTHETIC_REVIEW",
            "synthetic_only":True,"customer_media_accepted":False,"execution_authorized":False,
            "stored":False}


def assess(store, actor, body):
    if type(body) is not dict or set(body)!={"session_id","fixture"} or body["fixture"] not in FIXTURES:
        raise DomainError(400,"synthetic_quality_invalid")
    raw=body["session_id"]
    try:
        sid=str(UUID(raw))
        if sid!=raw:
            raise ValueError
    except (TypeError,ValueError,AttributeError):
        raise DomainError(400,"synthetic_quality_invalid") from None
    try:
        session=store.get(actor,sid)
    except DomainError as exc:
        if exc.status in (403,404):
            raise DomainError(403,"synthetic_quality_not_authorized") from None
        raise
    version=session.get("state_version")
    if type(version) is not int or version<0 or session.get("session_id")!=sid:
        raise DomainError(403,"synthetic_quality_not_authorized")
    _authorized(store,actor,sid,version)
    report=_measure(body["fixture"])
    # Recheck after bounded in-memory work: no result is shown for a revocation
    # committed during measurement. This is not a write grant or bearer token.
    _authorized(store,actor,sid,version)
    return {**report,"session_id":sid,"state_version":version}
