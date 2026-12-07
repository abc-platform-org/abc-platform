import {createIndependentLockHost,LOCK_DOMAINS} from "./protected_host.mjs";

export const REVIEW_CONTRACT = "abc.l07.reviewed-protection.geometry.v1";
const SCOPE = ["sessionId","assetId","lookId","consentVersion","modelVersion"];
const MAX_LEASE = 120_000;
const MAX_REVIEW_BYTES = 24_000;
const MAX_PIXELS = 1024*1024;
const isInt=Number.isInteger;
const frameOk=(w,h)=>isInt(w)&&isInt(h)&&w>=32&&h>=32&&w<=2048&&h<=2048&&w*h<=MAX_PIXELS;
const textId=s=>typeof s==="string"&&s.length>0&&s.length<=128;
const exact=(value,fields)=>value && typeof value==="object"&&!Array.isArray(value)&&
  Object.keys(value).length===fields.length && fields.every(k=>Object.hasOwn(value,k));
const scopeOk=value=>exact(value,SCOPE)&&SCOPE.every(k=>textId(value[k]));
const sameScope=(a,b)=>SCOPE.every(k=>a[k]===b[k]);
const fail=reason=>({status:"UNAVAILABLE",reason,receipt:null,pixels:null,customer_release_authorized:false});

function cross(a,b,c){return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);}
function touches(a,b,c,d){
  const min=(p,q,k)=>Math.min(p[k],q[k]);
  const max=(p,q,k)=>Math.max(p[k],q[k]);
  return [0,1].every(k=>Math.max(min(a,b,k),min(c,d,k))<=Math.min(max(a,b,k),max(c,d,k))) &&
    cross(a,b,c)*cross(a,b,d)<=0 && cross(c,d,a)*cross(c,d,b)<=0;
}
function simple(poly,w,h){
  if(!Array.isArray(poly)||poly.length<3||poly.length>48||
    !poly.every(p=>Array.isArray(p)&&p.length===2&&p.every(isInt)&&p[0]>=0&&p[0]<=w&&p[1]>=0&&p[1]<=h))return false;
  if(new Set(poly.map(p=>p.join(","))).size!==poly.length)return false;
  const n=poly.length;
  let area=0;
  for(let i=0;i<n;i++){
    const a=poly[i],b=poly[(i+1)%n];
    area+=a[0]*b[1]-a[1]*b[0];
    for(let j=i+2;j<n;j++){
      if(i===0&&j===n-1)continue;
      if(touches(a,b,poly[j],poly[(j+1)%n]))return false;
    }
  }
  return Math.abs(area)>=4;
}
// Filling path uses pixel centers and a half-open scanline convention. Empty
// rasterized regions count as missing evidence, not an all-clear.
function raster(polygons,width,height){
  const result=new Uint8Array(width*height);
  for(const poly of polygons){
    const ymin=Math.min(...poly.map(p=>p[1])),ymax=Math.max(...poly.map(p=>p[1]));
    for(let iy=ymin;iy<ymax;iy++){
      const y=iy+.5, hits=[];
      for(let i=0;i<poly.length;i++){
        const [ax,ay]=poly[i],[bx,by]=poly[(i+1)%poly.length];
        if((ay<=y&&y<by)||(by<=y&&y<ay))hits.push(ax+(y-ay)*(bx-ax)/(by-ay));
      }
      hits.sort((a,b)=>a-b);
      for(let i=0;i+1<hits.length;i+=2){
        const from=Math.max(0,Math.ceil(hits[i]-.5)),to=Math.min(width,Math.ceil(hits[i+1]-.5));
        if(to>from)result.fill(1,iy*width+from,iy*width+to);
      }
    }
  }
  return result;
}
const validPolygons=(items,w,h)=>Array.isArray(items)&&items.length>=1&&items.length<=6&&items.every(p=>simple(p,w,h));
const digest=async bytes=>Array.from(new Uint8Array(await globalThis.crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");

// Review tools may discretize pixel edges differently. Take an inward
// editable margin and outward protection margin; do not widen the boundary.
function margin(mask,w,h,dilate){
  const horizontal=new Uint8Array(mask.length),output=new Uint8Array(mask.length);
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    let v=dilate?0:1;
    for(let k=-1;k<=1;k++){
      const p=x+k,value=(p<0||p>=w)?0:mask[y*w+p];
      v=dilate?(v|value):(v&value);
    }
    horizontal[y*w+x]=v;
  }
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    let v=dilate?0:1;
    for(let k=-1;k<=1;k++){
      const p=y+k,value=(p<0||p>=h)?0:horizontal[p*w+x];
      v=dilate?(v|value):(v&value);
    }
    output[y*w+x]=v;
  }
  horizontal.fill(0);
  return output;
}

/**
 * Private, in-process integration boundary. The host pins a reviewer's public
 * key and supplies the authoritative current-consent check. Neither is provided
 * by a file picker, by the segmentation model, or by a consumer of render().
 */
