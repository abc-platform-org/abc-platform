import {test} from 'node:test';
import assert from 'node:assert/strict';
import {continuousAsh,referenceScore} from './tonal-continuity.mjs';
import {vetoSkinLookalikes} from './skin-veto.mjs';
import {readFileSync} from 'node:fs';
const rgba=(values)=>Uint8ClampedArray.from(values.flatMap(rgb=>[...rgb,255]));

test('render changes only approved foreground or translucent samples',()=>{
 const image=rgba([[213,135,88],[112,70,46],[202,172,134],[199,124,80]]);
 const m={alpha:Float32Array.of(1,1,0,.25),lock:Uint8Array.of(0,0,1,0),foreground:Int32Array.of(0,1,-1,0)};
 const r=continuousAsh(image,m);
 assert.deepEqual(r.pixels.subarray(8,12),image.subarray(8,12));
 assert.ok(r.pixels[0]>r.pixels[4]); // The two hair luminances remain distinct.
 assert.ok(r.pixels[0]-r.pixels[2]<image[0]-image[2]);
 assert.ok(r.changedPixels===3);
 m.alpha[2]=1;assert.throws(()=>continuousAsh(image,m),/INVALID_CONTINUITY_PIXEL/);
});

test('scorer separates untouched warmth, false skin and ambiguous pixels',()=>{
 const input=rgba([[180,123,86],[180,123,86],[180,123,86],[180,123,86],[180,123,86],[180,123,86]]);
 const output=rgba([[180,123,86],[180,123,86],[180,123,86],[177,123,86],[176,123,86],[178,123,86]]);
 const labels=rgba([144,144,144,48,96,24].map(x=>[x,x,x]));
 const r=referenceScore(input,output,labels,3,2);
 assert.equal(r.skinChanged,1);assert.equal(r.strandChanged,1);
 assert.equal(r.uncertainChanged,1);assert.equal(r.largestWarmRegion,3);
});

test('subtractive veto can protect opaque false positives but never adds coverage',()=>{
 const w=30,h=30,n=w*h,i=9*w+14;
 const colors=Array.from({length:n},(_,k)=>k%w>14||k===i?[189,125,88]:[45,22,19]);
 const skin=new Float32Array(n),hair=new Float32Array(n),alpha=new Float32Array(n);
 const lock=new Uint8Array(n),foreground=new Int32Array(n).fill(-1);
 for(let k=0;k<n;k++){
  if(k%w<=14){hair[k]=.96;alpha[k]=1;foreground[k]=k;}
  else {skin[k]=.9;lock[k]=1;}
 }
 const f={rgba:rgba(colors),width:w,height:h,skin,hair,face:{x:6,y:8,width:18,height:21}};
 const m={alpha,lock,foreground};
 const p=vetoSkinLookalikes(f,m);
 assert.equal(p.alpha[i],0);assert.equal(p.lock[i],1);assert.equal(m.alpha[i],1);
 assert.equal(p.alpha[i-1],1);assert.ok(p.alpha.every((a,j)=>a<=alpha[j]));
});

test('development frames do not contaminate frozen independent review',()=>{
 const json=(u)=>JSON.parse(readFileSync(new URL(u,import.meta.url),'utf8'));
 const dev=json('./cohort.v8.json'),blind=json('../blind_reference/public-pilot.cohort.v7.json');
 const lock = new Set(blind.cases.map(x=>x.originalSha256));
 assert.equal(dev.status,'DEVELOPMENT_ONLY');assert.equal(dev.releaseAccepted,false);
 assert.equal(dev.cases.filter(x=>x.expected==='portrait').length,3);
 assert.equal(dev.cases.filter(x=>x.expected==='withhold').length,2);
 assert.ok(dev.cases.every(x=>!lock.has(x.originalSha256)));
});
