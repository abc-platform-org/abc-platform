import assert from 'node:assert/strict';
import test from 'node:test';
import {compilePatchModel,patchFeatures} from './patch-strand.mjs';

const DIRECTIONS=[[1,0],[1,1],[0,1],[-1,1],[-1,0],[-1,-1],[0,-1],[1,-1]];
function model(){
 const widths=[99,32,12,1];
 return {featureSize:99,offsets:[[0,0],...[1,2,4,7].flatMap(r=>DIRECTIONS.map(([x,y])=>[x*r,y*r]))],
  mean:new Array(99).fill(0),scale:new Array(99).fill(1),strictLogit:4,
  layerWeights:widths.slice(0,-1).map((n,i)=>Array.from({length:n},()=>new Array(widths[i+1]).fill(0))),
  layerBias:widths.slice(1).map(n=>new Array(n).fill(0))};
}
test('uniform patch yields an exact zero spatial vector and finite cropped edges',()=>{
 const rgba=new Uint8ClampedArray(8*7*4).fill(180);
 const f=patchFeatures(rgba,8,7,0,0);
 assert.equal(f.length,99);
 assert.ok(f.slice(3).every(v=>v===0));
 assert.throws(()=>patchFeatures(rgba,8,7,-1,0),/INVALID_PATCH_RASTER/);
});
test('logit margin keeps saturated scores distinguishable and model state is copied',()=>{
 const m=model();
 m.layerBias[2][0]=70;m.strictLogit=71;
 const rt=compilePatchModel(m),x=new Float32Array(99);
 assert.equal(rt.score(x),70);assert.equal(rt.propose(x),false);
 m.layerBias[2][0]=75;m.strictLogit=65;
 assert.equal(rt.score(x),70);assert.equal(rt.propose(x),false);
 assert.equal(compilePatchModel(m).propose(x),true);
});
test('invalid dimensions and non-finite model values fail closed',()=>{
 const m=model();m.scale[8]=0;
 assert.throws(()=>compilePatchModel(m),/INVALID_PATCH_MODEL/);
 m.scale[8]=1;m.layerWeights[1][4][0]=NaN;
 assert.throws(()=>compilePatchModel(m),/INVALID_LAYER/);
});

test('averages and missing cases cannot hide a single bad portrait',async()=>{
 const {assessPatchReport}=await import('./patch-admission.mjs');
 const heldoutStrict=Array.from({length:10},(_,i)=>['native','jpeg45','dim28'].map(variant=>({
  id:String(i),variant,markedSkin:180,skinPredictedHair:0,markedFringe:100,fringeFound:100
 }))).flat();
 const r={heldoutStrict,independentReview:true,physicalIphone:true};
 assert.equal(assessPatchReport(r).releaseAccepted,false);
 assert.equal(assessPatchReport(r).engineeringStatus,'READY_FOR_SEPARATE_RELEASE_REVIEW');
 heldoutStrict[0].skinPredictedHair=1;heldoutStrict[0].fringeFound=84;r.physicalIphone=false;
 assert.deepEqual(assessPatchReport(r).reasons,[
  'MARKED_SKIN_PROPOSED_AS_HAIR','FRINGE_COVERAGE_BELOW_85_PERCENT','NO_PHYSICAL_SAFARI_TEST']);
 heldoutStrict.push(heldoutStrict[0]);
 assert.throws(()=>assessPatchReport(r),/DUPLICATE_VARIANT/);
});
