"""Local calibration of the four visual boundaries; never analyzes real hair."""
import io
from dataclasses import dataclass
from types import MappingProxyType

from PIL import Image, ImageDraw, ImageOps

from .eng04_visual_qa import _pixel_digest, inspect_visual_fidelity
from .inward_feather import inward_alpha

SIZE=(256,256)
PROFILE="calibration-oval-v1"
DEFAULT_VARIANT="WARM_TEST"
# Both allowed variants are local deterministic transforms; callers cannot
# supply arbitrary prompts, masks, palettes, models, files or URLs.
PALETTES=MappingProxyType({
    "WARM_TEST":("#201245","#e9bf86"),
    "COOL_TEST":("#122d49","#9ce3e8"),
})


@dataclass(frozen=True)
class CalibrationRender:
    pixels: bytes
    source_digest: str
    preview_digest: str
    editable_digest: str
    protected_digest: str
    changed_inside: int


def png_bytes(image):
    """Decode/render tests share PNG, but storage uses bounded normalized RGB."""
    stream=io.BytesIO()
    image.save(stream,format="PNG")
    return stream.getvalue()


def calibration_masks():
    """Use one declared fixture geometry, not semantic segmentation."""
    editable=Image.new("L",SIZE)
    protected=Image.new("L",SIZE)
    # Protected patch is a test region; it neither contains nor identifies a face.
    ImageDraw.Draw(editable).ellipse((35,32,220,143),fill=255)
    ImageDraw.Draw(protected).rectangle((91,151,164,210),fill=255)
    return editable,protected


def render_calibration(pixels,variant=DEFAULT_VARIANT):
    if type(pixels) is not bytes or len(pixels)!=SIZE[0]*SIZE[1]*3:
        raise ValueError("unexpected synthetic original size")
    if not isinstance(variant,str) or variant not in PALETTES:
        raise ValueError("local synthetic variant unavailable")

    # 08: versioned calibration mask. 09: bounded variant. 10: composition.
    source=Image.frombytes("RGB",SIZE,pixels)
    editable,protected=calibration_masks()
    dark,light=PALETTES[variant]
    tinted=ImageOps.colorize(source.convert("L"),black=dark,white=light)
    result=Image.composite(tinted,source,inward_alpha(editable,3))

    # 11: an independent decoded-pixel check, not the compositor's own claim.
    qa=inspect_visual_fidelity(before_bytes=png_bytes(source),after_bytes=png_bytes(result),
        editable_mask_png=png_bytes(editable),protected_face_mask_png=png_bytes(protected))
    if (qa["visual_qa_status"]!="REQUIRES_REVIEW" or qa["failures"]
        or qa["release_approved"] is not False or qa["execution_authorized"] is not False):
        raise ValueError("synthetic preview pixel guard failed")
    return CalibrationRender(result.tobytes(),qa["source_pixel_digest"],qa["candidate_pixel_digest"],
        _pixel_digest(editable),_pixel_digest(protected),qa["measured"]["edited_within_mask"])


def compose_verified_preview(pixels,variant=DEFAULT_VARIANT):
    """Keep the custody transport's existing digest protocol compatible."""
    result=render_calibration(pixels,variant)
    return result.pixels,result.source_digest,result.preview_digest
