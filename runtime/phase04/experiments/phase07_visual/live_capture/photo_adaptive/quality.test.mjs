import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {evaluateDevelopment} from './quality.mjs';
import {inferAppearance} from './appearance.mjs';
import {buildMatte,renderDiagnostic} from '../matte.mjs';

const manifest=readFileSync(new URL('./inputs.v10.freeze.json',import.meta.url));
const report=()=>JSON.parse(readFileSync(new URL('./replay.v10.json',import.meta.url)));
test('all real-photo report arms are rejected on the exact frozen cohort',()=>{
 const r=evaluateDevelopment(manifest,report());
 assert.equal(r.releaseAccepted,false);
 assert.equal(r.physicalIphone,'NOT_EVALUATED');
 for(const arm of Object.values(r.summary)){
  assert.equal(arm.status,'REJECTED');
  assert.ok(arm.findings.find(x=>x.id==='D01').reasons.includes('WARM_RESIDUAL_ON_MARKED_HAIR'));
  assert.ok(arm.findings.find(x=>x.id==='D03').reasons.includes('EXPECTED_PORTRAIT_NOT_RENDERED'));
  assert.ok(arm.findings.find(x=>x.id==='D05').reasons.includes('STRANDS_BELOW_85_PERCENT'));
 }
});
test('rejects substituted snapshots, denominator changes, missing and duplicate photos',()=>{
 const a=report(),b=report(),c=report(),d=report(),e=report();
 a.inputSha256='a'.repeat(64);
 b.results[0].balanced.skin--;
 c.results.pop();
 d.results[4]=d.results[0];
 e.results[2].status='REPLAYED';
 for(const r of [a,b,c,d,e])assert.throws(()=>evaluateDevelopment(manifest,r));
 assert.throws(()=>evaluateDevelopment(Buffer.concat([manifest,Buffer.from(' ')]),report()),/UNREGISTERED/);
});
test('one skin change fails, an otherwise perfect aggregate cannot cure one failed image',()=>{
 const r=report(),base=r.results[0].baseline;
 base.skinChanged=1;base.strandChanged=base.strand;base.warmRemaining=0;
 assert.deepEqual(evaluateDevelopment(manifest,r).summary.baseline.findings[0].reasons,['SKIN_CHANGED']);
 const good=r.results[0].conservative;
 good.strandChanged=good.strand;good.warmRemaining=0;good.skinChanged=0;
 const q=evaluateDevelopment(manifest,r);
 assert.deepEqual(q.summary.conservative.findings[0].reasons,[]);
 assert.equal(q.summary.conservative.status,'REJECTED');
});
test('appearance variants cannot claim external or device evidence',()=>{
 for(const key of ['releaseAccepted','independentReview','physicalIphone','routedInStudio']){
  const r=report();r[key]=true;
  assert.throws(()=>evaluateDevelopment(manifest,r),/NONLOCAL/);
 }
});
test('corrected masks preserve sources already locked by the camera engine',()=>{
 const w=104,h=104,n=w*h,px=new Uint8ClampedArray(n*4),
  hair=new Float32Array(n),skin=new Float32Array(n),other=new Float32Array(n);
 for(let i=0;i<n;i++){
  const H=(i/w|0)<36||i%w<24;
  px.set(H?[56,35,24,255]:[184,132,119,255],i*4);
  if(H)hair[i]=.98; else skin[i]=.98;
 }
 const f={rgba:px,width:w,height:h,hair,skin,other,face:{x:15,y:23,width:70,height:68}},
 base=buildMatte({...f,strands:true});
 for(const restore of [false,true]){
  const m=inferAppearance(f,base,{restore}),r=renderDiagnostic(px,m,'ash-brown');
  assert.equal(r.protectedWrites,0);
  assert.equal(m.alpha.some((a,i)=>base.lock[i]&&(a!==0||m.lock[i]!==1)),false);
 }
});
