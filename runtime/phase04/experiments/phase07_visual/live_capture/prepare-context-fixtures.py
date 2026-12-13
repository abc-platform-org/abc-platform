"""Freeze variant frames and sampling locations from a local licensed fixture set."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil

import numpy as np
from PIL import Image

spec = importlib.util.spec_from_file_location("patch", Path(__file__).with_name("train-strand-model.py"))
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sources", type=Path, help="Manifest whose items already point to hashed RGB PNGs and label PNGs")
    p.add_argument("out", type=Path)
    a = p.parse_args()
    sources, _ = patch.audit(a.sources)
    a.out.mkdir(parents=True, exist_ok=True)
    frames = []
    for j, item in enumerate(sources):
        k = item["id"]
        if not k.isalnum() or not k.isascii():
            raise ValueError("invalid fixture identifier")
        image, labels = patch.load(a.sources.parent, item)
        for key in ("source", "labels"):
            name = item[key]
            if Path(name).name != name:
                raise ValueError("expected local fixture basenames")
            shutil.copyfile(a.sources.parent / name, a.out / name)
        rng = np.random.default_rng(8897+j)
        coords,counts = [],[]
        for cls in (1,2):
            y,x = np.nonzero(labels==cls)
            if item["partition"]=="train" and len(y)>900:
                take=np.sort(rng.choice(len(y),900,replace=False))
                x,y=x[take],y[take]
            counts.append(len(y))
            coords.extend(np.column_stack((x,y)).ravel().tolist())
        positions=a.out/f"{k}-points.json"
        positions.write_text(json.dumps(coords,separators=(",",":"))+chr(10))
        for v,rgb in patch.variants(image):
            f=a.out/f"{k}-{v}.png"
            Image.fromarray(rgb).save(f)
            frames.append({"id":k,"partition":item["partition"],"variant":v,"file":f.name,
                "sha256":patch.file_hash(f),"positions":positions.name,
                "positionsSha256":patch.file_hash(positions),"counts":counts})
    (a.out/"manifest.json").write_text(json.dumps({"sources":sources,"frames":frames},indent=2,ensure_ascii=False)+chr(10))


if __name__ == "__main__":
    main()
