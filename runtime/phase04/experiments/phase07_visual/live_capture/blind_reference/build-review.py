"""Build one offline HTML tool for independent pixel labeling."""
import argparse
from pathlib import Path
import re

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--out",type=Path,required=True)
a=p.parse_args()
d=Path(__file__).resolve().parent
html=(d/"annotate.html").read_text()
source=re.sub(r"^export ", "", (d/"reference.mjs").read_text(), flags=re.M)+"\n"+(d/"annotation-shell.js").read_text()
marker="<!-- ABC_REFERENCE_CODE -->"
if html.count(marker)!=1:
    raise ValueError("missing build slot")
a.out.write_text(html.replace(marker,"<script>"+source.replace("</script","<\\/script")+"</script>"))
