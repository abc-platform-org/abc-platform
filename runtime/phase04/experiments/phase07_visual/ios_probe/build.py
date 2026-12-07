"""Generate the self-contained resources for the native iOS engineering probe."""
from pathlib import Path
import json
import re
from tempfile import TemporaryDirectory

from ..local_input.build import build as build_fixture_pack

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "App" / "ProbeAssets"
VERSION = "ABC-L07-IOS-DEVICE-0.1.0"


def build(output=ASSETS):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="abc-ios-fixtures-") as temp:
        fixture_dir = Path(temp)
        build_fixture_pack(fixture_dir)
        config_text = re.search(r'<script id="data" type="application/json">(.*?)</script>',
                                (fixture_dir / "index.html").read_text(encoding="utf-8")).group(1)
        config = json.loads(config_text)
        config["version"] = VERSION
        for asset in (fixture_dir / "fixtures").iterdir():
            (output / asset.name).write_bytes(asset.read_bytes())
    engine = (HERE.parent / "live_device" / "engine.mjs").read_text().replace("export function ", "function ")
    intake = (HERE.parent / "local_input" / "intake.mjs").read_text().replace("export function ", "function ").replace("export const ", "const ")
    app = (HERE / "probe.js").read_text()
    payload = json.dumps(config, separators=(",", ":"), sort_keys=True).replace("<", "\\u003c")
    html = f"""<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'">
<title>پیش‌نمایش ساختگی</title><style>body{{margin:0;background:#171322;color:#fff}}canvas{{display:block;width:auto;height:auto;max-width:100%;max-height:95vh;margin:auto}}canvas[hidden]{{display:none}}</style>
<canvas hidden aria-label="پیش‌نمایش ساختگی" width="1" height="1"></canvas>
<script type="application/json" id="data">{payload}</script><script>"use strict";
{engine}
{intake}
{app}
</script></html>
"""
    (output / "probe.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    build()
