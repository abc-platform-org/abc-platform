"""Measure local fixture-only decoded-pixel QA. Not a production SLO."""
from concurrent.futures import ThreadPoolExecutor
import json
import math
import statistics
import time

from abc_foundation.synthetic_capture_quality import _sample
from abc_foundation.synthetic_preview_visual import PALETTES, PROFILE, render_calibration


def measure(repetitions=20):
    if type(repetitions) is not int or not 2<=repetitions<=200:
        raise ValueError("run 2–200 repetitions per case")
    cases=[]
    known=[]
    for fixture in ("REFERENCE","REFERENCE_ALT"):
        pixels=_sample(fixture).convert("RGB").tobytes()
        for variant in PALETTES:
            # Warm up Pillow, then time the in-memory transform and independent QA.
            stable=render_calibration(pixels,variant)
            known.append((pixels,variant,stable.preview_digest))
            sampled=[]
            for _ in range(repetitions):
                start=time.perf_counter_ns()
                answer=render_calibration(pixels,variant)
                sampled.append((time.perf_counter_ns()-start)/1_000_000)
                if answer!=stable:
                    raise RuntimeError("non-reproducible local calibration evidence")
            cases.append({"fixture":fixture,"variant":variant,"runs":repetitions,
                "p50_ms":round(statistics.median(sampled),3),
                "p95_ms":round(sorted(sampled)[math.ceil(.95*len(sampled))-1],3),
                "changed_inside":stable.changed_inside,"source_digest":stable.source_digest,
                "output_digest":stable.preview_digest})
    # A small parallel batch estimates local CPU throughput, not SaaS capacity.
    def render_one(task):
        pixels,variant,expected=task
        if render_calibration(pixels,variant).preview_digest!=expected:
            raise RuntimeError("parallel calibration produced a different artifact")

    batch=known*4
    start=time.perf_counter_ns()
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(render_one,batch))
    wall_seconds=(time.perf_counter_ns()-start)/1_000_000_000
    return {"parallel_batch":{"workers":4,"samples":len(batch),"wall_ms":round(wall_seconds*1000,3),
                              "renders_per_second":round(len(batch)/wall_seconds,3)},
            "scope":"SYNTHETIC_LOCAL_CPU_ONLY","profile":PROFILE,"cases":cases,
            "includes_browser_or_storage":False,"production_capacity_attested":False}


if __name__=="__main__":
    print(json.dumps(measure(),indent=2,sort_keys=True))
