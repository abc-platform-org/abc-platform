/** Reproduce numeric evidence only; this cannot grant device, specialist or release acceptance. */
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {runReviewedPortrait} from "./portrait.mjs";
import {auditOutput} from "../live_device/engine.mjs";
import {checkAddedSeams} from "./visual-guard.mjs";

const version="ABC-L07-STUDIO-SAFARI-0.3.3";
const baseline="d12cb6b1c6b1fd0a44f358be35d12001f0626a07";
const keys=["portrait","light","curl","fringe"];
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const source=JSON.parse(execFileSync("python",["-c",`
from base64 import b64decode,b64encode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from PIL import Image
import json,re,sys,tempfile
here=Path(sys.argv[1])
sys.path.insert(0,str(here))
from build import build
with tempfile.TemporaryDirectory() as tmp:
 path=Path(tmp)/"studio.html"
 build(path)
 raw=path.read_bytes()
 pack=json.loads(re.search('id="abc-color-data">(.*?)</script>',raw.decode())[1])
 fixtures={}
 for key in sys.argv[2:]:
  asset=b64decode(pack["fixtures"][key]["bytes"])
  digest=sha256(asset).hexdigest()
  with Image.open(BytesIO(asset)) as im:
   rgb=im.convert("RGB")
   fixtures[key]=dict(asset_sha256=digest,width=rgb.width,height=rgb.height,
    guidance=pack["assets"][digest]["guidance"],rgb=b64encode(rgb.tobytes()).decode())
 print(json.dumps(dict(bundle_sha256=sha256(raw).hexdigest(),version=pack["version"],fixtures=fixtures)))
`,fileURLToPath(new URL(".",import.meta.url)),...keys],{encoding:"utf8",maxBuffer:10*1024*1024}));
if(source.version!==version)throw Error("qualification was pinned to another build");
const rows=[];
for(const key of keys){
  const f=source.fixtures[key];
  const rgb=new Uint8Array(Buffer.from(f.rgb,"base64"));
  for(const variant of ["ASH","COPPER"]){
    const result=runReviewedPortrait({rgb,width:f.width,height:f.height,guidance:f.guidance,variant},auditOutput);
    if(result.status!=="REVIEW_ONLY"||!result.audit?.passed||result.audit.changed_outside||result.audit.changed_protected) {
      throw Error("nonpassing numeric case: "+key+"/"+variant);
    }
    const required=key==="light"||key==="fringe";
    if(required && (!result.visualRisk?.passed||result.visualRisk.suspicious!==0))throw Error("seam guard failed: "+key);
    if(key==="light"&&variant==="ASH" && !result.tonalCoverage?.passed)throw Error("tonal coverage failed");
    rows.push({fixture:f.guidance.portrait,palette:variant,asset_sha256:f.asset_sha256,
      original_rgb_sha256:sha(rgb),output_rgb_sha256:sha(result.pixels),
      shape:{width:f.width,height:f.height},pixel_isolation:result.audit,
      added_seam_check:result.visualRisk??null,tonal_coverage:result.tonalCoverage??null,engineering_disposition:"REVIEW_ONLY"});
    result.pixels.fill(0);result.editable.fill(0);
  }
  rgb.fill(0);
}
// Counterexample: all changes are inside the approved region, but their abrupt
// seam must be rejected. This is separate evidence from the photographed cases.
const w=96,h=64, rgb=new Uint8Array(w*h*3).fill(110), out=rgb.slice();
const weights=new Uint8Array(w*h),region=new Uint8Array(w*h),locks=new Uint8Array(w*h);
for(let y=8;y<56;y++)for(let x=29;x<62;x++){const i=y*w+x;out[3*i]+=32;weights[i]=255;region[i]=1;}
const isolated=auditOutput(rgb,out,region,locks);
const seam=checkAddedSeams(rgb,out,weights,w,h,8);
if(!isolated.passed||seam.passed||seam.suspicious===0)throw Error("negative control did not distinguish the gates");
process.stdout.write(JSON.stringify({
  id:"ABC-L07-IMG-COVERAGE-01",version,comparison_baseline:baseline,
  html_sha256:source.bundle_sha256,
  scope:"PINNED_SYNTHETIC_OFFLINE_PIXEL_REPLAY_ONLY",
  rows,negative_control:{pixel_isolation:isolated,added_seam_check:seam,expected:"WITHHOLD"},
  customer_release:false,phase_07_accepted:false
},null,2)+"\n");
