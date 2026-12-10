"""Build-time assembly only; runtime uses verified local in-memory binaries."""
import argparse,base64,gzip,hashlib,json,re
from pathlib import Path
P=Path(__file__).resolve().parent
TABLE={'module':'mjs','loader':'js','wasm':'wasm','face':'tflite','hair':'tflite','multi':'tflite'}
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--assets',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
 p.add_argument('--private-review',action='store_true',help='Explicitly compile a local reviewer build; never authorizes release')
 a=p.parse_args()
 pins=json.loads((P/'asset-lock.json').read_text())
 for k,s in pins.items():
  raw=(a.assets/(k+'.'+TABLE[k])).read_bytes()
  if len(raw)!=s['size'] or hashlib.sha256(raw).hexdigest()!=s['hash']:raise SystemExit('Invalid pinned asset '+k)
  s['payload']=base64.b64encode(gzip.compress(raw,mtime=0)).decode('ascii')
  s.pop('url',None)
 def module(file,name,e):
  source=re.sub(r'^export ', '',(P/file).read_text(),flags=re.M)
  source=re.sub(r"^import \{traceStrand\} from './strand.mjs';\n", "const {traceStrand}=ABCStrand;\n",source)
  return 'const '+name+'=(()=>{'+source+'\nreturn {'+e+'};})();\n'
 script='const ABC_PRIVATE_REVIEW='+str(a.private_review).lower()+';\n'+''.join([module('session.mjs','ABCSession','createLiveCaptureSession'),
        module('strand.mjs','ABCStrand','traceStrand'),
        module('matte.mjs','ABCMatte','buildMatte,renderDiagnostic,disposeMatte'),
        module('vision.mjs','ABCVision','createVision'),
        module('target-color.mjs','ABCColor','prepareColorFrame') if a.private_review else 'const ABCColor=null;\n',
        (P/'shell.js').read_text()])
 marker='<!-- ABC_BUILD_INJECTION -->'; html=(P/'index.html').read_text()
 if html.count(marker)!=1:raise SystemExit('invalid assembly marker')
 payload='<script type="application/json" id="local-assets">'+json.dumps(pins,separators=(',',':')).replace('<','\\u003c')+'</script>'
 html=html.replace(marker,payload+'<script>'+script.replace('</script','<\\/script')+'</script>')
 a.out.write_text(html);print(hashlib.sha256(a.out.read_bytes()).hexdigest())
if __name__=='__main__':main()
