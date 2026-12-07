/** Signed synthetic replay. Private test key is ephemeral and never exported. */
import {readFileSync} from "node:fs";
import {createReviewedAcquisition,REVIEW_CONTRACT} from "./reviewed_acquisition.mjs";

const {width,height,source_hash,...raw}=JSON.parse(readFileSync(0,"utf8"));
const synthetic=JSON.parse(readFileSync(new URL("../studio_safari/cohort/light.json",import.meta.url),"utf8"));
const unpack=s=>new Uint8Array(Buffer.from(s,"base64"));
const rgb=unpack(raw.rgb),reference=unpack(raw.reference);
const scope={sessionId:"synthetic-signed-review",assetId:synthetic.id,lookId:"ash",
  consentVersion:"synthetic-testing-only",modelVersion:"locked-models-v1"};
const proposal=Object.fromEntries(["matte","support","locked","confidence"].map(k=>[k,unpack(raw[k])]));
Object.assign(proposal,{frameSha256:source_hash,scope:{...scope}});
const keys=await crypto.subtle.generateKey({name:"ECDSA",namedCurve:"P-256"},false,["sign","verify"]);
const host=createReviewedAcquisition({reviewerId:"synthetic-test-reviewer",modelProviderId:"dual-model-cpu",reviewPublicKey:keys.publicKey,
  // Constant consent is permitted for this pinned fictional fixture only.
  consentActive:(candidate,purpose)=>candidate.assetId===synthetic.id&&
    candidate.consentVersion==="synthetic-testing-only"&&purpose==="HAIR_COLOR_PREVIEW",
  clock:()=>1000});
const witnessed=(...polygons)=>({status:"protected",polygons});
const frame={scope,width,height,rgb};
const [background,faceAndNeck,clothes]=synthetic.protected;
const record={contract:REVIEW_CONTRACT,reviewer:"synthetic-test-reviewer",review_id:"light-geometry",
  scope,frame_sha256:source_hash,width,height,expires_at:61000,envelope:synthetic.ash_hair,
  regions:{face:witnessed(faceAndNeck),neck:witnessed(faceAndNeck),background:witnessed(background),
    clothes:witnessed(clothes),scalp_part:witnessed(...synthetic.ash_part_lock)}};
const reviewBytes=new TextEncoder().encode(JSON.stringify(record));
const signature=new Uint8Array(await crypto.subtle.sign({name:"ECDSA",hash:"SHA-256"},keys.privateKey,reviewBytes));
let result;
try {
  const bound=await host.acquire({...frame,reviewBytes,signature});
  result=bound.receipt?await host.render({...frame,proposal,receipt:bound.receipt}):bound;
  let changedReferenceLocks=0,changedOutsideReference=0;
  if(result.pixels)for(let i=0;i<reference.length;i++){
    const p=i*3;
    if(result.pixels[p]===rgb[p]&&result.pixels[p+1]===rgb[p+1]&&result.pixels[p+2]===rgb[p+2])continue;
    if(reference[i]&1)changedReferenceLocks++;
    if(!(reference[i]&2))changedOutsideReference++;
  }
  process.stdout.write(JSON.stringify({acquisition_status:bound.status,status:result.status,reason:result.reason,
    changed_reference_locked:result.pixels?changedReferenceLocks:null,
    changed_outside_reference:result.pixels?changedOutsideReference:null,
    independent_reference_passed:!!result.pixels&&changedReferenceLocks===0&&changedOutsideReference===0,
    customer_release_authorized:false}));
} finally {
  host.revokeSession(scope.sessionId);
  for(const b of [rgb,reference,reviewBytes,signature,result?.pixels,...Object.values(proposal)])if(b instanceof Uint8Array)b.fill(0);
}
