import test from 'node:test';
import assert from 'node:assert/strict';
import {refineBoundary} from './boundary.mjs';
import {renderDiagnostic} from './matte.mjs';

const linear=i=>{const u=i/255;return u<=.04045?u/12.92:((u+.055)/1.055)**2.4;};
const encode=v=>Math.round(255*(v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055));
function example(){
 const width=128,height=160,n=width*height;
 const f={width,height,rgba:new Uint8ClampedArray(4*n),hair:new Float32Array(n),
   skin:new Float32Array(n),other:new Float32Array(n),face:{x:24,y:80,width:80,height:72}};
 const base={alpha:new Float32Array(n),foreground:new Int32Array(n).fill(-1),lock:new Uint8Array(n)};
 const F=[176,63,27], B=[231,171,139];
 for(let i=0;i<n;i++){
  const x=i%width,y=i/width|0, hairCore=y<80&&y>30&&x>35&&x<95;
  let c=[87,94,101];
  if(hairCore){c=F;f.hair[i]=.92;base.alpha[i]=1;base.foreground[i]=i;}
  if(y>=84&&x>30&&x<94){c=B;f.skin[i]=.90;base.lock[i]=1;}
  if(y===81&&x>40&&x<80){
   c=F.map((v,j)=>encode(.44*linear(v)+.56*linear(B[j])));
   f.hair[i]=.71;f.skin[i]=.4;base.alpha[i]=1;base.foreground[i]=i;
  }
  if(y===32&&x>=95&&x<=98){
   c=[180,65,28];f.hair[i]=.42;
  }
  if(y===34&&x>=95&&x<=98){f.hair[i]=.42;}
  f.rgba.set([...c,255],i*4);
 }
 return {f,base,fixture:{mix:81*width+54,skin:94*width+54,amber:32*width+95,background:34*width+95}};
}
test('keeps the skin lock bit exact, blends fractional contact without using the skin pixel as foreground',()=>{
 const {f,base,fixture:i}=example(),m=refineBoundary(f,base);
 assert.equal(base.alpha[i.mix],1);assert.ok(m.alpha[i.mix]>.35&&m.alpha[i.mix]<.54);
 assert.notEqual(m.foreground[i.mix],i.mix);
 for(const shade of ['ash-brown','espresso','copper','plum']){
  const r=renderDiagnostic(f.rgba,m,shade);
  assert.deepEqual(r.pixels.slice(i.skin*4,i.skin*4+4),f.rgba.slice(i.skin*4,i.skin*4+4));
  assert.equal(r.protectedWrites,0);
 }
});
test('recovers a connected same-material warm edge without covering neighboring background',()=>{
 const {f,base,fixture:i}=example(),m=refineBoundary(f,base);
 assert.ok(m.alpha[i.amber]>.6);
 assert.equal(m.foreground[i.amber],i.amber);
 assert.equal(m.alpha[i.background],0);
 assert.equal(base.alpha[i.amber],0);
});

test('second-scale labels cannot promote locked skin or write crop seams',async()=>{
 const {faceCrop,fuseCrop}=await import('./crop-evidence.mjs');
 const {f,base}=example();
 const crop=faceCrop({...f,face:{x:36,y:86,width:50,height:48}});
 assert.ok(crop);
 const n=crop.width*crop.height;
 const local={hair:new Float32Array(n).fill(.88),skin:new Float32Array(n).fill(.06),other:new Float32Array(n).fill(.16)};
 const sample=(x,y)=>(crop.y+y)*f.width+crop.x+x;
 const inside=sample(10,30),protectedPixel=sample(12,30),seam=sample(1,30);
 for(const i of [inside,protectedPixel,seam]){f.hair[i]=.40;f.skin[i]=.17;base.lock[i]=0;}
 base.lock[protectedPixel]=1;
 const updated=fuseCrop(f,crop,local,base.lock);
 assert.ok(updated.hair[inside]>.60);
 assert.equal(updated.hair[protectedPixel],f.hair[protectedPixel]);
 assert.equal(updated.hair[seam],f.hair[seam]);
 assert.ok(Math.abs(f.hair[inside]-.40)<1e-6);
});

test('replay distinguishes crown color from protected skin, including overlapping masks',async()=>{
 const {scorePixels}=await import('./replay-metrics.mjs');
 const pixels=(values)=>Uint8ClampedArray.from(values.flatMap(v=>[v,0,0,255]));
 const marks=pixels([48,96,192,240,0]);
 const q=scorePixels(pixels([100,100,100,100,100]),pixels([100,95,94,95,5]),marks,0);
 assert.deepEqual(q,{skin:2,skinChanged:1,fringe:2,fringeChanged:2,crown:2,warmCrown:2,lockViolations:0});
});
