import {auditOutput} from "../live_device/engine.mjs";

/** Whole-hair bounded recolor. Inputs are normalized engine buffers, not uploads. */
export const ASH_CONTRACT = "abc.hair-ash.canonical-rgb.v1";
const MAX_PIXELS = 1024 * 1024;
const MIN_CONFIDENCE = 224;
const SEAM_LIMIT = 10;
const LUMA_LIMIT = 1;
const GUARD_DISTANCE = 6;
const reject = (reason, qa = null) =>
  ({status:"UNAVAILABLE", reason, pixels:null, qa, customer_release_authorized:false});
const bytes = (value, size) => value instanceof Uint8Array && value.byteLength === size;
const luma = (r,g,b) => (30*r+59*g+11*b)/100;
const warmth = (r,g,b) => (r+g)/2-b;
const smoothstep = x => x*x*(3-2*x);

// Manhattan distance from a disallowed pixel. Padding starts at distance zero,
// so neither an image edge nor a protected region can acquire a hard color edge.
function distances(editable, width, height) {
  const distance = new Uint8Array(editable.length);
  distance.fill(GUARD_DISTANCE+1);
  for(let y=0;y<height;y++) for(let x=0;x<width;x++){
    const i=y*width+x;
    if(!editable[i]) distance[i]=0;
    else distance[i] = Math.min(distance[i], x ? distance[i-1]+1 : 1, y ? distance[i-width]+1 : 1);
  }
  for(let y=height-1;y>=0;y--) for(let x=width-1;x>=0;x--){
    const i=y*width+x;
    distance[i]=Math.min(distance[i],x+1<width ? distance[i+1]+1 : 1,y+1<height ? distance[i+width]+1 : 1);
  }
  return distance;
}

function composeAsh(rgb, opacity, distance, adaptive=false, favorFineEdge=false) {
  const output = new Uint8Array(rgb);
  for(let i=0;i<opacity.length;i++){
    if(!distance[i]) continue;
    const coverage=opacity[i]/255;
    const t=Math.min(1,distance[i]/(adaptive?4:GUARD_DISTANCE));
    let edge=smoothstep(t);
    // Ordinary feathering can exhaust the useful effect in narrow, confidently
    // matted strands. Recover a fraction of that attenuation inside the mask
    // only. A genuinely mixed pixel retains the original falloff.
    if(favorFineEdge && t<1 && coverage>.625) {
      edge+=smoothstep(Math.min(1,(coverage-.625)/.375))*.80*(Math.max(Math.sqrt(t),edge)-edge);
    }
    const a=Math.min(adaptive?Math.pow(coverage,.75):coverage,edge);
    const p=3*i,r=rgb[p],g=rgb[p+1],b=rgb[p+2];
    const y=luma(r,g,b)/255;
    // Neutralize existing warm chroma without painting neutral highlights blue.
    // The dark-weight term retains depth and is based on the pixel, not its location.
    const warm=warmth(r,g,b);
    const residualTarget=9+7*Math.sqrt(y);
    const strength=adaptive
      ? Math.min(31,0.84*Math.max(0,warm-residualTarget))*(0.80+0.20*Math.sqrt(y))*a
      : Math.min(26,0.64*Math.max(0,warm-5))*(0.74+0.26*Math.sqrt(y))*a;
    const liftBlue=Math.min(strength,Math.max(0,g-b));
    const dropRed=Math.min(0.48*strength,Math.max(0,r-g));
    const newRed=r-dropRed;
    const newGreen=Math.min(newRed,g+(30*dropRed-11*liftBlue)/59);
    if(strength<=0 || r<g || g<b) continue;
    output[p]=Math.round(newRed);
    output[p+1]=Math.round(newGreen);
    output[p+2]=Math.round(b+liftBlue);
  }
  return output;
}

