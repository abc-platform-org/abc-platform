/** Synthetic reference-lock replay only; reports counters, never image bytes. */
import {readFileSync} from "node:fs";
import {assessAshContour,CONTOUR_POLICY} from "./contour_acceptance.mjs";
import {createIndependentLockHost,LOCK_DOMAINS} from "./protected_host.mjs";
const payload=JSON.parse(readFileSync(0,"utf8"));
const decode=s=>new Uint8Array(Buffer.from(s,"base64"));
const rgb=decode(payload.rgb), witness=decode(payload.reference);
const zones=payload.reference_zones?decode(payload.reference_zones):null;
const locked=Uint8Array.from(witness,b=>b&1), envelope=Uint8Array.from(witness,b=>(b>>1)&1);
const proposal=Object.fromEntries(["matte","support","locked","confidence"].map(key=>[key,decode(payload[key])]));
const scope={sessionId:"synthetic-lock-replay",assetId:"fixture",lookId:"ash",
  consentVersion:"synthetic-only",modelVersion:"locked-models-v1"};
const host=createIndependentLockHost({reviewerId:"annotated-synthetic-fixture",modelProviderId:"dual-model-cpu"});
const {width,height}=payload;
Object.assign(proposal,{scope:{...scope},frameSha256:payload.source_hash});
let result;
try {
  // These existing conservative fixture locks are supplied as ground-truth inputs
  // to verify enforcement. This is not a benchmark of independent lock generation.
  const frame={scope,width,height,rgb};
  const review=Object.fromEntries(LOCK_DOMAINS.map(k=>[k,"protected"]));
  const receipt=await host.issue({...frame,locked,envelope,review});
  result=await host.render({...frame,proposal,receipt});
  let lockedChanged=0,outsideChanged=0;
  if(result.pixels)for(let i=0;i<witness.length;i++){
    const p=i*3;
    if(result.pixels[p]===rgb[p]&&result.pixels[p+1]===rgb[p+1]&&result.pixels[p+2]===rgb[p+2])continue;
    if(locked[i])lockedChanged++;
    if(!envelope[i])outsideChanged++;
  }
  // Score full protected replay separately from whether the engine can emit a review image.
  const regional = zones ? (result.pixels
    ? assessAshContour({source:rgb,output:result.pixels,reference:witness,regions:zones,
        proposal:proposal.matte,foldedLock:proposal.locked,enginePassed:result.status==="REVIEW_ONLY"})
    : {status:"WITHHELD",reason:"ENGINE_WITHHELD",rows:[]}) : null;
  process.stdout.write(JSON.stringify({status:result.status,reason:result.reason,
    changed_locked:result.pixels?lockedChanged:null,
    changed_outside:result.pixels?outsideChanged:null,qa:result.qa,...(regional?{regional_policy:CONTOUR_POLICY.id,regional}: {})}));
} finally {
  host.revokeSession(scope.sessionId);
  for(const bytes of [rgb,witness,zones,locked,envelope,...Object.values(proposal),result?.pixels])
    if(bytes instanceof Uint8Array)bytes.fill(0);
}
