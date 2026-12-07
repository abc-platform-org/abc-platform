import assert from "node:assert/strict";
import test from "node:test";
import {createHash} from "node:crypto";
import {createIndependentLockHost,LOCK_DOMAINS} from "./protected_host.mjs";

function setup(){
  const width=96,height=88,size=width*height;
  const rgb=Uint8Array.from({length:3*size},(_,i)=>[175,149,105][i%3]);
  const envelope=new Uint8Array(size),locked=new Uint8Array(size).fill(1);
  const proposal={
    support:new Uint8Array(size),locked:new Uint8Array(size),
    matte:new Uint8Array(size),confidence:new Uint8Array(size).fill(255)
  };
  const mark=(x1,y1,x2,y2)=>{
    for(let y=y1;y<y2;y++)for(let x=x1;x<x2;x++){
      const i=y*width+x;
      proposal.support[i]=1;proposal.matte[i]=245;
    }
  };
  for(let y=10;y<75;y++)for(let x=18;x<76;x++){
    const i=y*width+x;envelope[i]=1;locked[i]=0;
  }
  mark(20,12,74,73);
  const scope={sessionId:"s1",assetId:"a1",lookId:"l1",consentVersion:"v1",modelVersion:"two-v1"};
  const review=Object.fromEntries(LOCK_DOMAINS.map(k=>[k,"protected"]));
  let now=10;
  const host=createIndependentLockHost({reviewerId:"trusted",modelProviderId:"model",clock:()=>now});
  Object.assign(proposal,{scope:{...scope},frameSha256:createHash("sha256").update(rgb).digest("hex")});
  const req={scope,width,height,rgb,proposal};
  return {host,req,envelope,locked,review,mark,advance:ms=>{now+=ms;},
    issue:(extra={})=>host.issue({...req,envelope,locked,review,...extra})};
}
test("bound independent locks are preserved after actual composition",async()=>{
  const f=setup();
  f.mark(76,30,78,45); // Limited, explicit clipping by the reviewed authority.
  const receipt=await f.issue();
  f.locked.fill(0);f.envelope.fill(1); // Issuer-owned snapshots must still apply.
  const r=await f.host.render({...f.req,receipt});
  assert.equal(r.status,"REVIEW_ONLY",JSON.stringify(r.qa));
  assert.equal(r.qa.boundary.clipped,30);
  assert.equal(r.qa.changed_independent_locked,0);
  assert.equal(r.customer_release_authorized,false);
  let i=(35*96+76)*3;
  assert.deepEqual(r.pixels.subarray(i,i+3),f.req.rgb.subarray(i,i+3));
  assert.notDeepEqual(r.pixels,f.req.rgb);
});
test("no receipt, forged copy or another host cannot authorize",async()=>{
  const f=setup(), g=setup(), receipt=await f.issue();
  for(const [host,proof] of [[f.host,null],[f.host,{...receipt}],[g.host,receipt]]){
    const r=await host.render({...f.req,receipt:proof});
    assert.equal(r.reason,"INDEPENDENT_LOCK_UNAVAILABLE");
    assert.equal(r.pixels,null);
  }
});
test("changed image bytes or changed scope cannot use the prior receipt",async()=>{
  const f=setup(),receipt=await f.issue();
  const original=f.req.rgb.slice();f.req.rgb[0]^=1;
  assert.equal((await f.host.render({...f.req,receipt})).reason,"FRAME_OR_SCOPE_MISMATCH");
  for(const field of Object.keys(f.req.scope)){
    const scope={...f.req.scope,[field]:"new"};
    assert.equal((await f.host.render({...f.req,scope,rgb:original,receipt})).reason,"FRAME_OR_SCOPE_MISMATCH",field);
  }
});
test("stale or misbound model proposals fail without an image",async()=>{
  const f=setup(),receipt=await f.issue();
  for(const patch of [{frameSha256:"0".repeat(64)},{scope:{...f.req.scope,lookId:"older"}}]){
    const r=await f.host.render({...f.req,proposal:{...f.req.proposal,...patch},receipt});
    assert.equal(r.reason,"MODEL_PROPOSAL_BINDING_MISMATCH");
    assert.equal(r.pixels,null);
  }
});
test("large model overreach is withheld rather than cosmetically clipped",async()=>{
  const f=setup();f.mark(76,10,94,75);
  const r=await f.host.render({...f.req,receipt:await f.issue()});
  assert.equal(r.reason,"MATERIAL_BOUNDARY_DISAGREEMENT");
  assert.equal(r.pixels,null);
});
test("revocation during hashing prevents any late image; expiry does too",async()=>{
  const f=setup(),receipt=await f.issue({ttlMs:20});
  const inFlight=f.host.render({...f.req,receipt});
  f.host.revokeSession("s1");
  assert.equal((await inFlight).reason,"INDEPENDENT_LOCK_UNAVAILABLE");
  const pending=f.issue();f.host.revokeSession("s1");assert.equal(await pending,null);
  const second=await f.issue({ttlMs:20});f.advance(20);
  assert.equal((await f.host.render({...f.req,receipt:second})).reason,"INDEPENDENT_LOCK_UNAVAILABLE");
});
test("replacing a look revokes previous authorization and incomplete reviewer domains fail",async()=>{
  const f=setup();
  assert.equal(await f.issue({review:{face:"protected"}}),null);
  const receipt=await f.issue();const newer=await f.issue();
  assert.equal((await f.host.render({...f.req,receipt})).reason,"INDEPENDENT_LOCK_UNAVAILABLE");
  assert.equal((await f.host.render({...f.req,receipt:newer})).status,"REVIEW_ONLY");
  assert.throws(()=>createIndependentLockHost({reviewerId:"m",modelProviderId:"m"}));
});
