"""Fixed-mask synthetic compositing, checked by the existing pixel QA engine."""
import io

from PIL import Image, ImageDraw, ImageOps

from .eng04_visual_qa import inspect_visual_fidelity
from .inward_feather import inward_alpha

SIZE=(256,256)


def png_bytes(image):
    """Decode/render tests share PNG, but storage uses bounded normalized RGB."""
    stream=io.BytesIO()
    image.save(stream,format="PNG")
    return stream.getvalue()


def compose_verified_preview(pixels):
    if type(pixels) is not bytes or len(pixels)!=SIZE[0]*SIZE[1]*3:
        raise ValueError("unexpected synthetic original size")
    source=Image.frombytes("RGB",SIZE,pixels)
    editable=Image.new("L",SIZE)
    protected=Image.new("L",SIZE)
    # Geometry is a calibration silhouette, not face or hair detection.
    ImageDraw.Draw(editable).ellipse((35,32,220,143),fill=255)
    ImageDraw.Draw(protected).rectangle((91,151,164,210),fill=255)
    tinted=ImageOps.colorize(source.convert("L"),black="#201245",white="#e9bf86")
    result=Image.composite(tinted,source,inward_alpha(editable,3))
    qa=inspect_visual_fidelity(before_bytes=png_bytes(source),after_bytes=png_bytes(result),
        editable_mask_png=png_bytes(editable),protected_face_mask_png=png_bytes(protected))
    # A clean local QA result is still not specialist approval or execution.
    if (qa["visual_qa_status"]!="REQUIRES_REVIEW" or qa["failures"]
        or qa["release_approved"] is not False or qa["execution_authorized"] is not False):
        raise ValueError("synthetic preview pixel guard failed")
    return result.tobytes(),qa["source_pixel_digest"],qa["candidate_pixel_digest"]
