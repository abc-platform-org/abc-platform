"""Run fixed real development frames through automatic color-line matting."""
import argparse
import json
from pathlib import Path
import sys
from solve import refine

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"segment_anything"))
from slimsam import run

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for a in ("weights","fields","manifest"):p.add_argument(a,type=Path)
    r=run(p.parse_args(),evaluate_edge=refine)
    r["id"]="ABC-L07-FRACTIONAL-COLOR-LINE-16"
    r["evidence"]="REAL_DEVELOPMENT_ALPHA_PROPOSAL_ONLY"
    print(json.dumps(r,indent=2))
