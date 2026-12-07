import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import test from "node:test";
import {createReviewedAcquisition,REVIEW_CONTRACT} from "./reviewed_acquisition.mjs";

const rect=(a,b,c,d)=>[[a,b],[c,b],[c,d],[a,d]];
const region=(...polygons)=>({status:"protected",polygons});
const keys=await crypto.subtle.generateKey({name:"ECDSA",namedCurve:"P-256"},false,["sign","verify"]);
const signingKey=keys.privateKey;
async function sign(record,key=signingKey) {
  const reviewBytes=new TextEncoder().encode(JSON.stringify(record));
  const signature=new Uint8Array(await crypto.subtle.sign({name:"ECDSA",hash:"SHA-256"},key,reviewBytes));
  return {reviewBytes,signature};
}
function fixture(width=104,height=100,offset=0){
  const size=width*height;
  const rgb=Uint8Array.from({length:3*size},(_,i)=>[180,154,108][i%3]);
  const scope={sessionId:"one",assetId:"new-frame",lookId:"ash",consentVersion:"v1",modelVersion:"mock-segmentation"};
  const frameSha256=createHash("sha256").update(rgb).digest("hex");
  const proposal={frameSha256,scope:{...scope},support:new Uint8Array(size),
    locked:new Uint8Array(size),matte:new Uint8Array(size),confidence:new Uint8Array(size).fill(255)};
  for(let y=12;y<75;y++)for(let x=18+offset;x<78+offset;x++){
    const u=x-offset;
    if((y>=25&&y<37&&u>=43&&u<57)||(y>=14&&y<20&&u>=48&&u<50)||(y>=64&&u>=44&&u<57))continue;
    const i=y*width+x;proposal.support[i]=1;proposal.matte[i]=245;
  }
  const review={contract:REVIEW_CONTRACT,reviewer:"isolated-reviewer",review_id:"synthetic-review",
    scope:{...scope},frame_sha256:frameSha256,width,height,expires_at:10060,
    envelope:[rect(16+offset,10,80+offset,78)],
    regions:{
      face:region(rect(43+offset,24,57+offset,37)),
      scalp_part:region(rect(48+offset,11,50+offset,20)),
      neck:region(rect(44+offset,64,57+offset,75)),
      clothes:region(rect(0,78,width,height)),
      background:region(rect(0,0,width,8))
    }};
  return {scope,width,height,rgb,proposal,review};
}
const make=(consentActive=()=>true)=>createReviewedAcquisition({
  reviewerId:"isolated-reviewer",reviewPublicKey:keys.publicKey,modelProviderId:"model",clock:()=>10000,consentActive
});
async function acquire(host,f,record=f.review){
  return host.acquire({...f,...await sign(record)});
}
for(const [w,h,shift] of [[104,100,0],[132,144,16],[112,86,6]]){
  test(`a review supplies real raster locks for a new ${w}x${h} test frame`,async()=>{
    const host=make(),f=fixture(w,h,shift),r=await acquire(host,f);
    assert.equal(r.status,"REVIEW_BOUND",r.reason);
    const out=await host.render({...f,receipt:r.receipt});
    assert.equal(out.status,"REVIEW_ONLY",out.reason);
    const pixel=(buf,x,y)=>buf.subarray(3*(y*w+x),3*(y*w+x)+3);
    for(const [x,y] of [[44+shift,28],[49+shift,18],[45+shift,70],[30,80],[25,4]]){
      assert.deepEqual(pixel(f.rgb,x,y),pixel(out.pixels,x,y));
    }
    assert.notDeepEqual(pixel(f.rgb,31+shift,49),pixel(out.pixels,31+shift,49));
    assert.equal(out.customer_release_authorized,false);
  });
}
test("untrusted key, tampering and a receipt for different bytes fail",async()=>{
  const host=make(),f=fixture();
  const alt=await crypto.subtle.generateKey({name:"ECDSA",namedCurve:"P-256"},false,["sign","verify"]);
  let bad=await sign(f.review,alt.privateKey);
  assert.equal((await host.acquire({...f,...bad})).reason,"REVIEW_SIGNATURE_INVALID");
  bad=await sign(f.review);bad.reviewBytes[0]^=1;
  assert.equal((await host.acquire({...f,...bad})).reason,"REVIEW_SIGNATURE_INVALID");
  bad=await sign(f.review);f.rgb[0]^=1;
  assert.equal((await host.acquire({...f,...bad})).reason,"REVIEW_FRAME_OR_SCOPE_MISMATCH");
});
test("missing required regions, invalid geometry and expired approvals cannot issue locks",async()=>{
  const host=make(),f=fixture();
  const regions=structuredClone(f.review.regions);delete regions.neck;
  assert.equal((await acquire(host,f,{...f.review,regions})).reason,"REVIEW_GEOMETRY_INVALID");
  const invalid=[[[10,10],[60,50],[10,50],[60,10]]];
  assert.equal((await acquire(host,f,{...f.review,envelope:invalid})).reason,"REVIEW_GEOMETRY_INVALID");
  assert.equal((await acquire(host,f,{...f.review,expires_at:10000})).reason,"REVIEW_EXPIRED_OR_UNBOUNDED");
});
test("scope replay and missing or revoked consent cannot return pixels",async()=>{
  let active=true;
  const host=make(()=>active),f=fixture();
  const out=await acquire(host,f);
  assert.equal((await acquire(host,f)).reason,"REVIEW_REPLAY_OR_CAPACITY");
  active=false;
  const blocked=await host.render({...f,receipt:out.receipt});
  assert.equal(blocked.pixels,null);
  assert.equal(blocked.reason,"CONSENT_OR_SESSION_INACTIVE");
  assert.equal((await acquire(host,f,{...f.review,review_id:"second"})).reason,"CONSENT_OR_SESSION_INACTIVE");
});
test("revocation mid-review and consent withdrawal after composition return no pixels",async()=>{
  let resolve;
  const f=fixture(),host=make(()=>new Promise(r=>{resolve=r;}));
  const proof=await sign(f.review);
  const pending=host.acquire({...f,...proof});
  while(!resolve)await new Promise(r=>setTimeout(r,1));
  host.revokeSession(f.scope.sessionId);resolve(true);
  assert.equal((await pending).reason,"CONSENT_OR_SESSION_INACTIVE");
  let checks=0;
  const host2=make(()=>++checks<3),r=await acquire(host2,f);
  assert.equal(r.status,"REVIEW_BOUND");
  const out=await host2.render({...f,receipt:r.receipt});
  assert.equal(out.reason,"CONSENT_OR_SESSION_INACTIVE");
  assert.equal(out.pixels,null);
});
