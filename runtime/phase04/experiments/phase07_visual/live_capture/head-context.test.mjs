import test from 'node:test';
import assert from 'node:assert/strict';
import {headContext,CONTEXT_SIZE} from './head-context.mjs';

const w=50,h=48,n=w*h;
function model(){
 return {width:w,height:h,hair:new Float32Array(n),skin:new Float32Array(n).fill(.5),
  other:new Float32Array(n).fill(.22),face:{x:11,y:14,width:26,height:24}};
}
test('uses relative face location and normalized model features at two distances',()=>{
 const input=model(),x=23,y=18,i=y*w+x;
 input.hair[i]=.8;input.hair[i+3]=.27;
 const z=headContext(input,x,y);
 assert.equal(z.length,CONTEXT_SIZE);
 assert.ok(Math.abs(z[0]-((x-11)/26-.5))<1e-6);
 assert.ok(Math.abs(z[6]-.8)<1e-6);
 assert.ok(Math.abs(z[33]-.27)<1e-6);
 assert.notDeepEqual(z,headContext(input,x+1,y));
});
test('does not read an adjacent raster row or out of bounds at the border',()=>{
 const input=model();input.hair[0]=1;input.hair[w-1]=.7;
 const z=headContext(input,0,0);
 assert.ok(z.every(Number.isFinite));
 assert.equal(z[6],1);assert.equal(z[15],1);
});
test('rejects invalid face, malformed channels and nonexistent pixels',()=>{
 const input=model();
 assert.throws(()=>headContext(input,-1,0),/INVALID_SEGMENTATION_CONTEXT/);
 assert.throws(()=>headContext({...input,face:{...input.face,width:0}},0,0),/INVALID_SEGMENTATION_CONTEXT/);
 input.skin[0]=NaN;assert.throws(()=>headContext(input,0,0),/INVALID_CONTEXT_FEATURES/);
});
