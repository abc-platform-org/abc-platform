"""Experimental local, operator-guided hair-color path; not a semantic hair model."""
from collections import deque
from dataclasses import dataclass
from types import MappingProxyType

from PIL import Image, ImageChops, ImageDraw, ImageOps

from abc_foundation.eng04_visual_qa import inspect_visual_fidelity, VisualQAError
from abc_foundation.inward_feather import inward_alpha
from abc_foundation.synthetic_preview_visual import png_bytes

PROFILE = "abc.guided-hair-color.synthetic.v2"
PALETTES = MappingProxyType({
    "COPPER": ("#2e150d", "#e8a161"),
    "ASH": ("#181e28", "#c9cbd3"),
})
# These are development limits for bounded synthetic trials, never salon thresholds.
MIN_EDGE = 64
MAX_EDGE = 320
COLOR_DISTANCE_LIMIT = 42
AMBIGUITY_MARGIN = 18


class Unavailable(ValueError):
    """Bounded stop reason, without pixels or local paths."""


@dataclass(frozen=True, slots=True)
class Guidance:
    search: tuple
    locks: tuple
    hair_points: tuple
    other_points: tuple
    independent_contour: tuple = ()


@dataclass(frozen=True, slots=True)
class Trial:
    status: str
    reason: str
    preview_png: bytes | None = None
    eligible_mask: bytes | None = None
    changed_inside: int = 0
    source_digest: str | None = None
    preview_digest: str | None = None
    customer_release_authorized: bool = False
    identity_verified: bool = False


def inside(point, box):
    x, y = point
    left, top, right, bottom = box
    return left <= x < right and top <= y < bottom


def _box(box, width, height):
    return (
        type(box) is tuple and len(box) == 4 and all(type(value) is int for value in box)
        and 0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height
    )


def _points(points, image_box):
    return (
        type(points) is tuple and 2 <= len(points) <= 6
        and all(type(p) is tuple and len(p) == 2 and all(type(v) is int for v in p)
                and inside(p, image_box) for p in points)
        and len(set(points)) == len(points)
    )


def _validated_lock(image, guidance):
    """A guide is a hint, not a mask; the lock is an absolute prohibition."""
    width, height = image.size
    frame = (0, 0, width, height)
    if not isinstance(guidance, Guidance) or not _box(guidance.search, width, height):
        raise Unavailable("INVALID_SEARCH")
    left, top, right, bottom = guidance.search
    if left<1 or top<1 or right>=width or bottom>=height or min(right-left,bottom-top)<16:
        raise Unavailable("SEARCH_MUST_HAVE_CONTEXT")
    if (type(guidance.locks) is not tuple or not 1 <= len(guidance.locks) <= 5
            or not all(_box(box,width,height) for box in guidance.locks)):
        raise Unavailable("INVALID_PROTECTION")
    if not _points(guidance.hair_points,frame) or not _points(guidance.other_points,frame):
        raise Unavailable("INVALID_GUIDANCE")
    if (any(not inside(p,guidance.search) for p in guidance.hair_points)
            or any(any(inside(p,box) for box in guidance.locks) for p in guidance.hair_points)
            or set(guidance.hair_points) & set(guidance.other_points)):
        raise Unavailable("GUIDE_CONFLICT")

    protected = Image.new("L",image.size)
    draw = ImageDraw.Draw(protected)
    for x1,y1,x2,y2 in guidance.locks:
        draw.rectangle((x1,y1,x2-1,y2-1),fill=255)
    if not 0 < protected.histogram()[255] <= width*height//2:
        raise Unavailable("INVALID_PROTECTION")
    return protected


def _distance(a,b):
    return sum(abs(x-y) for x,y in zip(a,b,strict=True))


def _anchored_region(image, guidance, protected):
    width,height = image.size
    left,top,right,bottom = guidance.search
    pixels = image.load()
    lock = protected.load()
    foreground = [pixels[p] for p in guidance.hair_points]
    background = [pixels[p] for p in guidance.other_points]
    if min(_distance(a,b) for a in foreground for b in background)<2*AMBIGUITY_MARGIN:
        raise Unavailable("SAMPLES_INDISTINGUISHABLE")

    # Reuse distance decisions for repeated colors; no pixel outside the guide is admitted.
    eligible = bytearray(width*height)
    decisions = {}
    for y in range(top,bottom):
        for x in range(left,right):
            if lock[x,y]:
                continue
            color = pixels[x,y]
            if color not in decisions:
                near = min(_distance(color,reference) for reference in foreground)
                far = min(_distance(color,reference) for reference in background)
                decisions[color] = near <= COLOR_DISTANCE_LIMIT and far-near >= AMBIGUITY_MARGIN
            eligible[y*width+x] = decisions[color]

    selected = bytearray(width*height)
    queue = deque(guidance.hair_points)
    for x,y in queue:
        if not eligible[y*width+x]:
            raise Unavailable("GUIDE_NOT_SEPARABLE")
        selected[y*width+x] = 255
    # Connectivity prevents a remote color match from becoming hair. Touching the
    # crop boundary is a stop, not a silent truncation or inferred silhouette.
    while queue:
        x,y = queue.popleft()
        if x in (left,right-1) or y in (top,bottom-1):
            raise Unavailable("REGION_TOUCHES_GUIDE_BORDER")
        for nx,ny in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
            index = ny*width+nx
            if eligible[index] and not selected[index]:
                selected[index] = 255
                queue.append((nx,ny))
    area = selected.count(255)
    if area < 48 or area > ((right-left)*(bottom-top)*3)//5:
        raise Unavailable("UNSAFE_REGION_SIZE")
    # Separate from the compositor: the binary selection must not overlap a hard lock.
    mask = Image.frombytes("L", image.size, bytes(selected))
    if ImageChops.multiply(mask,protected).getbbox() is not None:
        raise Unavailable("INVALID_REGION_OVERLAP")
    return mask


