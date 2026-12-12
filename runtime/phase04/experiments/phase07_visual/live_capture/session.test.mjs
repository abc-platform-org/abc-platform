import test from 'node:test';
import assert from 'node:assert/strict';
import { createLiveCaptureSession } from './session.mjs';

const consent = Object.freeze({adult:true,privateLocal:true,noTraining:true});
const quality = Object.freeze({
  decision:'WITHHELD', reason:'QUALITY_VALIDATION_PENDING', elapsedMs:37,
  leftProtected:true, corePixels:576, uncertainPixels:350,
});
const make = (t=17000) => ({width:64,height:68,capturedAt:t,source:'live-camera',rgba:new Uint8ClampedArray(64*68*4).fill(127)});
const clear = a => assert.equal(a.every(v=>v===0),true);
const noop = () => quality;

test('no implicit or partial consent; invalid re-arm invalidates old permit', async () => {
  let calls=0;
  const s=createLiveCaptureSession({analyze:()=>{calls++;return quality;},now:()=>17000});
  assert.deepEqual(s.state(),{phase:'IDLE'});
  for (const bad of [undefined,null,{}, {adult:1,privateLocal:true,noTraining:true},
    {adult:true,privateLocal:true,noTraining:false},{...consent,publication:true}]) {
    assert.throws(()=>s.arm(bad),/EXPLICIT_CONSENT_REQUIRED/);
  }
  const token=s.arm(consent);
  assert.deepEqual(s.state(),{phase:'ARMED'});
  assert.throws(()=>s.arm({}),/EXPLICIT_CONSENT_REQUIRED/);
  const photo=make();
  assert.equal((await s.submit(token,photo)).reason,'STALE_OR_CANCELLED');
  assert.equal(calls,0);clear(photo.rgba);
});

test('single camera raster processed locally; analyzer receives no source metadata',async()=>{
  let tm=17000, owned, intercepted;
  const s=createLiveCaptureSession({now:()=>tm,analyze:(input,context)=>{
    intercepted={fields:Reflect.ownKeys(input),contextFields:Reflect.ownKeys(context)};
    owned=input.rgba;
    assert.equal(input.rgba[17],127);
    assert.equal(context.signal.aborted,false);
    return quality;
  }});
  const token=s.arm(consent);
  const raw=make(17040);raw.filename='NEVER_COPY';raw.location='NEVER_COPY';
  tm=17130;
  const result=await s.submit(token,raw);
  assert.deepEqual(intercepted,{fields:['rgba','width','height'],contextFields:['signal']});
  assert.deepEqual(result,{...quality,analysisExecuted:true,captureAccepted:true,recolorExecuted:false,releaseAccepted:false});
  assert(Object.isFrozen(result));
  assert.notEqual(raw.rgba,owned);clear(owned);clear(raw.rgba);
  assert.deepEqual(s.state(),{phase:'FINISHED'});
  const used=make();
  assert.equal((await s.submit(token,used)).reason,'STALE_OR_CANCELLED');clear(used.rgba);
});

test('a prior, future, malformed timestamp or non-live source cannot authorize analysis', async()=>{
  let tm=17000, calls=0;
  const s=createLiveCaptureSession({now:()=>tm,analyze:()=>{calls++;return quality;}});
  for(const [mtime,source] of [[16999,'live-camera'],[17501,'live-camera'],[NaN,'live-camera'],[17200,'fixture']]){
    tm=17000;
    const token=s.arm(consent);tm=17500;
    const raw=make(mtime);raw.source=source;
    assert.equal((await s.submit(token,raw)).reason,'FRESH_CAPTURE_REQUIRED');
    clear(raw.rgba);
  }
  assert.equal(calls,0);
});

test('file fallback requires both local fresh-capture assertion and interval-bounded file time', async()=>{
  let tm=17000;
  const s=createLiveCaptureSession({now:()=>tm,analyze:noop});
  for (const [confidence,modified,pass] of [[false,17130,false],[true,16999,false],[true,17230,false],[true,17130,true]]) {
    tm=17000;const token=s.arm(consent);tm=17400;
    const frame=make(17200);
    frame.source='fresh-file';frame.operatorConfirmedFresh=confidence;frame.lastModified=modified;
    assert.equal((await s.submit(token,frame)).captureAccepted,pass);
    clear(frame.rgba);
  }
});

test('expired session and backwards clock cannot admit a frame', async()=>{
  let tm=17000;
  const s=createLiveCaptureSession({now:()=>tm,captureTtlMs:100,analyze:noop});
  let token=s.arm(consent);tm=17101;
  assert.equal((await s.submit(token,make())).reason,'CAPTURE_WINDOW_EXPIRED');
  assert.deepEqual(s.state(),{phase:'EXPIRED'});
  token=s.arm(consent);tm=17100;
  assert.equal((await s.submit(token,make())).reason,'CAPTURE_WINDOW_EXPIRED');
});

test('reject malformed dimensions and raster, no analyzer call, wipe', async()=>{
  let calls=0;
  const s=createLiveCaptureSession({now:()=>17000,analyze:()=>{calls++;return quality;}});
  for(const properties of [{width:4096},{height:63},{height:64.5},{rgba:new Uint8ClampedArray(13).fill(85)},{width:0}]){
    const raw={...make(),...properties};
    const result=await s.submit(s.arm(consent),raw);
    assert.equal(result.reason,'INVALID_CAPTURE_RASTER');clear(raw.rgba);
  }
  assert.equal(calls,0);
});

