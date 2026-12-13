import test from 'node:test';
import assert from 'node:assert/strict';
import {rebuildContact} from './skin-field.mjs';
import {renderDiagnostic} from './matte.mjs';
const enc=v=>Math.round(255*(v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055));
function setup(){
 const width=128,height=160,n=width*height;
 const frame={width,height,rgba:new Uint8ClampedArray(n*4),hair:new Float32Array(n),
   skin:new Float32Array(n),other:new Float32Array(n),face:{x:24,y:76,width:80,height:72}};
 const base={alpha:new Float32Array(n),lock:new Uint8Array(n),foreground:new Int32Array(n).fill(-1)};
 const H=[.36,.068,.028];
 function B(x,y){return [.67,.41,.28].map((z)=>z+.0011*(x-64)+.00065*(y-84));}
 for(let i=0;i<n;i++){
  const x=i%width,y=i/width|0;
  const body=y<78&&y>41&&x>41&&x<89;
  const separatedFiber=x===64&&y>=79&&y<=93;
  const isolated=x===73&&y===88;
  const erroneousPaint=y===84&&x===69;
  const wasOpaque=y===80&&x===64;
  const mixed=separatedFiber||isolated;
  let c=B(x,y);
  if(body){
   c=H;frame.hair[i]=.94;frame.skin[i]=.04;base.alpha[i]=1;base.foreground[i]=i;
  }else if(mixed||erroneousPaint){
   if(mixed)c=c.map((z,j)=>z*.62+H[j]*.38);
   frame.hair[i]=.33;frame.skin[i]=.46;
   if(wasOpaque||erroneousPaint){base.alpha[i]=1;base.foreground[i]=i;}
  }else{
   frame.hair[i]=.05;frame.skin[i]=.94;
   // Keep a mix of hard locks and unclassified reference pixels; the
   // reference skin field never gets painted even when not hard-locked.
   if((x+2*y)%7===0)base.lock[i]=1;
  }
  frame.rgba.set([...c.map(enc),255],4*i);
 }
 return {frame,base,index:(x,y)=>y*width+x};
}
test('estimated skin gradient corrects an opaque false-positive and does not paint the shadow-free skin',()=>{
 const {frame,base,index}=setup(),m=rebuildContact(frame,base);
 const contact=index(64,80),skin=index(69,84);
 assert.equal(m.alpha[skin],0);
 assert.ok(m.alpha[contact]>.25&&m.alpha[contact]<.52,m.alpha[contact]);
 assert.equal(m.alpha[index(64,84)],0);
 const r=renderDiagnostic(frame.rgba,m);
 assert.deepEqual(r.pixels.slice(4*skin,4*skin+4),frame.rgba.slice(4*skin,4*skin+4));
 assert.equal(r.protectedWrites,0);
 assert.equal(base.alpha[skin],1);
});
test('trace experiment restores aligned thin strands but not an isolated similar mark or locked pixels',()=>{
 const {frame,base,index}=setup(),hard=index(64,85);
 base.lock[hard]=1;
 const m=rebuildContact(frame,base,{restore:true});
 assert.ok(m.alpha[index(64,83)]>.2);
 assert.equal(m.alpha[index(73,88)],0);
 assert.equal(m.alpha[hard],0);
 assert.equal(m.lock[hard],1);
});
test('falls back without expanding if two-color separation is not identifiable',()=>{
 const {frame,base}=setup();frame.skin.fill(0);
 const m=rebuildContact(frame,base,{restore:true});
 assert.deepEqual(m.alpha,base.alpha);
 assert.deepEqual(m.foreground,base.foreground);
});
