import test from "node:test";
import assert from "node:assert/strict";
import {assessAshContour,ZONES} from "./contour_acceptance.mjs";

// These labels are authored before any output. Each of the five regions has
// 40 warm hair pixels. The final two are an independent protected/background pair.
function fixture(){
  const n=202,source=new Uint8Array(n*3),output=new Uint8Array(n*3);
  const reference=new Uint8Array(n),regions=new Uint8Array(n);
  const proposal=new Uint8Array(n),foldedLock=new Uint8Array(n);
  for(let i=0;i<n;i++){
    source.set([170,138,100],i*3);
    output.set(i<200?[166,137,119]:[170,138,100],i*3);
    if(i<200) {reference[i]=2;regions[i]=1+Math.floor(i/40);proposal[i]=255;}
  }
  reference[200]=1;foldedLock[200]=1;
  return {source,output,reference,regions,proposal,foldedLock,enginePassed:true};
}
const restore=(f,i)=>f.output.set(f.source.subarray(i*3,i*3+3),i*3);
test("all zones pass only as a synthetic numeric observation",()=>{
  const r=assessAshContour(fixture());
  assert.equal(r.status,"SYNTHETIC_REGIONAL_CHECK_PASS");
  assert.deepEqual(r.rows.map(x=>x.region),ZONES);
  assert.ok(r.rows.every(x=>x.covered===40));
});
for(let region=0;region<ZONES.length;region++) test("one weak region is not hidden by aggregate: "+ZONES[region],()=>{
  const f=fixture();
  for(let i=40*region;i<40*region+8;i++) {
    restore(f,i);
    if(i%40<3) f.foldedLock[i]=1;
    else if(i%40<5) f.proposal[i]=0;
  }
  const r=assessAshContour(f);
  assert.equal(r.reason,"REGIONAL_EFFECT_INCOMPLETE");
  assert.deepEqual(r.rows[region],{region:ZONES[region],eligible:40,locked:3,
    not_proposed:2,insufficient_tone:3,covered:32,coverage:.8,passed:false});
});
test("reject protected, tightened lock, and outside edits",()=>{
  for(const i of [0,200,201]){
    const f=fixture();
    f.foldedLock[0]=1;f.output[i*3]++;
    assert.equal(assessAshContour(f).reason,"PROTECTED_OR_OUTSIDE_CHANGED");
  }
});
test("insufficient sample, corrupt label or failed upstream check is never a pass",()=>{
  const f=fixture();f.regions.fill(0,0,40);
  assert.equal(assessAshContour(f).reason,"MISSING_REGIONAL_EVIDENCE");
  f.regions[200]=1;
  assert.equal(assessAshContour(f).reason,"INVALID_REFERENCE_LABEL");
  assert.equal(assessAshContour({...fixture(),enginePassed:false}).reason,"ENGINE_OR_REFERENCE_UNQUALIFIED");
});