test('detached / shared typed rasters are not admitted',async()=>{
  const s=createLiveCaptureSession({analyze:noop,now:()=>17000});
  let frame=make();
  structuredClone(frame.rgba.buffer,{transfer:[frame.rgba.buffer]});
  assert.equal((await s.submit(s.arm(consent),frame)).reason,'INVALID_CAPTURE_RASTER');
  frame=make();
  frame.rgba=new Uint8ClampedArray(new SharedArrayBuffer(frame.rgba.byteLength)).fill(34);
  assert.equal((await s.submit(s.arm(consent),frame)).reason,'INVALID_CAPTURE_RASTER');
});

test('late completion after cancellation sees zeroes and is never published', async()=>{
  let resolve, obtained;
  const s=createLiveCaptureSession({now:()=>17000,analyze:(input,{signal})=>{
    obtained={data:input.rgba,signal};
    return new Promise(r=>{resolve=r;});
  }});
  const token=s.arm(consent), raw=make();
  const pending=s.submit(token,raw);
  await Promise.resolve();
  assert.equal(s.state().phase,'ANALYZING');assert.equal(obtained.data[0],127);clear(raw.rgba);
  s.cancel();
  assert.equal(obtained.signal.aborted,true);clear(obtained.data);
  const output=await pending;
  assert.equal(output.analysisExecuted,false);assert.equal(output.reason,'STALE_OR_CANCELLED');
  const late=new Uint8ClampedArray(16).fill(88);
  resolve({...quality,rgba:late});await Promise.resolve();await Promise.resolve();
  clear(late);assert.equal(s.state().phase,'CANCELLED');
});

test('re-arm while a prior analysis is pending suppresses and erases old result only',async()=>{
  let count=0, done;
  const s=createLiveCaptureSession({now:()=>17000,analyze:()=>{
    count++;
    return count===1 ? new Promise(r=>{done=r}) : quality;
  }});
  const a=s.arm(consent);
  const old=s.submit(a,make());await Promise.resolve();
  const b=s.arm(consent);
  assert.equal((await old).reason,'STALE_OR_CANCELLED');
  assert.equal(s.state().phase,'ARMED');
  assert.equal((await s.submit(b,make())).analysisExecuted,true);
  done(quality);
  assert.equal(s.state().phase,'FINISHED');
});

test('opaque permit must be identical and cannot be replayed during analysis',async()=>{
  let complete;
  const s=createLiveCaptureSession({now:()=>17000,analyze:()=>new Promise(r=>{complete=r;})});
  const ticket=s.arm(consent), invalid=make();
  assert.equal((await s.submit({...ticket},invalid)).reason,'STALE_OR_CANCELLED');
  clear(invalid.rgba);
  const a=s.submit(ticket,make());await Promise.resolve();
  const repeat=make();
  assert.equal((await s.submit(ticket,repeat)).reason,'STALE_OR_CANCELLED');clear(repeat.rgba);
  complete(quality);
  assert.equal((await a).analysisExecuted,true);
});

test('deadline wipes non-cooperative analyzer and releases session',async()=>{
  let signal,pixels;
  const s=createLiveCaptureSession({now:()=>17000,analysisTtlMs:5,analyze:(r,c)=>{
    pixels=r.rgba;signal=c.signal;return new Promise(()=>{});
  }});
  const verdict=await s.submit(s.arm(consent),make());
  assert.equal(verdict.reason,'ANALYSIS_DEADLINE_EXCEEDED');
  assert.equal(signal.aborted,true);clear(pixels);
  assert.equal(s.state().phase,'FINISHED');
});

test('closed analytics allowlist rejects raster, RGB, bare approval and accessor output',async()=>{
  let culprit;
  const s=createLiveCaptureSession({now:()=>17000,analyze:()=>culprit});
  const photo=new Uint8ClampedArray(64).fill(242);
  for(const out of [
    {...quality,rgba:photo},{...quality,pixels:[22,0,0]},{...quality,extra:'filename'},
    {...quality,decision:'APPROVED'},{...quality,leftProtected:false},{...quality,elapsedMs:Infinity},
    {...quality,uncertainPixels:64*68+1},{...quality,reason:'UPLOAD_NEXT'},
    {...quality, [Symbol('extra')]:true},null,[],
    Object.defineProperty({...quality},'corePixels',{get(){throw new Error('getter touched');}}),
  ]){
    culprit=out;
    const raster=make();
    const result=await s.submit(s.arm(consent),raster);
    assert.deepEqual(result,{decision:'WITHHELD',reason:'INVALID_ANALYSIS_OUTPUT',analysisExecuted:false,
      captureAccepted:false,recolorExecuted:false,releaseAccepted:false});
    clear(raster.rgba);
  }
  clear(photo);
});

test('does not leak exception text or unsafe arbitrary metadata',async()=>{
  const s=createLiveCaptureSession({now:()=>17000,analyze:()=>{throw new Error('PERSONAL_NAME');}});
  const a=await s.submit(s.arm(consent),make());
  assert.equal(a.reason,'ANALYSIS_FAILED');
  assert(!JSON.stringify(a).includes('PERSONAL_NAME'));
});
