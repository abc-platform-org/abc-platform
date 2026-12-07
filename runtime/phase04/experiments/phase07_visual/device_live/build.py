"""Build the live synthetic iPhone probe. No probabilities are bundled."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VISUAL = HERE.parent
def json_safe(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")

def wrapped(name, path, bind, export):
    src = path.read_text(encoding="utf-8")
    imports = re.findall(r"^import [^\n]+$", src, re.M)
    if len(imports) != len(bind):
        raise ValueError("unexpected inline dependency: "+name)
    src = re.sub(r"^import [^\n]+\n", "", src, flags=re.M)
    src = re.sub(r"^export (?=function |const )", "", src, flags=re.M)
    if re.search(r"^\s*(?:export|import)\s", src, re.M) or "</script" in src.lower():
        raise ValueError("unsupported inline code")
    return f"const {name}=(()=>{{\n" + "\n".join(bind) + "\n" + src + "\nreturn {" + ",".join(export) + "};})();"


APP_VERSION = "ABC-L07-LIVE-WEB-0.1.0"
lib=VISUAL/"image_engine"

def assemble(path):
    rows=json.loads(subprocess.check_output([sys.executable,str(lib/"portrait_benchmark.py")],text=True))
    import hashlib
    from base64 import b64decode
    cases=[]
    for r in rows:
        f = {k:r[k] for k in ("width","height","rgb","locked","support")}
        f |= dict(id=r["name"],sourceHash=hashlib.sha256(b64decode(r["rgb"])).hexdigest())
        if f["id"]=="light":
            a=json.loads((VISUAL/"studio_safari/cohort/light.json").read_text())
            bg,fn,clothes=a["protected"]
            def witnessed(*p):
                return {"status":"protected","polygons":p}
            f["review"]=dict(envelope=a["ash_hair"],regions=dict(
                face=witnessed(fn),neck=witnessed(fn),background=witnessed(bg),
                clothes=witnessed(clothes),scalp_part=witnessed(*a["ash_part_lock"])))
        cases.append(f)
    # Add a no-person control, distinct from the four locked photographs.
    from base64 import b64encode
    raw=bytes([128,114,100])*128*128
    zero=b64encode(bytes(128*128)).decode()
    cases.append(dict(id="blank",width=128,height=128,rgb=b64encode(raw).decode(),
        locked=zero,support=zero,sourceHash=hashlib.sha256(raw).hexdigest()))
    model_lock=json.loads((lib/"model_lock.json").read_text())
    assets=json.loads((HERE/"web_asset_lock.json").read_text())
    for spec,size,key in zip(model_lock["models"],[781618,16371837],["hair","multi"]):
        assets["files"][key]=dict(url=spec["url"],hash=spec["sha256"],size=size,type="application/octet-stream",labels=spec["labels"])
    pack=dict(version=APP_VERSION,scope="PINNED_SYNTHETIC_LIVE_BROWSER_INFERENCE",fixtures=cases,assets=assets)
    parts=[
        wrapped("Audit",VISUAL/"live_device/engine.mjs",[],["auditOutput"]),
        wrapped("Ash",lib/"ash.mjs",["const {auditOutput}=Audit;"],["ASH_CONTRACT","renderNaturalAsh"]),
        wrapped("Protection",lib/"protected_host.mjs",["const {ASH_CONTRACT,renderNaturalAsh}=Ash;"],["createIndependentLockHost","LOCK_DOMAINS"]),
        wrapped("Reviewed",lib/"reviewed_acquisition.mjs",["const {createIndependentLockHost,LOCK_DOMAINS}=Protection;"],["createReviewedAcquisition","REVIEW_CONTRACT"]),
        (HERE/"runtime.js").read_text(),(HERE/"ui.js").read_text()
    ]
    template=(HERE/"index.html").read_text()
    allowlist=" ".join(entry["url"] for entry in assets["files"].values())
    policy=("default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval' blob:; "
            "style-src 'unsafe-inline'; img-src data: blob:; connect-src blob: "+allowlist+
            "; form-action 'none'; base-uri 'none'")
    template=template.replace("<!--CSP-->",'<meta http-equiv="Content-Security-Policy" content="'+policy+'">')
    code="\n".join(parts)
    if "</script" in code.lower():raise ValueError("unexpected terminator")
    html=template.replace("<!--PAYLOAD-->",'<script type="application/json" id="data">'+json_safe(pack)+"</script>")
    html=html.replace("<!--CODE-->","<script>\n"+code+"\n</script>")
    path.write_text(html,encoding="utf-8")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    assemble(p.parse_args().out)
