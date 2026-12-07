"""Build the actual ABC reference studio with a synthetic-only color-workbench slot."""
import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re

from portrait import portrait_fixture

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
STUDIO = ROOT / "prototypes/phase03/reference-workspace/studio-workspace"
VISUAL = HERE.parent
ASSETS = VISUAL / "ios_probe/App/ProbeAssets"


def read(path):
    return path.read_text(encoding="utf-8")


def inline_js(script):
    if re.search(r"</script", script, re.IGNORECASE):
        raise ValueError("unexpected closing script tag")
    return "<script>\n" + script + "\n</script>"


def build(output):
    reference = read(STUDIO / "index.html")
    studio = read(STUDIO / "studio.js")
    if "ABC_COLOR_TRIAL?.mount" not in studio:
        raise ValueError("missing color adapter hook on actual reference studio")
    webps = {}
    # Existing fictional Studio assets, embedded to avoid requests on every render.
    for name in ("m0", "m1", "m2", "w0", "w1", "w2"):
        raw = (STUDIO / "assets" / (name + ".webp")).read_bytes()
        webps[name] = "data:image/webp;base64," + b64encode(raw).decode()
    original = re.search(r'<script type="application/json" id="data">(.*?)</script>', read(ASSETS / "probe.html"))
    descriptors = json.loads(original.group(1))["assets"]
    fixtures = {}
    for ext, mime in (("png", "image/png"), ("jpg", "image/jpeg")):
        path = ASSETS / ("ABC-synthetic." + ext)
        raw = path.read_bytes()
        descriptor = descriptors[sha256(raw).hexdigest()]
        if descriptor["mime"] != mime:
            raise ValueError("fixture metadata mismatch")
        fixtures[ext] = {"name": path.name, "mime": mime, "bytes": b64encode(raw).decode()}
    portrait_hash, portrait_descriptor, portrait_file = portrait_fixture(ROOT, HERE / "portrait-fixture.json")
    descriptors[portrait_hash] = portrait_descriptor
    fixtures["portrait"] = portrait_file
    for key in ("light","curl","fringe"):
        asset_hash, descriptor, fixture = portrait_fixture(ROOT, HERE / f"cohort/{key}.json")
        if asset_hash in descriptors:
            raise ValueError("duplicate portrait fixture")
        descriptors[asset_hash] = descriptor
        fixtures[key] = fixture
    payload = {"version":"ABC-L07-STUDIO-SAFARI-0.3.6","assets":descriptors,"fixtures":fixtures}
    payload = json.dumps(payload, sort_keys=True, separators=(",", ":")).replace("<", "\\u003c")
    expected = "const pic=(p,n)=>'assets/'+p+n+'.webp';"
    if studio.count(expected) != 1:
        raise ValueError("unexpected reference Studio asset mapper")
    studio = studio.replace(expected, "const embedded=" + json.dumps(webps) + ";const pic=(p,n)=>embedded[p+n];")
    # The standalone worker does not serve the prototype's external refinement page.
    studio, fallback_count = re.subn(r"^  const refinementLink=.*;$",
        """  const refinementLink=()=>globalThis.ABC_COLOR_TRIAL?"":'<p role="status">'+tr('آزمون رنگ بارگیری نشد.','The hair color trial did not load.')+'</p>';""",
        studio, flags=re.MULTILINE)
    if fallback_count != 1:
        raise ValueError("unexpected reference Studio refinement fallback")
    engine = read(VISUAL / "live_device/engine.mjs").replace("export function ", "function ")
    intake = read(VISUAL / "local_input/intake.mjs").replace("export function ", "function ").replace("export const ", "const ")
    style = read(STUDIO / "style.css") + "\n" + read(HERE / "trial.css")
    backdrop = b64encode((STUDIO / "assets/salon.webp").read_bytes()).decode()
    style = style.replace("url('assets/salon.webp')", "url('data:image/webp;base64," + backdrop + "')")
    if re.search(r"url\((?!'data:image/webp;base64,)", style):
        raise ValueError("unexpected external CSS resource")
    reference = re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]+>', "", reference)
    reference = re.sub(r"<link rel=\"stylesheet\"[^>]+>", lambda _: "<style>" + style + "</style>", reference)
    reference = re.sub(r"<script src=[^>]+></script>", "", reference)
    scripts = '<script type="application/json" id="abc-color-data">' + payload + "</script>"
    guard = read(HERE / "visual-guard.mjs").replace("export function ", "function ")
    coverage = read(HERE / "light-ash-qc.mjs").replace("export function ", "function ")
    # This script is embedded as classic JavaScript. Strip each known import, not just the first.
    portrait, import_count = re.subn(
        r'^import \{(?:checkLightAshCoverage|checkAddedSeams)\} from "\./(?:light-ash-qc|visual-guard)\.mjs";\n',
        "", read(HERE / "portrait.mjs"), flags=re.MULTILINE)
    if import_count != 2:
        raise ValueError("unexpected portrait imports in standalone Studio")
    portrait = portrait.replace("export function ", "function ")
    scripts += inline_js("\n".join((engine,intake,guard,coverage,portrait,read(HERE / "trial.js"))))
    scripts += inline_js(read(STUDIO / "fixture-pulse.js")) + inline_js(studio)
    reference = reference.replace("</body>", scripts + "</body>")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(reference, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
