import {ASH_CONTRACT,renderNaturalAsh} from "./ash.mjs";

/** Trusted-host boundary for evaluation only. Never pass this issuer to an upload/UI client. */
export const LOCK_POLICY = "abc.l07.independent-lock.v1";
export const LOCK_DOMAINS = Object.freeze(["face","scalp_part","neck","clothes","background"]);
const MAX_PIXELS = 1024*1024;
const MAX_TTL_MS = 120_000;
const deny = (reason, qa=null) =>
  ({status:"UNAVAILABLE", reason, qa, pixels:null, customer_release_authorized:false});
const binary = (buffer,size) =>
  buffer instanceof Uint8Array && buffer.length===size && !buffer.some(x=>x>1);
const byteArray = (buffer,size) => buffer instanceof Uint8Array && buffer.length===size;
const scopeKey = fields => JSON.stringify(LOCK_FIELDS.map(k=>fields[k]));
const LOCK_FIELDS = ["sessionId","assetId","lookId","consentVersion","modelVersion"];
const validScope = scope=>scope && LOCK_FIELDS.every(k=>typeof scope[k]==="string" &&
  scope[k].length>0 && scope[k].length<=128);
const validSize = (w,h)=>Number.isInteger(w)&&Number.isInteger(h)&&w>=32&&h>=32&&
  w<=2048&&h<=2048&&w*h<=MAX_PIXELS;
const hex = bytes=>Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,"0")).join("");
const digest = async buffer=>hex(await globalThis.crypto.subtle.digest("SHA-256",buffer));

function satisfiesDomains(review) {
  return review!==null && typeof review==="object" &&
    LOCK_DOMAINS.every(k=>review[k]==="protected"||review[k]==="reviewed_not_visible") &&
    review.background==="protected";
}

// Snapshot all externally supplied arrays. A render cannot observe edits to a
// receipt, frame, or model proposal while the digest promise is pending.
function snapshotProposal(proposal,size) {
  if(!proposal || !binary(proposal.support,size) || !binary(proposal.locked,size) ||
    !byteArray(proposal.confidence,size) || !byteArray(proposal.matte,size)) return null;
  return Object.fromEntries(["matte","support","locked","confidence"].map(key=>[key,new Uint8Array(proposal[key])]));
}
function dispose(buffers) { for(const item of buffers)item?.fill(0); }

