import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createContext,Script} from "node:vm";
import test from "node:test";

const html=readFileSync(process.env.ABC_LIVE_DEVICE_HTML,"utf8");
const blob=html.match(/id="data">([\s\S]*?)<\/script>/)[1];
const pack=JSON.parse(blob);
const code=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const rt=new Script(code+"\nLiveRuntime;").runInContext(createContext({Uint8Array,Float32Array}));
test("built production variant contains no prerecorded probabilities and no upload",()=>{
  assert.equal(pack.fixtures.length,5);
  assert.ok(pack.fixtures.every(f=>!("proposal" in f)));
  assert.equal(pack.fixtures.filter(f=>f.review).length,1);
  assert.match(code,/const isPreviewHarness=false;/);
  assert.doesNotMatch(html,/getUserMedia|type="file"|localStorage|indexedDB/);
  assert.equal(Object.keys(pack.assets.files).length,5);
  for(const f of Object.values(pack.assets.files))assert.ok(html.includes(f.url)&&/^[a-f0-9]{64}$/.test(f.hash));
});
test("agreement proposes only where both models support hair and the guard permits",()=>{
  const n=256, mk=(c)=>Array.from({length:c},()=>new Float32Array(n));
  const a=mk(2),b=mk(6);a[1].fill(.9,20,140);b[1].fill(.8,20,140);b[3][24]=.7;
  const q=rt.fuse(a,b,{assetId:"synthetic"},"fixture");
  assert.equal(q.stats.agreement_iou,1);
  assert.equal(q.stats.proposal_pixels,119);
  assert.equal(q.proposal.locked[24],1);
  assert.equal(q.proposal.matte[24],0);
  assert.equal(q.proposal.scope.assetId,"synthetic");
  b[1].fill(0);assert.equal(rt.fuse(a,b,{},"fixture").proposal,null);
});
test("bilinear resizing keeps exact frame coordinates and rejects invalid tensors",()=>{
  const m=rt.resize(Float32Array.from([0,1,1,0]),2,2,3,3);
  assert.equal(m[0],0);assert.equal(m[4],.5);assert.equal(m[8],0);
  assert.throws(()=>rt.resize(new Float32Array([NaN]),1,1,3,3),/MODEL_OUTPUT_INVALID/);
});
