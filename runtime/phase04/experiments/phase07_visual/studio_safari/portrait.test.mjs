import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import test from "node:test";
import {runReviewedPortrait} from "./portrait.mjs";
import {auditOutput} from "../live_device/engine.mjs";

const script=decodeURIComponent(new URL("portrait.py",import.meta.url).pathname);
const {pixels, guidance}=JSON.parse(execFileSync("python",["-c",`
from base64 import b64decode,b64encode
from io import BytesIO
from PIL import Image
from pathlib import Path
import json,sys
here=Path(sys.argv[1]).parent
sys.path.insert(0,str(here))
from portrait import portrait_fixture
_, desc, file=portrait_fixture(here.parents[4],here/"portrait-fixture.json")
with Image.open(BytesIO(b64decode(file["bytes"]))) as im:
 print(json.dumps(dict(pixels=b64encode(im.tobytes()).decode(),guidance=desc["guidance"])))
`,script],{encoding:"utf8"}));
const source=new Uint8Array(Buffer.from(pixels,"base64"));
const base={rgb:source,width:512,height:340,guidance};
test("portrait palettes stay inside reviewed guide with original byte identity elsewhere",()=>{
  const hashes=[];
  for(const variant of ["COPPER","ASH"]){
    const result=runReviewedPortrait({...base,variant},auditOutput);
    assert.equal(result.status,"REVIEW_ONLY");
    assert.ok(result.audit.changed_inside>40000);
    assert.equal(result.audit.changed_outside,0);
    assert.equal(result.audit.changed_protected,0);
    for(const [x,y] of [[263,134],[257,183],[252,241],[45,30],[474,65],[256,315]]){
      const at=(y*512+x)*3;
      assert.deepEqual(result.pixels.subarray(at,at+3),source.subarray(at,at+3));
    }
    hashes.push(result.pixels);
  }
  assert.notDeepEqual(hashes[0],hashes[1]);
  assert.deepEqual(source,new Uint8Array(Buffer.from(pixels,"base64")));
});
test("malformed or overlapping masks, and rejected independent audit, produce no pixels",()=>{
  for(const args of [
    {...base,guidance:{...guidance,alpha:"AAAA"}},
    {...base,guidance:{...guidance,alpha:guidance.protected}},
    {...base,width:300}
  ]){
    const r=runReviewedPortrait({...args,variant:"COPPER"},auditOutput);
    assert.equal(r.status,"UNAVAILABLE");
    assert.equal(r.pixels,null);
  }
  assert.equal(runReviewedPortrait({...base,variant:"COPPER"},()=>({passed:false})).pixels,null);
});

test("palette corrections are gentle at the edge and ash reduces warmth without a blue cast",()=>{
  for(const variant of ["ASH","COPPER"]){
    const r=runReviewedPortrait({...base,variant},auditOutput);
    let maximum=0, edges=0, reddishInput=0, reddishOutput=0, neutralCount=0;
    for(let i=513;i<r.editable.length-513;i++){
      if(!r.editable[i])continue;
      const j=i*3;
      if([i-1,i+1,i-512,i+512].some(k=>!r.editable[k])){
        edges++;
        for(let c=0;c<3;c++) maximum=Math.max(maximum,Math.abs(r.pixels[j+c]-source[j+c]));
      }
      if(source[j]-source[j+2]>6 && r.pixels[j]!==source[j]){
        neutralCount++;
        reddishInput+=source[j]-source[j+2];
        reddishOutput+=r.pixels[j]-r.pixels[j+2];
      }
    }
    assert.ok(maximum<=8, "edge color delta exceeds the portrait limit");
    assert.ok(edges>300 && neutralCount>10000);
    if(variant==="ASH") {
      assert.ok(reddishOutput>=0);
      assert.ok(reddishOutput<reddishInput*0.88);
    }
    else assert.ok(reddishOutput<reddishInput+neutralCount*25);
  }
});
