"""Adapter for the pinned synthetic portraits only; not used by the image engine."""
import json
import sys
from base64 import b64decode, b64encode
from pathlib import Path
from io import BytesIO
from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
STUDIO = HERE.parent / "studio_safari"
sys.path.insert(0, str(STUDIO))
from portrait import polygon_mask, portrait_fixture

def unpack_runs(encoded):
    data = b64decode(encoded)
    return b"".join(bytes([data[i+2]])*int.from_bytes(data[i:i+2], "big")
                    for i in range(0, len(data), 3))

def benchmark_case(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    _, meta, file = portrait_fixture(HERE.parents[4], path)
    guidance = meta["guidance"]
    data = b64decode(file["bytes"])
    with Image.open(BytesIO(data)) as im:
        rgb = im.convert("RGB")
    protected = polygon_mask(spec["protected"], rgb.size)
    silhouette = polygon_mask(spec.get("ash_hair", spec["hair"]), rgb.size)
    if "ash_part_lock" in spec:
        protected = ImageChops.lighter(protected, polygon_mask(spec["ash_part_lock"], rgb.size))
    soft_alpha = guidance.get("ash_alpha", guidance["alpha"])
    assert len(unpack_runs(soft_alpha)) == rgb.width*rgb.height
    as64 = lambda b: b64encode(b).decode("ascii")
    # Reconstruct the allowed envelope from reviewed annotations, not output bits.
    return dict(name=path.stem, width=rgb.width, height=rgb.height, rgb=as64(rgb.tobytes()),
                support=as64(bytes(bool(x) for x in silhouette.tobytes())),
                locked=as64(bytes(bool(x) for x in protected.tobytes())), matte=soft_alpha_bytes(soft_alpha, as64))

def soft_alpha_bytes(data, as64):
    return as64(unpack_runs(data))

if __name__ == "__main__":
    paths = [STUDIO / "portrait-fixture.json", *(STUDIO / "cohort" / (n+".json")
             for n in ["light", "curl", "fringe"])]
    print(json.dumps([benchmark_case(path) for path in paths], separators=(",", ":")))
