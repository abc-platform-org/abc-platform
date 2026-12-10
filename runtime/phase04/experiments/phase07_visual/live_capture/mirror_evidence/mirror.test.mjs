import test from 'node:test';
import assert from 'node:assert/strict';
import {viewOf,invertView,overlaps,fuseViews} from './mirror.mjs';
const spec=(face,h,s,o)=>({face,hair:Float32Array.from(h),skin:Float32Array.from(s),other:Float32Array.from(o)});
test('reverse transform maps each mask cell to the same original camera pixel',()=>{
 const rgba=Uint8ClampedArray.of(10,1,2,255,20,1,2,255,30,1,2,255,40,1,2,255,50,1,2,255,60,1,2,255);
 for(const flip of [false,true])for(const pad of [0,3]){
  const base={width:3,height:2,rgba},v=viewOf(base,{flip,pad});
  const plane=Float32Array.from({length:v.width*v.height},(_,i)=>v.rgba[i*4]/10);
  const a=invertView({face:{x:pad,y:pad,width:3,height:2},hair:plane,skin:plane,other:plane},v);
  assert.deepEqual([...a.hair],[1,2,3,4,5,6]);assert.deepEqual(a.face,{x:0,y:0,width:3,height:2});
 }
});
test('confirming appearance can never unblock an original lock, and disagreements protect skin',()=>{
 const face={x:10,y:10,width:50,height:50},primary=spec(face,[.9,.9,.7],[.05,.05,.05],[0,0,0]),
  vote=spec(face,[.95,.25,.65],[.02,.82,.03],[0,0,0]),base={lock:Uint8Array.of(1,0,0)};
 for(const restrict of [false,true]){
  const m=fuseViews(primary,[vote],base,{restrict});
  assert.equal(m.hair[0],0);assert.equal(m.skin[0],1);
  assert.equal(m.hair[1],0);assert.equal(m.skin[1],1);
  assert.ok(m.hair[2]>.60&&m.hair[2]<.72);
 }
});
test('a shifted or non-overlapping face cannot vote into a camera frame',()=>{
 const a={x:0,y:0,width:50,height:50},b={x:80,y:70,width:50,height:50};
 assert.equal(overlaps(a,b),0);
 const zero=spec(a,[0],[0],[0]),other=spec(b,[0],[0],[0]);
 assert.throws(()=>fuseViews(zero,[other],{lock:Uint8Array.of(0)}),/UNALIGNED/);
});

test('public development replay cannot pass the skin and strand requirements',async()=>{
 const {readFileSync}=await import('node:fs');
 const q=JSON.parse(readFileSync(new URL('./replay.v13.json',import.meta.url)));
 for(const key of ['productionRelease','physicalIphone','independentReview'])assert.equal(q[key],false);
 assert.equal(q.networkRequests,0);assert.equal(q.swatches.length,5);
 const id=x=>q.results.find(r=>r.id===x);
 for(const x of ['D02','D03','D04']){
  assert.equal(id(x).status,'RETAKE_REQUIRED');assert.equal(id(x).evidence.mirror.status,'WITHHELD');
 }
 for(const x of ['D01','D05'])for(const a of Object.values(id(x).arms))
  for(const v of Object.values(a)){
   assert.equal(v.lockedChanged,0);assert.ok(v.strandChanged*100<v.strand*85);
  }
 assert.equal(id('D05').arms.restrict['#654C41'].skinChanged,75);
});
