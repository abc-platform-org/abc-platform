/** Coordinator-only. Trust registry must be pinned separately by the
 * coordinator. Signed test identities must never carry a HUMAN role. */
import {createHash,createPublicKey,verify} from 'node:crypto';
import {strict as assert} from 'node:assert';
import {agreement,checkedCase} from './reference.mjs';
const SHA=/^[a-f0-9]{64}$/;
const hash=b=>createHash('sha256').update(b).digest('hex');
const digest=key=>hash(key.export({type:'spki',format:'der'}));
function authenticate(c,cohortSha,registry,packets,source){
 checkedCase(c);assert(SHA.test(cohortSha));
 if(!source||hash(source)!==c.photoSha256)throw Error('PHOTO_DIGEST_MISMATCH');
 if(!Array.isArray(registry)||registry.length!==2||registry[0].reviewer===registry[1].reviewer||
    registry[0].challenge===registry[1].challenge||registry.some(x=>!SHA.test(x.challenge)||
    typeof x.reviewer!=='string'||!x.reviewer||!['INDEPENDENT_HUMAN','SYNTHETIC_TEST'].includes(x.role)))
  throw Error('DISTINCT_PINNED_REVIEWERS_REQUIRED');
 if(!Array.isArray(packets)||packets.length!==2)throw Error('TWO_SIGNED_LABEL_FILES_REQUIRED');
 const fps=new Set(),reviews=[];
 for(const entry of registry){
  const key=createPublicKey(entry.publicKey);
  if(key.asymmetricKeyType!=='ed25519')throw Error('REVIEWER_KEY_NOT_ED25519');
  const fp=digest(key);
  if(fps.has(fp))throw Error('REUSED_REVIEWER_KEY');
  fps.add(fp);
  const matches=packets.filter(v=>v.reviewer===entry.reviewer);
  if(matches.length!==1)throw Error('REVIEWER_SUBMISSION_MISMATCH');
  const p=matches[0];
  if(typeof p.text!=='string'||p.text.length>3_000_000||typeof p.signature!=='string'||
     !/^[A-Za-z0-9+/]{86}==$/.test(p.signature))
   throw Error('INVALID_REVIEW_PACKET');
  if(!verify(null,Buffer.from(p.text,'utf8'),key,Buffer.from(p.signature,'base64')))throw Error('INVALID_REVIEW_SIGNATURE');
  const r=JSON.parse(p.text);
  if(r.challenge!==entry.challenge||r.cohortSha256!==cohortSha)throw Error('WRONG_FROZEN_COHORT_OR_INVITATION');
  reviews.push(r);
 }
 const m=agreement(c,...reviews),human=registry.every(v=>v.role==='INDEPENDENT_HUMAN');
 // Distinct signatures prove file attribution to pinned keys, not human
 // independence; trust in role assignment remains a coordinator decision.
 const reasons=human?m.reasons:[...m.reasons,'SYNTHETIC_OR_UNATTESTED_REVIEWER'];
 return {status:reasons.length?'PENDING_OR_REJECTED':'REFERENCE_ELIGIBLE_FOR_QUALITY_TEST',
    caseId:c.id,counts:m.count,reasons,releaseAccepted:false,consensus:m.consensus};
}

// Preserve the original summary-only API: receipts never expose label pixels.
export function verifyPair(...args){
 const {consensus,...receipt}=authenticate(...args);
 consensus.fill(0);
 return receipt;
}
// Only the local blinded scorer uses this path; reference masks never enter the renderer.
export function verifyPairForScoring(...args){
 const r=authenticate(...args);
 if(r.reasons.length){r.consensus.fill(0);throw Error('REFERENCE_NOT_ELIGIBLE');}
 return r.consensus;
}
