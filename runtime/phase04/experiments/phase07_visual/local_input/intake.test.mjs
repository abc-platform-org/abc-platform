import test from "node:test";
import assert from "node:assert/strict";
import {makePrivateIntake,readHeader,trustedLocalOrigin,MAX_BYTES} from "./intake.mjs";

function syntheticHeader(width=128,height=128){
  const bytes=new Uint8Array(33);
  bytes.set([137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82]);
  const d=new DataView(bytes.buffer);d.setUint32(16,width);d.setUint32(20,height);
  return bytes;
}

function setup(override={}){
  const info={url:"http://127.0.0.1:4321/",offline:true,visible:true};
  const state={display:null,normalized:null,derived:null,read:null,decodeCalls:0};
  const descriptor={mime:"image/png",width:128,height:128,guidance:{}};
  const adapter=makePrivateIntake({
    assetIndex:{"synthetic-approved":descriptor},context:()=>info,
    digest:async(value)=>{state.read=value;return "synthetic-approved";},
    normalize:async()=>{state.decodeCalls++;state.normalized=new Uint8Array(128*128*3).fill(11);
      return {rgb:state.normalized,width:128,height:128};},
    compute:()=>{state.derived=new Uint8Array(128*128*3).fill(55);
      return {status:"REVIEW_ONLY",pixels:state.derived,editable:new Uint8Array(128*128).fill(1),
        audit:{passed:true,changed_outside:0,changed_protected:0}};},
    paint:rgb=>{state.display=rgb;},clear:()=>{state.display=null;return true;},
    ...override,
  });
  const file=new File([syntheticHeader()],"synthetic.png",{type:"image/png"});
  return {adapter,info,state,file};
}

test("loopback is the only runtime origin; lookalike DNS and remote preview stay locked",()=>{
  for(const good of ["http://127.0.0.1:4173/","http://localhost:8000/","http://[::1]:8080/"])assert.equal(trustedLocalOrigin(good),true);
  for(const bad of ["https://127.0.0.1/","http://127.0.0.1.evil.example/","http://0.0.0.0/","file:///probe.html","https://example.org/","http://name@localhost/"])assert.equal(trustedLocalOrigin(bad),false);
});

test("header preflight accepts bounded PNG/JPEG geometry and never trusts declared MIME",()=>{
  assert.deepEqual(readHeader(syntheticHeader()),{mime:"image/png",width:128,height:128});
  assert.equal(readHeader(syntheticHeader(4096,4096)),null);
  assert.equal(readHeader(syntheticHeader(65,10)),null);
  assert.equal(readHeader(syntheticHeader().slice(0,23)),null);
  assert.deepEqual(readHeader(Uint8Array.from([255,216,255,192,0,8,8,0,128,0,128,3])),
    {mime:"image/jpeg",width:128,height:128});
  assert.equal(readHeader(Uint8Array.from([255,216,255,192,0,22,8,0,128,0,128,3])),null);
});

test("online, cloud or background reject before reading any bytes",async()=>{
  class MustNotRead extends File{
    slice(){throw new Error("must not read header");}
    arrayBuffer(){throw new Error("must not read payload");}
  }
  const locked=new MustNotRead([syntheticHeader()],"no.png",{type:"image/png"});
  for(const condition of [{offline:false},{visible:false},{url:"https://example.org/"}]){
    const x=setup();Object.assign(x.info,condition);
    assert.equal((await x.adapter.open(locked)).status,"PRIVATE_OFFLINE_REQUIRED");
  }
});

test("reject a digest not in synthetic fixtures before decoding",async()=>{
  let held;
  const x=setup({digest:async bytes=>{held=bytes;return "untrusted";}});
  assert.equal((await x.adapter.open(x.file)).status,"NOT_APPROVED_SYNTHETIC_FIXTURE");
  assert.equal(x.state.decodeCalls,0);
  assert.ok(held.every(n=>n===0));
});

test("fractional, malformed and oversized files are refused before decode",async()=>{
  const x=setup();
  const wrong=new File([syntheticHeader()],"fake.jpg",{type:"image/jpeg"});
  assert.equal((await x.adapter.open(wrong)).status,"UNSUPPORTED_IMAGE_HEADERS");
  const oversized=new File([new Uint8Array(MAX_BYTES+1)],"large.png",{type:"image/png"});
  assert.equal((await x.adapter.open(oversized)).status,"INPUT_LIMIT_OR_TYPE");
  assert.equal(x.state.decodeCalls,0);
});

test("after local selection explicit purge wipes all owned working buffers",async()=>{
  const x=setup();
  assert.equal((await x.adapter.open(x.file)).status,"LOCAL_SYNTHETIC_PREVIEW");
  assert.ok(x.state.display);
  assert.ok(x.state.read.every(n=>n===0));
  x.adapter.purge();
  assert.ok(x.state.normalized.every(n=>n===0)&&x.state.derived.every(n=>n===0));
  assert.equal(x.state.display,null);
});

test("reconnecting during async normalization cannot paint or keep a late buffer",async()=>{
  let ready,finish;
  const started=new Promise(r=>{ready=r;});
  const delay=new Promise(r=>{finish=r;});
  const x=setup({normalize:async()=>{ready();return await delay;}});
  const pending=x.adapter.open(x.file);
  await started;
  x.info.offline=false;
  x.adapter.purge();
  const pixels=new Uint8Array(128*128*3).fill(3);
  finish({rgb:pixels,width:128,height:128});
  assert.equal((await pending).status,"STALE_OR_INTERRUPTED");
  assert.ok(pixels.every(n=>n===0));
  assert.equal(x.state.display,null);
});