export function createIndependentLockHost({reviewerId, modelProviderId, clock=Date.now}) {
  if(typeof reviewerId!=="string"||!reviewerId||typeof modelProviderId!=="string"||
     !modelProviderId||reviewerId===modelProviderId||typeof clock!=="function") throw new TypeError("separate trusted providers required");
  const records=new WeakMap(), bySession=new Map(), pending=new Map();
  const live=record=>record && !record.revoked && clock()<record.expiresAt;
  const forget=record=>{
    record.revoked=true;
    if(bySession.get(record.sessionId)===record)bySession.delete(record.sessionId);
    dispose([record.envelope,record.locked]);
  };
  // Only the trusted reviewed-lock provider calls issue. The caller must
  // independently authenticate that reviewer and bind the current consent.
  async function issue({scope,width,height,rgb,envelope,locked,review,ttlMs=60_000}) {
    if(!validScope(scope)||!validSize(width,height)||
      !Number.isInteger(ttlMs)||ttlMs<1||ttlMs>MAX_TTL_MS||!satisfiesDomains(review)) return null;
    const size=width*height;
    if(!byteArray(rgb,3*size)||!binary(envelope,size)||!binary(locked,size)||
      !envelope.includes(1)||!locked.includes(1))return null;
    const sessionId=scope.sessionId, boundScope=scopeKey(scope);
    // Keep unexpired data bounded and make a new issue invalidate the old look.
    for(const record of bySession.values()) if(!live(record))forget(record);
    if(!pending.has(sessionId)&&pending.size>=32)return null;
    if(!bySession.has(sessionId)&&bySession.size>=32)return null;
    const ticket={}; pending.set(sessionId,ticket);
    if(bySession.has(sessionId))forget(bySession.get(sessionId));
    const e=new Uint8Array(envelope),l=new Uint8Array(locked),f=new Uint8Array(rgb);
    const expiresAt=clock()+ttlMs;
    let keep=false;
    try {
      const frameHash=await digest(f);
      if(pending.get(sessionId)!==ticket||clock()>=expiresAt||bySession.size>=32)return null;
      const receipt=Object.freeze({policy:LOCK_POLICY});
      const record={scope:boundScope,sessionId,width,height,frameHash,envelope:e,locked:l,expiresAt,revoked:false};
      records.set(receipt,record);
      bySession.set(sessionId,record);
      keep=true;
      return receipt;
    } finally {
      f.fill(0);
      if(!keep)dispose([e,l]);
      if(pending.get(sessionId)===ticket)pending.delete(sessionId);
    }
  }
  function revokeSession(sessionId) {
    pending.delete(sessionId);
    if(bySession.has(sessionId))forget(bySession.get(sessionId));
  }
  async function render({scope,width,height,rgb,proposal,receipt}) {
    const record=records.get(receipt);
    if(!live(record)){if(record&&!record.revoked)forget(record);return deny("INDEPENDENT_LOCK_UNAVAILABLE");}
    if(!validScope(scope)||scopeKey(scope)!==record.scope||width!==record.width||height!==record.height||
      !byteArray(rgb,width*height*3)) return deny("FRAME_OR_SCOPE_MISMATCH");
    // Trusted model bridge tags the proposal at inference time; this is a
    // consistency check, not an authentication scheme for untrusted clients.
    if(!proposal||proposal.frameSha256!==record.frameHash||
      !validScope(proposal.scope)||scopeKey(proposal.scope)!==record.scope)
      return deny("MODEL_PROPOSAL_BINDING_MISMATCH");
    const draft=snapshotProposal(proposal,width*height);
    if(!draft)return deny("MODEL_PROPOSAL_INVALID");
    const frame=new Uint8Array(rgb);
    let out;
    try {
      if(await digest(frame)!==record.frameHash)return deny("FRAME_OR_SCOPE_MISMATCH");
      if(!live(record))return deny("INDEPENDENT_LOCK_UNAVAILABLE");
      let proposed=0, clipped=0, clippedCore=0;
      for(let i=0;i<width*height;i++){
        if(draft.matte[i]&&(!draft.support[i]||draft.locked[i]))return deny("MODEL_PROPOSAL_CONFLICT");
        if(draft.matte[i])proposed++;
        if(!record.envelope[i]||record.locked[i]){
          if(draft.matte[i])clipped++;
          if(draft.matte[i]>=224)clippedCore++;
          draft.matte[i]=0;
          draft.support[i]=0;
        }
        draft.locked[i] ||= record.locked[i];
      }
      const clipping={proposed,clipped,clipped_core:clippedCore};
      // Limited overlap may be clipped by an independently reviewed boundary.
      // A gross conflict is a disagreement, not grounds to pretend the mask passed.
      if(!proposed||clipped/proposed>.15||clippedCore/proposed>.08) return deny("MATERIAL_BOUNDARY_DISAGREEMENT",clipping);
      out=renderNaturalAsh({contract:ASH_CONTRACT,width,height,rgb:frame,...draft});
      if(!out.pixels)return deny(out.reason,out.qa);
      // Check the *final* output against the independent authority, not the
      // intersection already given to the compositor.
      for(let i=0;i<width*height;i++){
        if(record.envelope[i]&&!record.locked[i])continue;
        const p=i*3;
        if(out.pixels[p]!==frame[p]||out.pixels[p+1]!==frame[p+1]||out.pixels[p+2]!==frame[p+2])
          return deny("INDEPENDENT_OUTPUT_QA_FAILED");
      }
      if(!live(record))return deny("INDEPENDENT_LOCK_UNAVAILABLE");
      const pixels=out.pixels;
      out=null;
      return {status:"REVIEW_ONLY",reason:"INDEPENDENT_LOCK_SYNTHETIC_CANDIDATE",
        pixels,qa:{boundary:clipping,changed_independent_locked:0,changed_outside_independent_envelope:0},
        customer_release_authorized:false};
    } finally {
      dispose([frame,...Object.values(draft),out?.pixels]);
    }
  }
  return Object.freeze({issue,render,revokeSession});
}
