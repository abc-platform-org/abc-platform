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
