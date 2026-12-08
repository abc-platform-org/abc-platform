/** Dual semantic evidence for offline review. This module cannot issue render authority. */
export const CONTRACT="abc.l07.strand-proof.v1";
export const VOTE=Object.freeze({UNKNOWN:0, OPAQUE_HAIR:1, PROTECTED:2, MIXED:3});
const FIELDS=["sessionId","assetId","consentVersion","lookId","modelVersion"];
const BIN=(b,n,max=1)=>b instanceof Uint8Array&&b.length===n&&!b.some(x=>x>max);
const ID=s=>typeof s==="string"&&s.length>=1&&s.length<=128;
const deny=reason=>({status:"WITHHELD",reason,hint:null,render_authorized:false});
const utf8=new TextEncoder();
const hex=b=>Array.from(new Uint8Array(b),x=>x.toString(16).padStart(2,"0")).join("");
const sha=async b=>hex(await crypto.subtle.digest("SHA-256",b));
const fieldsOk=s=>s&&FIELDS.every(k=>ID(s[k]));
const validTime=t=>Number.isSafeInteger(t)&&t>=0;

export async function frameBinding({width,height,rgb,hint,envelope,locked,scope}) {
  if(!Number.isSafeInteger(width)||!Number.isSafeInteger(height)||width<1||height<1||
    width>2048||height>2048||width*height>1024**2||!fieldsOk(scope))
    throw new TypeError("invalid frame metadata");
  const n=width*height;
  if(!BIN(rgb,n*3,255)||![hint,envelope,locked].every(v=>BIN(v,n)))
    throw new TypeError("invalid canonical planes");
  return Object.freeze({width,height,scope:Object.freeze(FIELDS.map(k=>scope[k])),
    frame:await sha(rgb),hint:await sha(hint),envelope:await sha(envelope),locked:await sha(locked)});
}

export async function reviewMessage(binding,reviewer,expiresAt,labels){
  // An ordered, versioned tuple avoids delimiter ambiguity. The detached
  // signature is not part of the hashed message.
  return utf8.encode(JSON.stringify([CONTRACT,binding.width,binding.height,...binding.scope,
    binding.frame,binding.hint,binding.envelope,binding.locked,reviewer,expiresAt,await sha(labels)]));
}

export async function verifyReviewedHints(input,{reviewers,consentActive,clock=Date.now}={}){
  const {width,height,rgb,hint,envelope,locked,scope,reviews}=input??{};
  if(!Number.isSafeInteger(width)||!Number.isSafeInteger(height)||width<1||height<1||
    width>2048||height>2048||width*height>1024**2)return deny("INVALID_FRAME");
  const n=width*height;
  if(!fieldsOk(scope)||
    !BIN(rgb,n*3,255)||![hint,envelope,locked].every(v=>BIN(v,n)))
    return deny("INVALID_FRAME");
  if(!Array.isArray(reviewers)||reviewers.length!==2||!Array.isArray(reviews)||reviews.length!==2||
    typeof consentActive!=="function"||typeof clock!=="function")
    return deny("TWO_INDEPENDENT_REVIEWS_REQUIRED");
  if(!reviewers.every(x=>ID(x?.id)&&x.publicKey?.type==="public"&&x.publicKey?.algorithm?.name==="ECDSA"&&
      x.publicKey?.algorithm?.namedCurve==="P-256")||reviewers[0].id===reviewers[1].id)
    return deny("INVALID_REVIEWER_PAIR");
  const order=reviewers.map(x=>({...x}));
  const started=clock();
  if(!validTime(started))return deny("INVALID_CLOCK");
  if(!reviews.every((r,i)=>r?.reviewer===order[i].id&&BIN(r.labels,n,3)&&BIN(r.signature,64,255)&&
      validTime(r.expiresAt)&&r.expiresAt>started&&r.expiresAt-started<=120_000))
    return deny("INVALID_OR_EXPIRED_REVIEW");
  // Snapshots close the async mutation gap. No raw plane is returned or logged.
  const immutableScope=Object.freeze(Object.fromEntries(FIELDS.map(k=>[k,scope[k]])));
  const snapshot={width,height,rgb:rgb.slice(),hint:hint.slice(),envelope:envelope.slice(),
    locked:locked.slice(),scope:immutableScope};
  const votes=reviews.map(r=>({...r,labels:r.labels.slice(),signature:r.signature.slice()}));
  let result=null;
  try{
    const keys=await Promise.all(order.map(r=>crypto.subtle.exportKey("spki",r.publicKey)));
    if(hex(keys[0])===hex(keys[1]))return deny("REVIEW_KEY_REUSED");
    if(await consentActive(immutableScope)!==true)return deny("CONSENT_INACTIVE");
    const binding=await frameBinding(snapshot);
    for(let i=0;i<votes.length;i++){
      const {reviewer,expiresAt,labels,signature}=votes[i];
      if(!await crypto.subtle.verify({name:"ECDSA",hash:"SHA-256"},order[i].publicKey,signature,
          await reviewMessage(binding,reviewer,expiresAt,labels)))return deny("REVIEW_BINDING_INVALID");
    }
    result=new Uint8Array(n);
    let retained=0,disputed=0,blocked=0;
    for(let i=0;i<n;i++){
      if(!snapshot.hint[i])continue;
      if(snapshot.locked[i]||!snapshot.envelope[i]){blocked++;continue;}
      if(votes.some(v=>v.labels[i]!==VOTE.OPAQUE_HAIR)){disputed++;continue;}
      result[i]=1;retained++;
    }
    if(await consentActive(immutableScope)!==true)return deny("CONSENT_INACTIVE");
    const finished=clock();
    if(!validTime(finished)||finished<started||votes.some(v=>v.expiresAt<=finished))
      return deny("REVIEW_EXPIRED");
    if(!retained)return {...deny("NO_DOUBLE_CONFIRMED_HINTS"),disputed,blocked};
    const hint=result;result=null;
    return {status:"REVIEW_EVIDENCE_ONLY",reason:"TWO_BOUND_REVIEWS_AGREE",hint,retained,disputed,blocked,
      render_authorized:false,customer_release_authorized:false};
  }catch{return deny("REVIEW_VERIFICATION_FAILED");}
  finally{
    for(const m of [snapshot.rgb,snapshot.hint,snapshot.envelope,snapshot.locked,result,
      ...votes.flatMap(v=>[v.labels,v.signature])])m?.fill(0);
  }
}
