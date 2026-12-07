"""Prepare the pinned fictional Studio portrait and its reviewed fixed hair guide."""
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import json
from PIL import Image, ImageChops, ImageDraw, ImageFilter

WIDTH, HEIGHT = 512, 340


def polygon_mask(polygons):
    result = Image.new("L", (WIDTH, HEIGHT))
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
    if image.size != (WIDTH, HEIGHT):
        raise ValueError("portrait geometry does not match fixed guide")
    protected = polygon_mask(spec["protected"])
    safe = ImageChops.subtract(polygon_mask(spec["hair"]), protected)
    # Feather inward: limits never expand into protected or off-guide pixels.
    # Erode before blurring so even near the hairline the change starts softly.
    transition = safe.filter(ImageFilter.MinFilter(11)).filter(ImageFilter.GaussianBlur(7))
    alpha = ImageChops.multiply(safe, transition)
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
    descriptor = {"mime":"image/png","width":WIDTH,"height":HEIGHT,
                  "guidance":{"portrait":spec["id"],"alpha":rle(alpha),"protected":rle(protected)}}
    return sha256(data).hexdigest(), descriptor, {"name":"ABC-fictional-portrait.png","mime":"image/png","bytes":encode(data)}
