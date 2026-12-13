import test from 'node:test';
import assert from 'node:assert/strict';
import {parseTarget,prepareColorFrame} from './target-color.mjs';
const RGBA=(rgb)=>Uint8ClampedArray.from(rgb.flatMap(v=>[...v,255]));
const M=(alpha,lock,foreground)=>({alpha:Float32Array.from(alpha),lock:Uint8Array.from(lock),foreground:Int32Array.from(foreground)});
const lin=x=>{x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;};
const enc=x=>Math.round(255*(x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055));
const L=(buf,i)=>.2126*lin(buf[4*i])+.7152*lin(buf[4*i+1])+.0722*lin(buf[4*i+2]);
const hex=(r,g,b)=>'#'+[r,g,b].map(v=>v.toString(16).padStart(2,'0')).join('');

test('24-bit target parser accepts extremes and non-preset shades',()=>{
 assert.deepEqual(parseTarget('#000000'),[0,0,0]);assert.deepEqual(parseTarget('#ffffff'),[255,255,255]);
 assert.deepEqual(parseTarget('#27D83c'),[39,216,60]);
 for(const bad of ['#abc','red','#aa000080','#xyzxyz',null,30])assert.throws(()=>parseTarget(bad),/INVALID_SRGB_TARGET/);
});

test('1536 renders across three known reference hair bases leave skin and background byte-identical',()=>{
 for(const base of [20,80,140]){
  const rgba=RGBA([[base,base-9,base-13],[base+20,base+9,base+2],[base+45,base+35,base+27],
                  [219,158,124],[38,87,151]]);
  const m=M([1,1,1,0,0],[0,0,0,1,0],[0,1,2,-1,-1]);
  const p=prepareColorFrame(rgba,m);
  const v=[0,17,51,85,119,153,204,255];
  for(const r of v)for(const g of v)for(const b of v){
   const q=p.render(hex(r,g,b));
   assert.deepEqual(q.pixels.subarray(12),rgba.subarray(12));
   assert.equal(q.eligiblePixels,3);
   assert.ok(L(q.pixels,0)<=L(q.pixels,1)+.0004&&L(q.pixels,1)<=L(q.pixels,2)+.0004);
   for(let i=3;i<q.pixels.length;i+=4)assert.equal(q.pixels[i],255);
  }
  assert.deepEqual(p.render('#8e36b2').pixels,p.render('#8e36b2').pixels);
  assert.notDeepEqual(p.render('#8e36b2').pixels,p.render('#b27e36').pixels);
  // The prepared matte is isolated from caller mutations and can be wiped.
  m.alpha.fill(0);rgba.fill(0);
  assert.equal(p.render('#8e36b2').eligiblePixels,3);
  p.dispose();assert.throws(()=>p.render('#8e36b2'),/DISPOSED/);
 }
});

test('diffuse middle strand follows the selected swatch while shadows and lights stay distinct',()=>{
 const src=RGBA([[55,46,37],[107,91,79],[189,161,129]]),p=prepareColorFrame(src,M([1,1,1],[0,0,0],[0,1,2]));
 const mid=p.render('#884D35').pixels,expected=[136,77,53];
 for(let i=0;i<3;i++)assert.ok(Math.abs(mid[4+i]-expected[i])<=3);
 assert.ok(L(mid,0)<L(mid,1)&&L(mid,1)<L(mid,2));
 p.dispose();
});

test('a mixed edge changes only the hair contribution; original skin bytes are unchanged',()=>{
 const F=[72,43,31],B=[214,174,142],a=.41,
  blend=F.map((f,j)=>enc(a*lin(f)+(1-a)*lin(B[j])));
 const src=RGBA([F,blend,B]),p=prepareColorFrame(src,M([1,a,0],[0,0,1],[0,0,-1]));
 const out=p.render('#7a358e').pixels;
 for(let j=0;j<3;j++)assert.ok(Math.abs(lin(out[4+j])-(a*lin(out[j])+(1-a)*lin(B[j])))<.009);
 assert.deepEqual(out.subarray(8),src.subarray(8));p.dispose();
});

test('fails closed on unsafe masks and physically impossible hair contribution',()=>{
 assert.throws(()=>prepareColorFrame(RGBA([[84,52,21],[170,134,111]]),M([1,.4],[0,1],[0,0])),/CONTRACT_FAILURE/);
 assert.throws(()=>prepareColorFrame(RGBA([[84,52,21],[170,134,111]]),M([.2,0],[0,0],[0,-1])),/NO_DIFFUSE/);
 const src=RGBA([[192,70,190],[246,221,0]]),p=prepareColorFrame(src,M([1,.6],[0,0],[0,0]));
 const o=p.render('#3804dc');assert.equal(o.mixedWithheld,1);
 assert.deepEqual(o.pixels.subarray(4),src.subarray(4));p.dispose();
});
