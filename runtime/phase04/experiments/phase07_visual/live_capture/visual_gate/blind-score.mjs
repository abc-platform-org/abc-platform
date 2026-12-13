/** Coordinator-local adapter. run() is the trusted pinned renderer plus its
 * rasterizer, not a browser submission. No labels are passed to run().
 * A v7 hair label cannot certify a strand or known mixed alpha. */
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {verifyPairForScoring} from '../blind_reference/verify.mjs';
import {alignConsensus} from './alignment.mjs';
import {scoreVisual,visualReasons} from './pixels.mjs';

const file=readFileSync(new URL('../blind_reference/public-pilot.cohort.v7.json',import.meta.url));
const cohort=JSON.parse(file);
const sha=createHash('sha256').update(file).digest('hex');

export async function scoreFrozenPilotCase({id,source,registry,packets,run}){
 const c=cohort.cases.find(x=>x.id===id);
 if(!c||typeof run!=='function')throw Error('UNREGISTERED_BLIND_CASE_OR_RUNNER');
 const canonical=Buffer.from(source);
 let r,mask,native;
 try{
  // Pin input bytes before passing input to the local renderer; keep a
  // separate copy untouched for verification against the signed receipts.
  if(createHash('sha256').update(canonical).digest('hex')!==c.photoSha256)throw Error('PHOTO_DIGEST_MISMATCH');
  native=verifyPairForScoring(c,sha,registry,packets,canonical);
  const scratch=Buffer.from(canonical);
  try{r=await run(scratch);}finally{scratch.fill(0);}
  if(r?.status==='RETAKE_REQUIRED')return Object.freeze({id,status:'WITHHELD_POSITIVE_CASE',releaseAccepted:false});
  if(r?.status!=='RENDERED')throw Error('RENDER_OUTCOME_INVALID');
  const alignment=alignConsensus(c,native,r.geometry);mask=alignment.mask;
  const visual=scoreVisual({width:r.geometry.width,height:r.geometry.height,before:r.before,after:r.after,reference:mask});
  const reasons=[...visualReasons(visual),'V7_HAS_NO_SEPARATE_STRAND_OR_ALPHA_REFERENCE'];
  if(alignment.accepted[1]*10<9*alignment.native[1]||alignment.accepted[2]*10<9*alignment.native[2])
   reasons.push('INSUFFICIENT_GEOMETRY_CLASS_RETENTION');
  return {id,status:'DIAGNOSTIC_ONLY',reasons,visual,alignment:{
   native:alignment.native,accepted:alignment.accepted,rendered:alignment.rendered,uncertain:alignment.uncertain},
   releaseAccepted:false,physicalIphone:'NOT_EVALUATED'};
 }finally{
  canonical.fill(0);native?.fill(0);mask?.fill(0);r?.before?.fill(0);r?.after?.fill(0);
 }
}