export function createReviewedAcquisition({reviewerId,reviewPublicKey,modelProviderId,consentActive,clock=Date.now}){
  if(typeof consentActive!=="function"||reviewPublicKey?.type!=="public"||
     reviewPublicKey.algorithm?.name!=="ECDSA"||reviewPublicKey.algorithm.namedCurve!=="P-256"||
     !reviewPublicKey.usages.includes("verify"))
    throw new TypeError("trusted review key and live consent verifier required");
  const engine=createIndependentLockHost({reviewerId,modelProviderId,clock});
  const used=new Map();
  const generations=new Map();
  const permits=new WeakMap();
  async function isActive(scope) {
    try{return (await consentActive(Object.freeze({...scope}),"HAIR_COLOR_PREVIEW"))===true;}catch{return false;}
  }
  async function acquire({scope,width,height,rgb,reviewBytes,signature}){
    if(!scopeOk(scope)||!frameOk(width,height)||!(rgb instanceof Uint8Array)||rgb.length!==3*width*height||
       !(reviewBytes instanceof Uint8Array)||reviewBytes.length<1||reviewBytes.length>MAX_REVIEW_BYTES||
       !(signature instanceof Uint8Array)||signature.length!==64)
      return fail("INVALID_REVIEW_REQUEST");
    const frame=rgb.slice(), payload=reviewBytes.slice(), sig=signature.slice(), current={...scope};
    const nowAtStart=clock();
    for(const [id,entry] of generations)if(entry.until<=nowAtStart)generations.delete(id);
    if(!generations.has(scope.sessionId)&&generations.size>=32){
      frame.fill(0);payload.fill(0);sig.fill(0);
      return fail("REVIEW_REPLAY_OR_CAPACITY");
    }
    if(!generations.has(scope.sessionId))generations.set(scope.sessionId,{until:0});
    const generation=generations.get(scope.sessionId);
    generation.until=nowAtStart+MAX_LEASE;
    let envelope,locked,boundedEnvelope,boundedLocked,records;
    try {
      const verified=await globalThis.crypto.subtle.verify({name:"ECDSA",hash:"SHA-256"},reviewPublicKey,sig,payload);
      if(!verified)return fail("REVIEW_SIGNATURE_INVALID");
      try{records=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(payload));}
      catch{return fail("REVIEW_RECORD_INVALID");}
      if(!exact(records,["contract","reviewer","review_id","scope","frame_sha256","width","height","expires_at","envelope","regions"])||
        records.contract!==REVIEW_CONTRACT||records.reviewer!==reviewerId||!textId(records.review_id)||
        !scopeOk(records.scope)||!sameScope(records.scope,current)||records.width!==width||records.height!==height||
        records.frame_sha256!==await digest(frame))return fail("REVIEW_FRAME_OR_SCOPE_MISMATCH");
      const now=clock();
      if(!isInt(records.expires_at)||records.expires_at<=now||records.expires_at-now>MAX_LEASE)return fail("REVIEW_EXPIRED_OR_UNBOUNDED");
      if(!validPolygons(records.envelope,width,height)||!exact(records.regions,LOCK_DOMAINS))return fail("REVIEW_GEOMETRY_INVALID");
      envelope=raster(records.envelope,width,height);
      locked=new Uint8Array(width*height);
      const review={};
      for(const key of LOCK_DOMAINS){
        const entry=records.regions[key];
        if(exact(entry,["status"])&&entry.status==="reviewed_not_visible"&&key!=="background"&&key!=="face"){
          review[key]=entry.status;
          continue;
        }
        if(!exact(entry,["status","polygons"])||entry.status!=="protected"||!validPolygons(entry.polygons,width,height))
          return fail("REVIEW_REGION_MISSING_OR_INVALID");
        const mask=raster(entry.polygons,width,height);
        if(!mask.includes(1)){mask.fill(0);return fail("REVIEW_GEOMETRY_INVALID");}
        for(let i=0;i<mask.length;i++)locked[i] ||= mask[i];
        mask.fill(0);
        review[key]=entry.status;
      }
      if(!(await isActive(current))||generations.get(current.sessionId)!==generation)return fail("CONSENT_OR_SESSION_INACTIVE");
      for(const [id,expiry] of used)if(expiry<=clock())used.delete(id);
      if(used.has(records.review_id)||used.size>=256)return fail("REVIEW_REPLAY_OR_CAPACITY");
      const ttl=records.expires_at-clock();
      if(ttl<=0)return fail("REVIEW_EXPIRED_OR_UNBOUNDED");
      used.set(records.review_id,records.expires_at);
      boundedEnvelope=margin(envelope,width,height,false);
      boundedLocked=margin(locked,width,height,true);
      const receipt=await engine.issue({scope:current,width,height,rgb:frame,
        envelope:boundedEnvelope,locked:boundedLocked,review,ttlMs:ttl});
      if(!receipt||generations.get(current.sessionId)!==generation)return fail("INDEPENDENT_LOCK_UNAVAILABLE");
      permits.set(receipt,{sessionId:current.sessionId,generation,expiresAt:records.expires_at});
      return {status:"REVIEW_BOUND",receipt,pixels:null,customer_release_authorized:false};
    } finally { for(const bytes of [frame,payload,sig,envelope,locked,boundedEnvelope,boundedLocked])bytes?.fill(0); }
  }
  function revokeSession(sessionId){
    generations.delete(sessionId);
    engine.revokeSession(sessionId);
  }
  async function render(request){
    if(!scopeOk(request?.scope))return fail("CONSENT_OR_SESSION_INACTIVE");
    const scope={...request.scope}, bound=permits.get(request.receipt);
    if(!bound||bound.sessionId!==scope.sessionId||bound.expiresAt<=clock()||
       bound.generation!==generations.get(scope.sessionId))return fail("INDEPENDENT_LOCK_UNAVAILABLE");
    if(!(await isActive(scope))){revokeSession(scope.sessionId);return fail("CONSENT_OR_SESSION_INACTIVE");}
    const result=await engine.render({...request,scope});
    if(!result.pixels)return result;
    if(!(await isActive(scope))||bound.expiresAt<=clock()||bound.generation!==generations.get(scope.sessionId)){
      result.pixels.fill(0);return fail("CONSENT_OR_SESSION_INACTIVE");
    }
    return result;
  }
  return Object.freeze({acquire,render,revokeSession});
}