// Constrain additional chroma reduction along locally similar source edges.
// The accepted baseline is feasible everywhere; no lock or envelope is widened.
function refineWithinBudget(source,baseline,target,editable,w,h){
  const n=editable.length, old=new Float32Array(n), cap=new Float32Array(n), want=new Float32Array(n);
  for(let i=0;i<n;i++){
    const p=i*3, sourceChroma=source[p]-source[p+2];
    old[i]=sourceChroma-(baseline[p]-baseline[p+2]);
    want[i]=sourceChroma-(target[p]-target[p+2]);
    cap[i]=Math.max(old[i],want[i]);
  }
  const edge=(i,j)=>{
    if(!editable[i]&&!editable[j])return;
    const a=i*3,b=j*3;
    if(Math.abs(source[a]-source[b])+Math.abs(source[a+1]-source[b+1])+Math.abs(source[a+2]-source[b+2])>21)return;
    // Leave quantization headroom whenever the baseline already leaves room.
    const bound=Math.max(8,Math.abs(old[i]-old[j]));
    cap[i]=Math.max(old[i],Math.min(cap[i],cap[j]+bound));
    cap[j]=Math.max(old[j],Math.min(cap[j],cap[i]+bound));
  };
  for(let round=0;round<4;round++){
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const p=y*w+x;if(x+1<w)edge(p,p+1);if(y+1<h)edge(p,p+w);
    }
    for(let y=h-1;y>=0;y--)for(let x=w-1;x>=0;x--){
      const p=y*w+x;if(x>0)edge(p,p-1);if(y>0)edge(p,p-w);
    }
  }
  for(let i=0;i<n;i++){
    const p=i*3;
    const alpha=want[i]>old[i]?Math.min(1,(cap[i]-old[i])/(want[i]-old[i])):0;
    for(let c=0;c<3;c++)target[p+c]=Math.round(baseline[p+c]+alpha*(target[p+c]-baseline[p+c]));
  }
  old.fill(0);want.fill(0);cap.fill(0);
}

// Independent evaluation of the composed bytes, not the proposed color values.
// Test all pairs incl. image limits; preserve original edges and count new seams.
function verify(source, output, editable, locked, width, height) {
  const isolation=auditOutput(source,output,editable,locked);
  let seamPairs=0,maxAddedSeam=0,maxLumaDrift=0,changedWarmth=0;
  const shift=new Float32Array(editable.length);
  for(let i=0;i<editable.length;i++){
    const p=3*i;
    const dr=output[p]-source[p],dg=output[p+1]-source[p+1],db=output[p+2]-source[p+2];
    maxLumaDrift=Math.max(maxLumaDrift,Math.abs(luma(dr,dg,db)));
    shift[i]=-warmth(dr,dg,db);
    if(shift[i]>=3) changedWarmth++;
  }
  for(let y=0;y<height;y++) for(let x=0;x<width;x++){
    const i=y*width+x;
    const compare=n=>{
      if(!shift[i]&&!shift[n]) return;
      const p=3*i,q=3*n;
      const was=Math.abs(source[p]-source[q])+Math.abs(source[p+1]-source[q+1])+Math.abs(source[p+2]-source[q+2]);
      if(was>21) return;
      seamPairs++;
      maxAddedSeam=Math.max(maxAddedSeam,Math.abs(shift[i]-shift[n]));
    };
    if(x+1<width) compare(i+1);
    if(y+1<height) compare(i+width);
  }
  shift.fill(0);
  return {isolation, seam_pairs:seamPairs,max_added_seam:maxAddedSeam,
    max_luma_drift:Number(maxLumaDrift.toFixed(2)),changed_warmth:changedWarmth,
    passed:isolation.passed && maxLumaDrift<=LUMA_LIMIT && seamPairs>=16 && maxAddedSeam<=SEAM_LIMIT};
}

// A second pass proposes corrections only in the transition band of the
// qualified matte. Its scratch buffer never changes editable membership.
function refineTransitionBand(rgb, output, opacity, distance, editable, locked, width, height) {
  const target=composeAsh(rgb,opacity,distance,true,true);
  const candidate=new Uint8Array(output);
  const shift=(buffer,p)=>warmth(rgb[p],rgb[p+1],rgb[p+2])-
    warmth(buffer[p],buffer[p+1],buffer[p+2]);
  let changed=false;
  try {
    for(let i=0;i<editable.length;i++){
      if(distance[i]<1||distance[i]>GUARD_DISTANCE||opacity[i]<=96)continue;
      const p=3*i;
      const previous=shift(candidate,p), desired=shift(target,p);
      if(desired-previous<1)continue;
      // Same source similarity rule as byte-level verification. A pixel only
      // moves toward cooler chroma and respects already committed neighbors.
      let ceiling=Infinity;
      const bound=j=>{
        const q=3*j;
        if(Math.abs(rgb[p]-rgb[q])+Math.abs(rgb[p+1]-rgb[q+1])+
            Math.abs(rgb[p+2]-rgb[q+2])<=21)
          ceiling=Math.min(ceiling,shift(candidate,q)+SEAM_LIMIT);
      };
      if(i%width)bound(i-1);
      if(i%width+1<width)bound(i+1);
      if(i>=width)bound(i-width);
      if(i+width<editable.length)bound(i+width);
      if(ceiling-previous<1)continue;
      // Check the rounded RGB, not the unquantized interpolation.
      for(let step=4;step>=1;step--){
        const blend=step/4;
        const r=Math.round(output[p]+blend*(target[p]-output[p]));
        const g=Math.round(output[p+1]+blend*(target[p+1]-output[p+1]));
        const b=Math.round(output[p+2]+blend*(target[p+2]-output[p+2]));
        const proposed=warmth(rgb[p]-r,rgb[p+1]-g,rgb[p+2]-b);
        if(proposed-previous<1||proposed>ceiling||
            Math.abs(luma(rgb[p]-r,rgb[p+1]-g,rgb[p+2]-b))>LUMA_LIMIT)continue;
        candidate[p]=r;candidate[p+1]=g;candidate[p+2]=b;
        changed=true;
        break;
      }
    }
    if(!changed)return null;
    const qa=verify(rgb,candidate,editable,locked,width,height);
    if(!qa.passed)return null;
    output.set(candidate);
    return qa;
  } finally {target.fill(0);candidate.fill(0);}
}

