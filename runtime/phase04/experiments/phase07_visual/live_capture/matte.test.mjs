import test from 'node:test';
import assert from 'node:assert/strict';
import {buildMatte,renderDiagnostic,disposeMatte} from './matte.mjs';

function frame(){
 const width=128,height=160,n=width*height;
 const rgba=new Uint8ClampedArray(n*4),hair=new Float32Array(n),skin=new Float32Array(n),other=new Float32Array(n);
 for(let i=0;i<n;i++){
  const x=i%width,y=i/width|0;
  const F=y>13&&y<53&&x>23&&x<102;
  const tip=y>=52&&y<66&&x>=55&&x<=57;
  const face=y>=54&&y<132&&x>=28&&x<=99;
  const hole=y>29&&y<37&&x>59&&x<72;
  const C=F?[152,73,35]:tip?[185,129,103]:face?[224,177,150]:[54,56,76];
  rgba.set([...C,255],4*i);
  if(F){hair[i]=hole?.45:.90;skin[i]=.04;other[i]=.13;}
  else if(tip){hair[i]=.48;skin[i]=.43;other[i]=.12;}
  else if(face){hair[i]=.02;skin[i]=.95;other[i]=.08;}
  else{hair[i]=.02;other[i]=.98;}
 }
 return {rgba,width,height,hair,skin,other,face:{x:29,y:45,width:71,height:89}};
}
test('fills surrounded crown holes, keeps original safe skin bit-exact',()=>{
 const f=frame(),m=buildMatte(f),r=renderDiagnostic(f.rgba,m,'ash-brown');
 assert.ok(m.recoveredCrown>0);assert.ok(m.corePixels>200);assert.ok(r.changedPixels>200);
 assert.equal(r.protectedWrites,0);
 const skin=(82*f.width+40)*4,crown=(33*f.width+64)*4;
 assert.deepEqual(r.pixels.slice(skin,skin+4),f.rgba.slice(skin,skin+4));
 assert.notDeepEqual(r.pixels.slice(crown,crown+4),f.rgba.slice(crown,crown+4));
 disposeMatte(m);assert.equal(m.alpha.some(Boolean),false);
});
test('fringe mixture is not treated as fully opaque',()=>{
 const f=frame(),m=buildMatte(f);
 assert.ok(m.matteBoundary>0);
 const samples=[54,55,56,60].map(y=>m.alpha[y*f.width+56]);
 assert.ok(samples.some(x=>x>0&&x<.92),samples.join(','));
});
test('bad alpha on protected location cannot render',()=>{
 const f=frame(),m=buildMatte(f);
 const i=82*f.width+40; assert.equal(m.lock[i],1);m.alpha[i]=.1;
 assert.throws(()=>renderDiagnostic(f.rgba,m),/PROTECTED_PIXEL_IN_MATTE/);
});
test('no-face/malformed fields and input alpha cannot run',()=>{
 const f=frame();assert.throws(()=>buildMatte({...f,face:null}),/INVALID_LIVE_MATTE_INPUT/);
 f.hair[3]=NaN;assert.throws(()=>buildMatte(f),/INVALID_LIVE_MATTE_INPUT/);
 f.hair[3]=0;f.rgba[3]=12;assert.throws(()=>buildMatte(f),/OPAQUE_INPUT_REQUIRED/);
});

test('candidate follows a strand through a crisp pair of exposed skin flanks',()=>{
 const f=frame(),id=(x,y)=>y*f.width+x;
 // Remove the broad old tip; replace with a single partially transparent
 // strand and a similarly colored isolated dot (negative).
 for(let y=54;y<=68;y++)for(let x=53;x<=61;x++){
  const j=id(x,y);f.rgba.set([224,177,150,255],4*j);
  f.hair[j]=.02;f.skin[j]=.95;f.other[j]=.08;
 }
 function dark(x,y){
  const j=id(x,y);f.rgba.set([190,140,119,255],4*j);
  f.hair[j]=.32;f.skin[j]=.42;f.other[j]=.12;return j;
 }
 const j=dark(56,59);dark(56,60);dark(56,61);const dot=dark(61,60);
 const m=buildMatte({...f,strands:true});
 assert.ok(m.alpha[j]>.15&&m.alpha[j]<.90);
 assert.equal(m.alpha[dot],0);
 const out=renderDiagnostic(f.rgba,m,'espresso').pixels;
 for(const x of [54,55,57,58,61]){
  const n=id(x,59)*4;
  assert.deepEqual(out.slice(n,n+4),f.rgba.slice(n,n+4));
 }
 assert.notDeepEqual(out.slice(4*j,4*j+4),f.rgba.slice(4*j,4*j+4));
});

test('candidate follows connected long hair past the face, never the detached dark object',()=>{
 const f=frame(),id=(x,y)=>y*f.width+x;
 function swatch(x,y){
  const i=id(x,y);
  f.rgba.set([152,73,35,255],i*4);f.hair[i]=.88;f.skin[i]=.06;f.other[i]=.14;
 }
 for(let y=50;y<155;y++)for(let x=24;x<28;x++)swatch(x,y);
 for(let y=144;y<150;y++)for(let x=39;x<46;x++)swatch(x,y);
 const m=buildMatte({...f,strands:true});
 assert.equal(m.alpha[id(25,153)],1);
 assert.equal(m.alpha[id(42,147)],0);
 assert.equal(m.alpha[id(44,104)],0);
});
