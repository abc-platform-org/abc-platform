import {test} from 'node:test';
import assert from 'node:assert/strict';
import {field,separateContact} from './contact-geodesic.mjs';
import {buildMatte,renderDiagnostic} from '../matte.mjs';
import {readFileSync} from 'node:fs';

test('RGB boundaries cost more than propagation within a flat segment',()=>{
 const w=12,h=8,n=w*h,px=new Uint8ClampedArray(n*4),s=new Uint8Array(n),
  all=new Uint8Array(n).fill(1);
 for(let i=0;i<n;i++)px.set(i%w<5?[20,23,31,255]:[202,148,120,255],i*4);
 s[3*w+2]=1;
 const {d,at}=field(px,w,h,s,all,78);
 assert.equal(at[4*w+3],3*w+2);assert.ok(d[3*w+4]<3);
 assert.equal(at[3*w+6],-1);
 // A row boundary must not connect adjacent array offsets.
 const edges=new Uint8Array(n);edges[11]=1;edges[12]=1;
 const one=new Uint8Array(n);one[11]=1;
 assert.equal(field(px,w,h,one,edges,200).at[12],-1);
});

test('single-frame experiments preserve locked skin and opaque raster shape',()=>{
 const w=128,h=128,n=w*h,px=new Uint8ClampedArray(n*4),
  hair=new Float32Array(n),skin=new Float32Array(n),other=new Float32Array(n);
 for(let i=0;i<n;i++){
  const x=i%w,y=i/w|0,H=y<39||(x<38&&y<86);
  px.set(H?[65,33,22,255]:[219,163,137,255],i*4);
  if(H)hair[i]=.96;else skin[i]=.99;
 }
 const frame={rgba:px,width:w,height:h,hair,skin,other,face:{x:28,y:31,width:69,height:75}};
 const base=buildMatte({...frame,strands:true});
 for(const restore of [false,true]){
  const m=separateContact(frame,base,{restore});
  assert.equal(m.alpha.length,n);
  for(let i=0;i<n;i++)if(base.lock[i]){
   assert.equal(m.lock[i],1);assert.equal(m.alpha[i],0);
  }
  const out=renderDiagnostic(px,m,'ash-brown');
  assert.equal(out.protectedWrites,0);
  assert.ok(out.changedPixels>200);
 }
});

test('immutable real-photo replay never becomes release acceptance',()=>{
 const read=u=>JSON.parse(readFileSync(new URL(u,import.meta.url),'utf8'));
 const r=read('./replay.v9.json'),old=read('../internal_reference/replay.v8.json');
 assert.equal(r.networkRequests,0);assert.equal(r.renderer,'UNCHANGED_ASH_BROWN');
 for(const k of ['routedInStudio','independentReview','physicalIphone','releaseAccepted'])assert.equal(r[k],false);
 assert.equal(r.results.length,5);
 for(const d of r.results){
  const prev=old.results.find(x=>x.id===d.id);
  assert.equal(d.status,prev.status);
  for(const k of ['48','96','144'])assert.equal(d.labels[k],prev.labels[k]);
  if(d.status!=='REPLAYED')continue;
  for(const k of ['skin','skinChanged','strand','strandChanged','sourceWarm','warmRemaining'])
   assert.equal(d.baseline[k],prev.baseline[k]);
  for(const arm of ['baseline','conservative','balanced'])assert.equal(d[arm].protectedWrites,0);
  assert.ok(d.balanced.strandChanged/d.balanced.strand<.85);
 }
 const [first,,, ,last]=r.results;
 assert.equal(first.balanced.mixedAssignedSoft,6);
 assert.equal(last.balanced.skinChanged,117);
});
