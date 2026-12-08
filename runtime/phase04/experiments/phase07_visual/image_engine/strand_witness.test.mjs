import assert from "node:assert/strict";
import test from "node:test";
import {PIXEL,STRAND_WITNESS,classifySyntheticPlates,auditStrandEdits} from "./strand_witness.mjs";
import {SCENES,makeStrandFixture} from "./strand_fixture.mjs";
import {replayStrands} from "./strand_replay.mjs";

for(const scene of SCENES)test("separates exact labeled strands: "+scene,()=>{
  const f=makeStrandFixture(scene),r=classifySyntheticPlates({...f,contract:STRAND_WITNESS});
  for(let i=0;i<f.alpha.length;i++){
    let expected=PIXEL.LOCKED;
    if(!f.hardLock[i]&&f.reviewedRegion[i]){
      expected=f.alpha[i]===255?PIXEL.OPAQUE_HAIR:f.alpha[i]===0?PIXEL.BACKDROP:PIXEL.MIXED;
    }
    assert.equal(r.labels[i],expected,`${scene} mismatch at ${i}`);
  }
  const outcome=replayStrands(scene).audit;
  assert.equal(outcome.status,scene==="NO_HAIR"?"WITHHELD":"SYNTHETIC_ISOLATION_PASS");
  assert.equal(outcome.customer_release_authorized,false);
});

test("whole pair is withheld on a channel mismatch or impossible negative delta",()=>{
  for(const mode of ["mismatch","negative"]){
    const f=makeStrandFixture("CROSSED");
    const i=f.alpha.findIndex((a,p)=>a===167&&!f.hardLock[p]&&f.reviewedRegion[p]);
    if(mode==="mismatch")f.lightPlate[i*3]++;
    else f.lightPlate.fill(0,i*3,i*3+3);
    const r=classifySyntheticPlates({...f,contract:STRAND_WITNESS});
    assert.equal(r.reason,"INCONSISTENT_PLATES");
    assert.equal(r.labels,null);
  }
});

test("hard locks and canonical plane validation are mandatory",()=>{
  const f=makeStrandFixture("STRAIGHT");
  assert.equal(classifySyntheticPlates(f).reason,"SYNTHETIC_CONTRACT_REQUIRED");
  assert.equal(classifySyntheticPlates({...f,contract:STRAND_WITNESS,lightPlate:null}).reason,"INVALID_CANONICAL_PLANES");
  f.hardLock[0]=2;
  assert.equal(classifySyntheticPlates({...f,contract:STRAND_WITNESS}).reason,"INVALID_CANONICAL_PLANES");
});

test("a single RGB value can represent both opaque hair and unchanged skin",()=>{
  const f=makeStrandFixture("WARM_SIMILAR");
  const i=f.alpha.findIndex((a,p)=>a===255&&!f.hardLock[p]&&f.reviewedRegion[p]);
  const y=Math.floor(i/f.width), j=y*f.width+10;
  assert.equal(f.alpha[j],0);
  assert.deepEqual(f.original.slice(i*3,i*3+3),f.original.slice(j*3,j*3+3));
  const r=classifySyntheticPlates({...f,contract:STRAND_WITNESS});
  assert.equal(r.labels[i],PIXEL.OPAQUE_HAIR);assert.equal(r.labels[j],PIXEL.BACKDROP);
});

test("one pixel changed in mixed, skin or a hard lock fails the independent check",()=>{
  const f=makeStrandFixture("CROSSED");
  const indexes=[
    f.alpha.findIndex((a,p)=>a===167&&!f.hardLock[p]&&f.reviewedRegion[p]),
    f.alpha.findIndex((a,p)=>a===0&&!f.hardLock[p]&&f.reviewedRegion[p]),
    f.alpha.findIndex((a,p)=>a===255&&f.hardLock[p]),
  ];
  for(let k=0;k<indexes.length;k++){
    assert.notEqual(indexes[k],-1);
    const candidate=f.original.slice();
    for(let i=0;i<f.alpha.length;i++)if(f.alpha[i]===255&&!f.hardLock[i]&&f.reviewedRegion[i])candidate[3*i]++;
    const clean=auditStrandEdits({...f,candidate});
    assert.equal(clean.status,"SYNTHETIC_ISOLATION_PASS");
    candidate[3*indexes[k]]++;
    const result=auditStrandEdits({...f,candidate});
    assert.equal(result.status,"WITHHELD");
    assert.equal(result.counts[["changedMixed","changedBackdrop","changedHardLock"][k]],1);
  }
});

test("near-opaque alpha of 254 is not silently rounded to editable",()=>{
  const r=classifySyntheticPlates({contract:STRAND_WITNESS,width:1,height:1,
    darkPlate:new Uint8Array([100,110,120]),lightPlate:new Uint8Array([101,111,121]),
    hardLock:new Uint8Array([0]),reviewedRegion:new Uint8Array([1])});
  assert.equal(r.labels[0],PIXEL.MIXED);
  assert.equal(r.status,"WITHHELD");
});