export function renderNaturalAsh(input) {
  if(input?.contract!==ASH_CONTRACT) return reject("UNSUPPORTED_CONTRACT");
  const {rgb,width,height,matte,support,locked,confidence}=input;
  if(!Number.isInteger(width)||!Number.isInteger(height)||width<32||height<32||
     width>2048||height>2048||width*height>MAX_PIXELS) return reject("INPUT_SIZE_UNSUPPORTED");
  const size=width*height;
  if(!bytes(rgb,size*3)||!bytes(matte,size)||!bytes(support,size)||
     !bytes(locked,size)||!bytes(confidence,size)) return reject("CANONICAL_BUFFERS_REQUIRED");

  let supported=0,hardLocks=0,proposed=0,uncertain=0;
  for(let i=0;i<size;i++){
    if(support[i]>1||locked[i]>1) return reject("REGION_FLAG_INVALID");
    if(support[i]) supported++;
    if(locked[i]) hardLocks++;
    if(!matte[i]) continue;
    // Stop the entire result instead of silently clipping an upstream mask error.
    if(locked[i]||!support[i]) return reject("MATTE_REGION_CONFLICT");
    if(matte[i]>=96) {
      proposed++;
      if(confidence[i]<MIN_CONFIDENCE) uncertain++;
    }
  }
  if(!hardLocks||supported>Math.floor(size*0.7)||proposed<96) return reject("REGION_NOT_QUALIFIED");
  if(uncertain>0.02*proposed) return reject("BOUNDARY_CONFIDENCE_INSUFFICIENT");

  const editable=new Uint8Array(size),opacity=new Uint8Array(size);
  for(let i=0;i<size;i++) if(confidence[i]>=MIN_CONFIDENCE && matte[i]) {
    editable[i]=1;
    opacity[i]=matte[i];
  }
  const distance=distances(editable,width,height);
  let output;
  try {
    if(!distance.includes(GUARD_DISTANCE+1)) return reject("INSUFFICIENT_REGION_CORE");
    output=composeAsh(rgb,opacity,distance);
    const baseline=verify(rgb,output,editable,locked,width,height);
    if(baseline.changed_warmth<40) return reject("INSUFFICIENT_VISIBLE_EFFECT",baseline);
    if(!baseline.passed) return reject("INDEPENDENT_PIXEL_QA_FAILED",baseline);
    const target=composeAsh(rgb,opacity,distance,true);
    let qa=baseline,adopted=false;
    try{
      refineWithinBudget(rgb,output,target,editable,width,height);
      // Candidate must independently pass every original gate after rounding.
      const refined=verify(rgb,target,editable,locked,width,height);
      if(refined.passed&&target.some((value,i)=>value!==output[i])){
        output.set(target);qa=refined;
        adopted=true;
      }
    }finally{target.fill(0);}
    const edgeQA=refineTransitionBand(rgb,output,opacity,distance,editable,locked,width,height);
    if(edgeQA)qa=edgeQA;
    const pixels=output; output=null;
    return {status:"REVIEW_ONLY",reason:"BOUNDED_ASH_COMPOSITE",pixels,qa:{...qa,adaptive_profile_adopted:adopted,fine_edge_adopted:edgeQA!==null},
      customer_release_authorized:false};
  } finally {
    distance.fill(0); editable.fill(0); opacity.fill(0); output?.fill(0);
  }
}
