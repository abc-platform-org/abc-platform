import test from 'node:test';
import assert from 'node:assert/strict';
import {scoreVisual,visualReasons} from './pixels.mjs';
import {alignConsensus} from './alignment.mjs';
import {scoreFrozenPilotCase} from './blind-score.mjs';
const rgba=(v)=>Uint8Array.from(v.flatMap(a=>[...a,255]));
const score=(a,b,reference,knownMix={})=>scoreVisual({width:a.length,height:1,before:rgba(a),after:rgba(b),
 reference:Uint8Array.from(reference),knownMix});

test('orange hue on a strand is not coverage; neutral hair cannot turn orange',()=>{
 const r=score([[70,65,60],[90,85,80],[93,87,82]],[[85,65,60],[145,85,80],[145,85,80]],[5,1,1]);
 assert.equal(r.strandToward,0);assert.equal(r.introducedWarm,2);assert.ok(r.wrongDirection>0);
});
test('flattening ash hair fails even when no orange is introduced',()=>{
 const a=[[122,72,46],[174,103,69],[215,177,149]],b=[[120,110,104],[120,110,104],[215,177,149]];
 const r=score(a,b,[5,5,2]);assert.equal(r.textureLost,1);
 assert.ok(visualReasons(r).includes('LOCAL_TEXTURE_WAS_LOST'));
});
test('a directionally correct ash recolor retains luma edges and untouched skin',()=>{
 const a=[[130,75,48],[178,111,73],[215,177,149]],b=[[92,86,80],[129,121,115],[215,177,149]];
 const r=score(a,b,[5,5,2]);assert.equal(r.strandToward,2);assert.equal(r.skinChanged,0);
 assert.deepEqual(visualReasons(r),[]);
 const noOp=score(a,a,[5,5,2]);assert.equal(noOp.strandToward,0);
 assert.ok(visualReasons(noOp).includes('DIRECTIONAL_STRAND_COVERAGE_BELOW_85'));
});
test('known mixed hair must composite over the original skin, not replace it',()=>{
 const mix={0:{alpha:.5,foreground:[80,40,20],target:[52,48,45],background:[200,160,130]}};
 const comp=(f,b)=>f.map((x,j)=>{
  function l(x){x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;}
  const v=.5*(l(x)+l(b[j]));
  return Math.round(255*(v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055));
 });
 const a=comp(mix[0].foreground,mix[0].background),b=comp(mix[0].target,mix[0].background);
 assert.equal(score([a],[b],[6],mix).mixedWrong,0);
 assert.equal(score([a],[mix[0].target],[6],mix).mixedWrong,1);
 assert.throws(()=>score([a],[b],[6]),/KNOWN_LAYER_REFERENCE_REQUIRED/);
});
test('a subpixel hair/skin conflict is unresolved, not a skin or hair label',()=>{
 const c={id:'B97',photoSha256:'a'.repeat(64),reviewUse:'LICENSED_PUBLIC_EVALUATION_ONLY',
  width:32,height:32,roi:{x:4,y:4,width:24,height:24}};
 const labels=new Uint8Array(24*24).fill(2);labels[0]=1;labels[2]=labels[3]=labels[26]=labels[27]=1;
 const g={x:4,y:4,cropWidth:24,cropHeight:24,width:12,height:12};
 const r=alignConsensus(c,labels,g);
 assert.equal(r.mask[0],3);assert.equal(r.mask[1],1);
 assert.equal(r.native[1],5);assert.equal(r.accepted[1],4);
 assert.throws(()=>alignConsensus(c,labels,{...g,x:5}),/CROP_OMITS_SIGNED_REGION/);
 assert.throws(()=>alignConsensus(c,labels,{...g,width:7}),/DISTORTED/);
});
test('blind adapter refuses unregistered case or tampered photo before rendering',async()=>{
 const run=()=>{throw new Error('MUST_NOT_RUN');};
 await assert.rejects(scoreFrozenPilotCase({id:'B99',source:Buffer.from('x'),run}),/UNREGISTERED/);
 await assert.rejects(scoreFrozenPilotCase({id:'B02',source:Buffer.from('x'),run}),/PHOTO_DIGEST_MISMATCH/);
});

test('actual updated browser results reject all arms and retain camera negatives',async()=>{
 const {readFileSync}=await import('node:fs');
 const r=JSON.parse(readFileSync(new URL('./replay.v11.json',import.meta.url)));
 assert.equal(r.releaseAccepted,false);assert.equal(r.networkRequests,0);
 for(const a of Object.values(r.decisions)){
  assert.equal(a.status,'REJECTED');
  assert.deepEqual(a.evaluations.find(x=>x.id==='D03').reasons,['POSITIVE_WITHHELD_BEFORE_SCORING']);
  for(const id of ['D02','D04'])assert.deepEqual(a.evaluations.find(x=>x.id===id).reasons,[]);
 }
 for(const q of r.results.filter(x=>x.status==='REPLAYED'))
  for(const a of ['baseline','conservative','balanced'])
   assert.deepEqual(q[a].visualFailures,visualReasons(q[a].visual));
});
