"""Conservative, image-guided opacity for the reviewed synthetic Studio fixtures."""
from PIL import Image, ImageChops, ImageFilter


def guided_opacity(source, safe, erode, blur):
    # The initial trimap remains clipped to the approved hair envelope.
    inner = safe.filter(ImageFilter.MinFilter(erode))
    initial = inner.filter(ImageFilter.GaussianBlur(blur))
    if not initial.getbbox():
        return initial
    luminance = source.convert("L")
    wide = initial.filter(ImageFilter.GaussianBlur(5))
    # Smooth deformations caused by hand-drawn boundaries across visually similar
    # strands. Strong local image edges are not averaged across.
    texture = luminance.filter(ImageFilter.GaussianBlur(3))
    normal = luminance.tobytes()
    low = texture.tobytes()
    narrow_data, wide_data = initial.tobytes(), wide.tobytes()
    result = bytearray(len(normal))
    for k, (base, average) in enumerate(zip(narrow_data, wide_data)):
        edge = abs(normal[k]-low[k])
        weight = 0.58 / (1 + (edge/12)**2)
        result[k] = round(base + (average-base)*weight)
    # Add a second inward-only taper at hard skin/background locks. This
    # prevents an opacity jump immediately beside any zero-protection pixel.
    boundary_taper = safe.filter(ImageFilter.MinFilter(13)).filter(ImageFilter.GaussianBlur(4))
    return ImageChops.multiply(safe, ImageChops.multiply(
        boundary_taper, Image.frombytes("L", source.size, bytes(result))))


def light_ash_opacity(safe, base):
    """Cover the contiguous hair lengths without changing the existing Copper matte."""
    center = safe.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(8))
    boundary = safe.filter(ImageFilter.MinFilter(7)).filter(ImageFilter.GaussianBlur(5))
    spread = ImageChops.multiply(center, boundary)
    standard = ImageChops.multiply(safe,ImageChops.lighter(base,spread))
    # The approved lower silhouette already includes these locks, but the wide
    # feather nearly erases their weight. Recover interior support, not new area.
    terminal = ImageChops.multiply(safe,
        safe.filter(ImageFilter.MinFilter(7)).filter(ImageFilter.GaussianBlur(4.5)))
    width, height = safe.size
    weights = bytearray(height)
    for y in range(height):
        t = min(1, max(0, (y - 355) / 30))
        weights[y] = round(255 * t * t * (3 - 2*t))
    ramp = Image.frombytes("L", safe.size, b"".join(bytes([w])*width for w in weights))
    expanded = ImageChops.lighter(standard, terminal)
    return Image.composite(expanded, standard, ramp)
