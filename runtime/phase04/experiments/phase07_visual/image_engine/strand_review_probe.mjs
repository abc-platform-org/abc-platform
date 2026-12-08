/** Synthetic-only bridge; outputs counters, not planes or private keys. */
import {readFileSync} from "node:fs";
import {verifyReviewedHints} from "./strand_review_proof.mjs";
import {reviewerKeys,signSyntheticReview,testSigners} from "./strand_review_fixture.mjs";

const p=JSON.parse(readFileSync(0,"utf8"));
const bytes=s=>new Uint8Array(Buffer.from(s,"base64"));
const frame={width:p.width,height:p.height,rgb:bytes(p.rgb),hint:bytes(p.hint),
  envelope:bytes(p.envelope),locked:bytes(p.locked),
  scope:{sessionId:"paired-oracle",assetId:p.case,lookId:"ash",
    consentVersion:"synthetic-only",modelVersion:"ridge-v1"}};
const labels=bytes(p.labels);
const signers=await testSigners();
const config={reviewers:reviewerKeys(signers),consentActive:s=>s.consentVersion==="synthetic-only",clock:()=>1000};
try{
  // The synthetic oracle is shared on purpose; separate test keys do not
  // claim two independent real reviewers judged a customer's image.
  const reviews=await signSyntheticReview(frame,signers,[labels,labels]);
  const r=await verifyReviewedHints({...frame,reviews},config);
  const hardLocked={...frame,locked:new Uint8Array(frame.locked.length).fill(1)};
  const k=await verifyReviewedHints({...hardLocked,reviews:await signSyntheticReview(hardLocked,signers,[labels,labels])},config);
  let retainedOpaque=0,retainedOther=0;
  if(r.hint){
    for(let i=0;i<labels.length;i++)if(r.hint[i]){
      if(labels[i]===1)retainedOpaque++;else retainedOther++;
    }
    r.hint.fill(0);
  }
  process.stdout.write(JSON.stringify({status:r.status,retained_opaque:retainedOpaque,retained_other:retainedOther,
    disputed:r.disputed??null,blocked:r.blocked??null,all_locked_control:k.reason,
    render_authorized:false}));
}finally{
  for(const m of [frame.rgb,frame.hint,frame.envelope,frame.locked,labels])m.fill(0);
}
