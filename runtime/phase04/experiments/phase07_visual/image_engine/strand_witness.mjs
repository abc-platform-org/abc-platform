/**
 * Synthetic laboratory reference: black/white compositing plates have the same
 * precise geometry and foreground. NOT a classifier or a production unlock.
 */
export const STRAND_WITNESS = "abc.l07.synthetic-paired-layer.v1";
export const PIXEL = Object.freeze({LOCKED:0, OPAQUE_HAIR:1, MIXED:2, BACKDROP:3, DISPUTED:4});

const plane = (value,n) => value instanceof Uint8Array && value.length === n;
const reject = reason => ({status:"WITHHELD",reason,labels:null,customer_release_authorized:false});

export function classifySyntheticPlates({contract,width,height,darkPlate,lightPlate,hardLock,reviewedRegion}={}) {
  if(contract!==STRAND_WITNESS)return reject("SYNTHETIC_CONTRACT_REQUIRED");
  if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||
      width>2048||height>2048||width*height>1024*1024)return reject("INVALID_FRAME_SIZE");
  const n=width*height;
  if(!plane(darkPlate,n*3)||!plane(lightPlate,n*3)||!plane(hardLock,n)||!plane(reviewedRegion,n)||
      hardLock.some(x=>x>1)||reviewedRegion.some(x=>x>1))return reject("INVALID_CANONICAL_PLANES");

  const labels = new Uint8Array(n);
  const counts = {locked:0,opaque:0,mixed:0,backdrop:0,disputed:0};
  for(let i=0;i<n;i++){
    if(hardLock[i]||!reviewedRegion[i]){counts.locked++;continue;}
    const p=3*i,d=lightPlate[p]-darkPlate[p];
    // For these exact plates B_white - B_black is 255. The observed
    // channel delta is the transmitted background fraction in byte units.
    if(d<0||lightPlate[p+1]-darkPlate[p+1]!==d||lightPlate[p+2]-darkPlate[p+2]!==d||
        darkPlate[p]>255-d||darkPlate[p+1]>255-d||darkPlate[p+2]>255-d){
      labels[i]=PIXEL.DISPUTED;counts.disputed++;
    }else if(d===0){
      labels[i]=PIXEL.OPAQUE_HAIR;counts.opaque++;
    }else if(d===255){
      labels[i]=PIXEL.BACKDROP;counts.backdrop++;
    }else{
      labels[i]=PIXEL.MIXED;counts.mixed++;
    }
  }
  // Invalid paired evidence withholds the whole result, not just the disputed pixel.
  if(counts.disputed){labels.fill(0);return reject("INCONSISTENT_PLATES");}
  return {status:counts.opaque?"SYNTHETIC_REFERENCE_ONLY":"WITHHELD",labels,counts,
    customer_release_authorized:false};
}

/** Diagnose a proposed edit against ground truth kept outside the candidate. */
export function auditStrandEdits({original,candidate,alpha,hardLock,reviewedRegion}={}) {
  const n=alpha?.length;
  if(!Number.isInteger(n)||n<1||n>1024*1024||!plane(alpha,n)||!plane(original,n*3)||
      !plane(candidate,n*3)||!plane(hardLock,n)||!plane(reviewedRegion,n)||
      hardLock.some(x=>x>1)||reviewedRegion.some(x=>x>1))return reject("INVALID_AUDIT_PLANES");
  const counts={eligible:0,recolored:0,changedMixed:0,changedBackdrop:0,changedHardLock:0};
  for(let i=0;i<n;i++){
    const p=3*i;
    const edit=original[p]!==candidate[p]||original[p+1]!==candidate[p+1]||original[p+2]!==candidate[p+2];
    if(hardLock[i]||!reviewedRegion[i]){if(edit)counts.changedHardLock++;continue;}
    if(alpha[i]===255){counts.eligible++;if(edit)counts.recolored++;}
    else if(edit){if(alpha[i])counts.changedMixed++;else counts.changedBackdrop++;}
  }
  const clean=counts.changedMixed===0&&counts.changedBackdrop===0&&counts.changedHardLock===0;
  return {status:clean&&counts.eligible>0&&counts.recolored===counts.eligible?
    "SYNTHETIC_ISOLATION_PASS":"WITHHELD",counts,customer_release_authorized:false};
}
