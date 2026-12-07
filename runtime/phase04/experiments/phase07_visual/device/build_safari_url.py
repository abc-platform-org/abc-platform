"""Wrap the already-verified ABC browser probe in a compact offline Safari address."""
import argparse
import base64
import gzip
import hashlib
from pathlib import Path
from urllib.parse import quote

PROBE_SHA256 = "b00a8c4cd74284436e64646f4d4d2ea6f4b029149b4d335587c6704e12d8d48e"
MAX_ADDRESS_BYTES = 32_000
PREFIX = "data:text/html;charset=utf-8,"
SHELL = """<!doctype html>
<html lang="fa" dir="rtl">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'">
<title>باز کردن آزمون آفلاین ABC</title>
<p id="launcher">آزمون مستقیم ABC در حال باز شدن است. ماندن روی این پیام یعنی مرحلهٔ باز کردن آدرس هنوز کامل نشده.</p>
<script>
(async () => {
  const status = document.getElementById("launcher");
  try {
    const bytes = Uint8Array.from(atob("@PAYLOAD@"), character => character.charCodeAt(0));
    const unpacked = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    const html = await new Response(unpacked).text();
    // The builder admits only the previously verified private synthetic probe,
    // and the packed document makes no external requests or calls.
    document.open();
    document.write(html);
    document.close();
  } catch (error) {
    status.textContent = "سافاری نتوانست نسخهٔ آفلاین را باز کند. آزمون اجرا نشده است.";
  }
})();
</script>
</html>"""


def build_address(probe):
    if hashlib.sha256(probe).hexdigest() != PROBE_SHA256:
        raise ValueError("refusing a file that is not the verified ABC synthetic probe")
    packed = gzip.compress(probe, mtime=0)
    shell = SHELL.replace("@PAYLOAD@", base64.b64encode(packed).decode("ascii"))
    address = PREFIX + quote(shell, safe="=+/")
    if len(address) > MAX_ADDRESS_BYTES:
        raise ValueError("address exceeds the launcher's tested length budget")
    return address


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(build_address(args.probe.read_bytes()).encode("ascii"))
