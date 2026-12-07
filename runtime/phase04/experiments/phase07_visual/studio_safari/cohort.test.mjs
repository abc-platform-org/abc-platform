import test from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {runReviewedPortrait} from "./portrait.mjs";
import {auditOutput} from "../live_device/engine.mjs";

const root=decodeURIComponent(new URL("cohort/",import.meta.url).pathname);
const forbidden={
  light:[[158,178],[161,272],[158,355],[18,72],[301,220],[159,437]],
  curl:[[158,152],[159,229],[156,272],[158,367],[17,39],[300,425]],
  fringe:[[158,183],[159,256],[153,344],[236,140],[247,153],[251,178],[259,193],[267,164],[15,75],[305,425]]
};
for(const [key,lockedSamples] of Object.entries(forbidden)){
  const {pixels,guidance,width,height}=JSON.parse(execFileSync("python",["-c",`
from base64 import b64decode,b64encode
from io import BytesIO
from pathlib import Path
from PIL import Image
import sys,json
here=Path(sys.argv[1]).resolve().parent
sys.path.insert(0,str(here))
from portrait import portrait_fixture
_, desc, file=portrait_fixture(here.parents[4],Path(sys.argv[1])/(sys.argv[2]+".json"))
with Image.open(BytesIO(b64decode(file["bytes"]))) as im:
 print(json.dumps(dict(pixels=b64encode(im.tobytes()).decode(),guidance=desc["guidance"],width=im.width,height=im.height)))
`,root,key],{encoding:"utf8"}));
  const source=new Uint8Array(Buffer.from(pixels,"base64"));
  for(const variant of ["ASH","COPPER"])test(key+" / "+variant+" preserves the manual skin/background sentinels",()=>{
    const r=runReviewedPortrait({rgb:source,width,height,guidance,variant},auditOutput);

    assert.equal(r.status,"REVIEW_ONLY");
    assert.ok(r.audit.changed_inside>=25000);
    assert.equal(r.audit.changed_outside,0);
    assert.equal(r.audit.changed_protected,0);
    for(const [x,y] of lockedSamples){
      const offset=(y*width+x)*3;
      assert.deepEqual(r.pixels.subarray(offset,offset+3),source.subarray(offset,offset+3),key+" "+x+","+y);
    }
    assert.equal(r.identity_verified,false);
    assert.equal(r.customer_release_authorized,false);
    if(key!=="curl"){
      assert.equal(r.visualRisk.passed,true);
      assert.equal(r.visualRisk.suspicious,0);
      assert.ok(r.visualRisk.inspected>9000);
      assert.ok(r.visualRisk.max<=(key==="light"&&variant==="ASH"?8:5));
      if(key==="light"&&variant==="ASH") {
        assert.equal(r.tonalCoverage.passed,true);
        assert.equal(r.tonalCoverage.zones.length,6);
        assert.ok(r.tonalCoverage.contour.every(p=>p.passed));
        // Sample the visible scalp part independently from the shared face locks.
        for(const y of [53,64,79,95]) {
          const at=(y*width+168)*3;
          assert.deepEqual(r.pixels.subarray(at,at+3),source.subarray(at,at+3));
        }
      }
    }
  });
}
