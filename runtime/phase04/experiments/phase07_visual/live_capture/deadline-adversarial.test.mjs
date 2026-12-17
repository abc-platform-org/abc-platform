import test from 'node:test';
import assert from 'node:assert/strict';
import { createLiveCaptureSession } from './session.mjs';

const consent = {adult:true,privateLocal:true,noTraining:true};
const quality = {decision:'WITHHELD',reason:'QUALITY_VALIDATION_PENDING',elapsedMs:0,
  leftProtected:true,corePixels:2,uncertainPixels:1};
function frame() {
  return {width:64,height:64,capturedAt:17000,source:'live-camera',
    rgba:new Uint8ClampedArray(64*64*4).fill(127)};
}
test('ABC-L07-01: synchronous analyzer cannot outrun deadline by blocking the event loop',async()=>{
  let owned;
  const session=createLiveCaptureSession({now:()=>17000,analysisTtlMs:5,analyze(input){
    owned=input.rgba;
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)),0,0,35);
    return quality;
  }});
  const incoming=frame();
  const result=await session.submit(session.arm(consent),incoming);
  assert.equal(result.reason,'ANALYSIS_DEADLINE_EXCEEDED');
  assert.equal(result.captureAccepted,false);
  assert.equal(result.releaseAccepted,false);
  assert.ok(owned.every(v=>v===0));
  assert.ok(incoming.rgba.every(v=>v===0));
});