def _turn(a, b, p):
    return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])


def _verify_independent_contour(editable, guidance):
    """Compare to a separately supplied coarse silhouette; never crop to pass."""
    vertices = guidance.independent_contour
    if type(vertices) is not tuple or not 4 <= len(vertices) <= 12:
        raise Unavailable("INDEPENDENT_CONTOUR_REQUIRED")
    if not all(type(p) is tuple and len(p)==2 and all(type(v) is int for v in p)
               and inside(p,guidance.search) for p in vertices):
        raise Unavailable("INVALID_INDEPENDENT_CONTOUR")
    if len(set(vertices)) != len(vertices):
        raise Unavailable("INVALID_INDEPENDENT_CONTOUR")
    # Every other vertex must lie strictly on the same side of every edge.
    # This rejects self-intersections, zigzags and collapsed contour segments.
    signs = set()
    for index, a in enumerate(vertices):
        b = vertices[(index+1)%len(vertices)]
        for p in vertices:
            if p in (a,b):
                continue
            turn = _turn(a,b,p)
            if turn == 0:
                raise Unavailable("INVALID_INDEPENDENT_CONTOUR")
            signs.add(turn > 0)
    if len(signs) != 1:
        raise Unavailable("INVALID_INDEPENDENT_CONTOUR")
    envelope = Image.new("L",editable.size)
    ImageDraw.Draw(envelope).polygon(vertices, fill=255)
    left,top,right,bottom = guidance.search
    search_area = (right-left)*(bottom-top)
    envelope_area = envelope.histogram()[255]
    if not search_area//12 <= envelope_area <= (search_area*3)//4:
        raise Unavailable("INVALID_INDEPENDENT_CONTOUR")
    if any(envelope.getpixel(point)!=255 for point in guidance.hair_points):
        raise Unavailable("CONTOUR_GUIDANCE_CONFLICT")
    if ImageChops.subtract(editable,envelope).getbbox() is not None:
        raise Unavailable("BOUNDARY_AMBIGUOUS")

def trial(source, guidance, *, capability="COLOR_CHANGE", variant="COPPER"):
    """In-memory proof only. No routes, uploads, authorizing states or real data intake."""
    if capability != "COLOR_CHANGE":
        return Trial("UNAVAILABLE", "UNSUPPORTED_CAPABILITY")
    if type(variant) is not str or variant not in PALETTES:
        return Trial("UNAVAILABLE", "UNSUPPORTED_VARIANT")
    if (not isinstance(source,Image.Image) or source.mode!="RGB"
            or any(not MIN_EDGE<=edge<=MAX_EDGE for edge in source.size)):
        return Trial("UNAVAILABLE", "UNSUPPORTED_INPUT_SHAPE")
    try:
        protected = _validated_lock(source,guidance)
        editable = _anchored_region(source,guidance,protected)
        _verify_independent_contour(editable,guidance)
        dark,light = PALETTES[variant]
        candidate = ImageOps.colorize(source.convert("L"),black=dark,white=light)
        output = Image.composite(candidate,source,inward_alpha(editable,2))
        output_png = png_bytes(output)
        qa = inspect_visual_fidelity(before_bytes=png_bytes(source),after_bytes=output_png,
            editable_mask_png=png_bytes(editable),protected_face_mask_png=png_bytes(protected))
        if (qa["visual_qa_status"]!="REQUIRES_REVIEW" or qa["failures"]
                or qa["release_approved"] is not False or qa["identity_verified"] is not False
                or qa["execution_authorized"] is not False
                or qa["measured"]["changed_outside_edit_mask"] != 0
                or qa["measured"]["changed_within_protected_face"] != 0):
            return Trial("REJECTED", "PIXEL_GUARD_FAILED")
    except Unavailable as error:
        return Trial("UNAVAILABLE", str(error))
    except VisualQAError:
        return Trial("REJECTED", "PIXEL_GUARD_FAILED")
    except ValueError:
        return Trial("UNAVAILABLE", "INSUFFICIENT_REGION_CORE")
    return Trial("REVIEW_ONLY", "SYNTHETIC_GUIDED_TRIAL", output_png, editable.tobytes(),
        qa["measured"]["edited_within_mask"], qa["source_pixel_digest"], qa["candidate_pixel_digest"])
