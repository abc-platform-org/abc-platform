import test from "node:test";
import assert from "node:assert/strict";
import {VOTE,verifyReviewedHints} from "./strand_review_proof.mjs";
import {testSigners,signSyntheticReview,reviewerKeys} from "./strand_review_fixture.mjs";

const signers=await testSigners();
async function fixture(){
  const frame={width:5,height:1,rgb:new Uint8Array(15).fill(99),
    hint:new Uint8Array([1,1,1,1,1]),envelope:new Uint8Array([1,1,1,0,1]),
    locked:new Uint8Array([0,0,1,0,0]),
    scope:{sessionId:"s",assetId:"f",consentVersion:"c",lookId:"ash",modelVersion:"1"}};
  const a=new Uint8Array([1,1,1,1,1]), b=new Uint8Array([1,3,1,1,0]);
  return {...frame,reviews:await signSyntheticReview(frame,signers,[a,b])};
}
const config={reviewers:reviewerKeys(signers), consentActive:()=>true,clock:()=>1000};

test("requires agreement and retains neither mixed/unknown, locked nor out-of-envelope hints",async()=>{
  const frame=await fixture(),r=await verifyReviewedHints(frame,config);
  assert.equal(r.status,"REVIEW_EVIDENCE_ONLY");
  assert.deepEqual([...r.hint],[1,0,0,0,0]);
  assert.equal(r.retained,1);assert.equal(r.disputed,2);assert.equal(r.blocked,2);
  assert.equal(r.render_authorized,false);assert.equal(r.customer_release_authorized,false);
  assert.equal(frame.rgb[0],99);assert.equal(frame.reviews[0].labels[0],1);
});

test("blocks one reviewer and reused key under a different label",async()=>{
  const f=await fixture();
  assert.equal((await verifyReviewedHints({...f,reviews:[f.reviews[0]]},config)).reason,"TWO_INDEPENDENT_REVIEWS_REQUIRED");
  const k=config.reviewers;
  assert.equal((await verifyReviewedHints(f,{...config,reviewers:[k[0],{...k[1],publicKey:k[0].publicKey}]})).reason,
    "REVIEW_KEY_REUSED");
});

test("binds both votes to every image, guide, lock, scope and label",async()=>{
  for(const field of ["rgb","hint","envelope","locked","scope","labels","signature","dimensions"]){
    const f=await fixture();
    if(field==="scope")f.scope.lookId="other";
    else if(field==="labels")f.reviews[1].labels[1]=VOTE.OPAQUE_HAIR;
    else if(field==="signature")f.reviews[0].signature[0]^=1;
    else if(field==="dimensions"){f.width=1;f.height=5;}
    else f[field][0]^=1;
    const r=await verifyReviewedHints(f,config);
    assert.equal(r.reason,"REVIEW_BINDING_INVALID",field);
    assert.equal(r.hint,null);
  }
});

test("revocation during verification, expired work and malformed evidence yield no hints",async()=>{
  const f=await fixture();
  let calls=0, ticks=0;
  const revoked=await verifyReviewedHints(f,{...config,consentActive:()=>++calls===1});
  assert.equal(revoked.reason,"CONSENT_INACTIVE");assert.equal(revoked.hint,null);
  assert.equal((await verifyReviewedHints(f,{...config,clock:()=>++ticks===1?1000:2000})).reason,"REVIEW_EXPIRED");
  assert.equal((await verifyReviewedHints(f,{...config,clock:()=>2000})).reason,"INVALID_OR_EXPIRED_REVIEW");
  assert.equal((await verifyReviewedHints({...f,width:-1,height:-5},config)).reason,"INVALID_FRAME");
});

test("does not observe mutations made after asynchronous verification starts",async()=>{
  const f=await fixture();
  const promise=verifyReviewedHints(f,config);
  f.rgb[0]^=1;f.hint.fill(0);f.reviews[0].labels.fill(0);
  const r=await promise;
  assert.deepEqual([...r.hint],[1,0,0,0,0]);
});

test("approved semantically but locked by the existing authority stays unavailable",async()=>{
  const f=await fixture();
  f.locked.fill(1);
  f.reviews=await signSyntheticReview(f,signers,[new Uint8Array(5).fill(1),new Uint8Array(5).fill(1)]);
  const r=await verifyReviewedHints(f,config);
  assert.equal(r.reason,"NO_DOUBLE_CONFIRMED_HINTS");
  assert.equal(r.hint,null);assert.equal(r.blocked,5);
});
