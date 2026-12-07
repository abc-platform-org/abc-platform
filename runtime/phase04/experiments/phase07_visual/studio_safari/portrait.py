"""Prepare the pinned fictional Studio portrait and its reviewed fixed hair guide."""
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import json
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from matte import guided_opacity, light_ash_opacity

WIDTH, HEIGHT = 512, 340


def polygon_mask(polygons, size):
    width, height = size
    if not polygons or any(len(poly) < 3 or any(
        len(p) != 2 or not all(type(v) is int for v in p)
        or not (0 <= p[0] < width and 0 <= p[1] < height)
        for p in poly) for poly in polygons):
        raise ValueError("out-of-frame or empty fixture guide")
    result = Image.new("L", size)
    draw = ImageDraw.Draw(result)
    for polygon in polygons:
        draw.polygon([tuple(point) for point in polygon], fill=255)
    return result


def portrait_fixture(root, spec_path):
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    path = root / spec["source"]
    if sha256(path.read_bytes()).hexdigest() != spec["sha256"]:
        raise ValueError("fictional portrait changed; review mask before use")
    with Image.open(path) as source:
        image = source.convert("RGB")
    size = tuple(spec.get("size", (WIDTH, HEIGHT)))
    if len(size)!=2 or not all(type(v) is int and 64<=v<=512 for v in size):
        raise ValueError("invalid bounded portrait dimensions")
    if image.size != size:
        raise ValueError("portrait geometry does not match fixed guide")
    protected = polygon_mask(spec["protected"], size)
    safe = ImageChops.subtract(polygon_mask(spec["hair"], size), protected)
    # Feather inward: limits never expand into protected or off-guide pixels.
    # Erode before blurring so even near the hairline the change starts softly.
    erode, blur = spec.get("feather", (11, 7))
    if type(erode) is not int or erode not in (7,9,11) or type(blur) is not int or not 4<=blur<=9:
        raise ValueError("invalid fixture feather")
    transition = safe.filter(ImageFilter.MinFilter(erode)).filter(ImageFilter.GaussianBlur(blur))
    alpha = (guided_opacity(image,safe,erode,blur)
             if spec.get("treatment") == "light-ash-natural" or spec.get("treatment") == "fringe-natural"
             else ImageChops.multiply(safe, transition))
    if not alpha.getbbox() or any(ImageChops.multiply(alpha, protected).tobytes()):
        raise ValueError("invalid portrait protection guide")
    encode = lambda data: b64encode(data).decode("ascii")
    # Run-length encoding keeps the in-document mask small.
    def rle(mask):
        result = bytearray()
        raw = mask.tobytes()
        start = 0
        while start < len(raw):
            end = start + 1
            while end < len(raw) and raw[end] == raw[start] and end-start < 65535:
                end += 1
            result.extend((end-start).to_bytes(2,"big"))
            result.append(raw[start])
            start = end
        return encode(result)
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    data = buffer.getvalue()
    guidance = {"portrait":spec["id"],"alpha":rle(alpha),"protected":rle(protected)}
    if "size" in spec:
        guidance["size"] = list(size)
    if spec["id"] == "ABC-L07-PORTRAIT-LIGHT":
        # Separate matte keeps Copper bit-identical and leaves all hard locks intact.
        # The Ash trimap follows the visible crown and temples independently
        # of the original copper guide. The shared face/background/cloth locks
        # remain hard limits; a separate narrow scalp-part lock applies to Ash.
        ash_locks = ImageChops.lighter(protected, polygon_mask(spec["ash_part_lock"], size))
        ash_safe = ImageChops.subtract(polygon_mask(spec["ash_hair"], size), ash_locks)
        ash_base = guided_opacity(image, ash_safe, 7, 5)
        guide = light_ash_opacity(ash_safe, ash_base)
        if not guide.getbbox() or any(ImageChops.multiply(guide, ash_locks).tobytes()):
            raise ValueError("invalid ash portrait protection guide")
        guidance["ash_alpha"] = rle(guide)
        guidance["ash_protected"] = rle(ash_locks)
    if "treatment" in spec:
        guidance["treatment"] = spec["treatment"]
    descriptor = {"mime":"image/png","width":size[0],"height":size[1],"guidance":guidance}
    return sha256(data).hexdigest(), descriptor, {"name":spec["id"]+".png","mime":"image/png","bytes":encode(data)}
