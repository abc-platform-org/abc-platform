"""Deterministic inward feathering; locked pixels are always transparent."""
from PIL import Image, ImageChops, ImageFilter, ImageOps

MAX_WIDTH = 8


def inward_alpha(editable, width):
    """Assign partial opacity only inside the mask; treat outside frame as zero."""
    if type(width) is not int or not 1 <= width <= MAX_WIDTH:
        raise ValueError("UNSUPPORTED_SOFT_EDGE_WIDTH")
    pad = width + 1
    frame = ImageOps.expand(editable, border=pad, fill=0)
    box = (pad, pad, pad + editable.width, pad + editable.height)
    alpha = Image.new("L", editable.size)
    for depth in range(1, width + 1):
        inner = frame.filter(ImageFilter.MinFilter(3))
        ring = ImageChops.subtract(frame, inner).crop(box)
        alpha.paste(255 * depth // (width + 1), mask=ring)
        frame = inner
    core = frame.crop(box)
    if core.getbbox() is None:
        raise ValueError("SOFT_EDGE_CORE_EMPTY")
    alpha.paste(255, mask=core)
    return alpha
