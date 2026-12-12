/** Exact-pixel consensus. A reviewer may label hair, exposed skin, ambiguous,
 * or outside scope; blank means not yet reviewed, never background. */
export const CLASSES=Object.freeze({blank:0,hair:1,skin:2,ambiguous:3,outside:4});
export const FORMAT='ABC-L07-BLIND-REVIEW-07';
const SHA=/^[a-f0-9]{64}$/;
const natural=n=>Number.isSafeInteger(n)&&n>=0;

export function checkedCase(c){
 if(!c||typeof c.id!=='string'||!/^B[0-9]{2}$/.test(c.id)||!SHA.test(c.photoSha256)||
   !natural(c.width)||!natural(c.height)||c.width<32||c.height<32||c.width*c.height>2_000_000||
   c.reviewUse!=='LICENSED_PUBLIC_EVALUATION_ONLY')throw Error('INVALID_FROZEN_CASE');
 const r=c.roi;
 if(!r||!['x','y','width','height'].every(k=>natural(r[k]))||r.width<16||r.height<16||
   r.x+r.width>c.width||r.y+r.height>c.height||r.width*r.height>200_000)
  throw Error('INVALID_FIXED_ROI');
 return c;
}

export function encodeRuns(values){
 if(!(values instanceof Uint8Array)||!values.length||values.length>200_000||
   values.some(v=>v>4))throw Error('INVALID_MASK');
 const out=[];
 for(let i=0;i<values.length;){
  const value=values[i];let j=i+1;
  while(j<values.length&&values[j]===value)j++;
  out.push([value,j-i]);i=j;
 }
 return out;
}

export function readRuns(runs,size){
 if(!Array.isArray(runs)||!natural(size)||size<1||size>200_000||runs.length>size)
  throw Error('INVALID_MASK_RLE');
 const out=new Uint8Array(size);let q=0,last=-1;
 for(const pair of runs){
  if(!Array.isArray(pair)||pair.length!==2)throw Error('INVALID_MASK_RLE');
  const [v,n]=pair;
  if(!natural(v)||v>4||!natural(n)||n<1||n>size-q||v===last)throw Error('INVALID_MASK_RLE');
  out.fill(v,q,q+n);q+=n;last=v;
 }
 if(q!==size)throw Error('INVALID_MASK_RLE');
 return out;
}

export function reviewKey(c){
 checkedCase(c);return JSON.stringify([FORMAT,c.id,c.photoSha256,c.width,c.height,c.roi.x,c.roi.y,c.roi.width,c.roi.height]);
}
export function verifyAnnotations(c,r){
 if(!r||r.caseKey!==reviewKey(c)||!SHA.test(r.challenge)||
    r.schema!==FORMAT||r.blindToModel!==true||r.workMode!=='ORIGINAL_ONLY')
  throw Error('REVIEW_NOT_BOUND');
 return readRuns(r.runs,c.roi.width*c.roi.height);
}

export function agreement(c,a,b){
 const left=verifyAnnotations(c,a),right=verifyAnnotations(c,b);
 if(a.challenge===b.challenge)throw Error('REUSED_INVITATION');
 const masks=new Uint8Array(left.length);
 const count={pixels:left.length,reviewedBoth:0,disputed:0,disputedHairSkin:0,
              skin:0,hair:0,ambiguous:0,outside:0,missing:0};
 for(let i=0;i<left.length;i++){
  const x=left[i],y=right[i];
  if(!x||!y){count.missing++;continue;}
  count.reviewedBoth++;
  if(x!==y){
   count.disputed++;if(x+y===3)count.disputedHairSkin++;
   masks[i]=3;count.ambiguous++;continue;
  }
  masks[i]=x;
  if(x===1)count.hair++;
  if(x===2)count.skin++;
  if(x===3)count.ambiguous++;
  if(x===4)count.outside++;
 }
 const reasons=[];
 if(count.reviewedBoth<.90*count.pixels)reasons.push('INCOMPLETE_INDEPENDENT_MARKS');
 if(count.hair<40||count.skin<200||count.hair+count.skin<.25*count.pixels)reasons.push('INSUFFICIENT_AGREED_CLASS_PIXELS');
 if(count.disputedHairSkin>.025*(count.hair+count.skin+count.disputedHairSkin))reasons.push('HAIR_SKIN_CONFLICT_NEEDS_ADJUDICATION');
 return {count,reasons,consensus:masks};
}
