/** Fixed guide for one cryptographically bound fictional portrait, never an automatic segmenter. */
const PORTRAIT_ID="ABC-L07-PORTRAIT-01";
const PORTRAIT_COLORS={COPPER:[44,10,-14],ASH:[-9,2,12]};
function unpackMask(text,size) {
  const data=atob(text);
  if(data.length%3!==0 || data.length>size*3) throw Error("invalid portrait mask encoding");
  const out=new Uint8Array(size);
  let offset=0;
  for(let i=0;i<data.length;i+=3){
    const length=data.charCodeAt(i)*256+data.charCodeAt(i+1);
    if(length<1 || offset+length>size) throw Error("invalid portrait mask run");
    out.fill(data.charCodeAt(i+2),offset,offset+length);
    offset+=length;
  }
  if(offset!==size) throw Error("portrait mask length mismatch");
  return out;
}

export function runReviewedPortrait({rgb,width,height,guidance,variant},audit) {
  const fail=reason=>({status:"UNAVAILABLE",reason,pixels:null,editable:null,customer_release_authorized:false});
  if(guidance?.portrait!==PORTRAIT_ID || width!==512 || height!==340 ||
     !(rgb instanceof Uint8Array) || rgb.length!==width*height*3 ||
     !Object.hasOwn(PORTRAIT_COLORS,variant)) return fail("PORTRAIT_FIXTURE_REQUIRED");
  let alpha,locked,editable,output;
  let passed=false;
  try {
    const size=width*height;
    alpha=unpackMask(guidance.alpha,size);
    locked=unpackMask(guidance.protected,size);
    editable=new Uint8Array(size);
    const coverage=alpha.reduce((sum,x)=>sum+(x>0),0);
    if(coverage<size/12 || coverage>size*0.55 || !locked.includes(255)) return fail("INVALID_PORTRAIT_GUIDE");
    output=new Uint8Array(rgb);
    const shift=PORTRAIT_COLORS[variant];
    for(let i=0;i<size;i++){
      if(!alpha[i])continue;
      if(locked[i])return fail("PORTRAIT_LOCK_CONFLICT");
      editable[i]=1;
      const at=i*3;
      const [r,g,b]=rgb.subarray(at,at+3);
      // Preserve strand contrast by blending channel offsets, not replacing luminance.
      const l=(0.30*r+0.59*g+0.11*b)/255;
      const strength=alpha[i]/255*(0.52+0.66*Math.sqrt(l))*(1-0.45*l*l);
      for(let c=0;c<3;c++){
        const v=Math.round(rgb[at+c]+shift[c]*strength);
        output[at+c]=Math.min(255,Math.max(0,v));
      }
    }
    const report=audit(rgb,output,editable,locked);
    if(!report.passed)return fail("PORTRAIT_PIXEL_GUARD_FAILED");
    passed=true;
    return {status:"REVIEW_ONLY",reason:"PINNED_FICTIONAL_PORTRAIT",pixels:output,editable,audit:report,
            identity_verified:false,customer_release_authorized:false};
  } catch { return fail("PORTRAIT_GUIDE_MALFORMED"); }
  finally {
    alpha?.fill(0);locked?.fill(0);
    if(!passed){editable?.fill(0);output?.fill(0);}
  }
}
