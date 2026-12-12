/** Offline ash acceptance guard. No pixel or label data is written to disk.
 * A proxy for known bad defects, not proof of natural appearance. */
export const LABEL=Object.freeze({BLANK:0,HAIR:1,SKIN:2,UNKNOWN:3,OUTSIDE:4,STRAND:5,MIXED_KNOWN:6,NOT_SCORED:7});
const px=(r,i)=>[r[4*i],r[4*i+1],r[4*i+2]];
const L=(v)=>v[0]*.2126+v[1]*.7152+v[2]*.0722;
const diff=(a,b)=>a.map((x,i)=>x-b[i]);
const norm=a=>Math.hypot(...a);
const warm=(r)=>r[0]-r[1]>=14&&r[0]-r[2]>=26;
const chroma=(r)=>[(r[0]-r[1])/Math.max(24,L(r)),(r[1]-r[2])/Math.max(24,L(r))];
const ash=[.065,.064]; // Code-space chroma fixture for muted brown; not a customer swatch.
function direction(a,b){
 const start=diff(ash,chroma(a)),real=diff(chroma(b),chroma(a)),m=norm(start);
 if(m<.045)return {eligible:false,toward:false,wrong:norm(diff(ash,chroma(b)))>m+.035};
 const progress=start[0]*real[0]+start[1]*real[1];
 const gain=m-norm(diff(ash,chroma(b)));
 const toward=progress>=m*m*.12&&gain>=Math.max(.012,.10*m);
 return {eligible:true,toward,wrong:progress<-m*m*.04||gain<-.035};
}
const byteDelta=(a,b)=>Math.max(...diff(a,b).map(Math.abs));
const linear=Float64Array.from({length:256},(_,i)=>{
 const v=i/255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;
});

export function scoreVisual(s){
 const {width:w,height:h,before,after,reference,knownMix}=s;
 if(!Number.isSafeInteger(w)||!Number.isSafeInteger(h)||w<1||h<1||w*h>2e6||
    !(reference instanceof Uint8Array)||reference.length!==w*h||
    ![before,after].every(a=>(a instanceof Uint8Array||a instanceof Uint8ClampedArray)&&a.length===4*w*h))
  throw Error('VISUAL_GEOMETRY_MISMATCH');
 const n={skin:0,skinChanged:0,unknown:0,unknownWrites:0,alphaChanged:0,hair:0,eligibleHair:0,toward:0,
  strand:0,eligibleStrand:0,strandToward:0,wrongDirection:0,warmResidual:0,introducedWarm:0,
  texturePairs:0,textureLost:0,mixed:0,mixedWrong:0};
 const hair=(x)=>x===LABEL.HAIR||x===LABEL.STRAND;
 for(let i=0;i<reference.length;i++){
  const k=reference[i],a=px(before,i),b=px(after,i),d=byteDelta(a,b);
  if(k===LABEL.NOT_SCORED)continue;
  if(k>LABEL.MIXED_KNOWN)throw Error('UNRECOGNIZED_REFERENCE');
  if(before[4*i+3]!==255||after[4*i+3]!==255)n.alphaChanged++;
  if(k===LABEL.SKIN){n.skin++;if(d)n.skinChanged++;}
  else if(k===LABEL.BLANK||k===LABEL.UNKNOWN||k===LABEL.OUTSIDE){
   n.unknown++;if(d)n.unknownWrites++;
  }else if(hair(k)){
   n.hair++;
   if(warm(b)){if(warm(a))n.warmResidual++;else n.introducedWarm++;}
   const q=direction(a,b);
   if(q.eligible){n.eligibleHair++;if(q.toward&&d>=3)n.toward++;}
   if(q.wrong)n.wrongDirection++;
   if(k===LABEL.STRAND){
    n.strand++;
    if(q.eligible){n.eligibleStrand++;if(q.toward&&d>=3)n.strandToward++;}
   }
   // Count only visible same-class edges; do not score intentional hair/skin contrast as hair texture.
   for(const j of [i%w?i-1:-1,i>=w?i-w:-1]){
    if(j<0||reference[j]!==k)continue;
    const old=L(a)-L(px(before,j)),next=L(b)-L(px(after,j));
    if(Math.abs(old)<5)continue;
    n.texturePairs++;
    if(next*old<=0||Math.abs(next)<.65*Math.abs(old)-.8)n.textureLost++;
   }
  }else if(k===LABEL.MIXED_KNOWN){
   const m=knownMix?.[i];
   if(!m||!Number.isFinite(m.alpha)||m.alpha<=0||m.alpha>=1||
      ![m.foreground,m.target,m.background].every(v=>Array.isArray(v)&&v.length===3&&v.every(x=>Number.isInteger(x)&&x>=0&&x<=255)))
    throw Error('KNOWN_LAYER_REFERENCE_REQUIRED');
   n.mixed++;
   const residual=(p,F)=>Math.max(...p.map((v,j)=>Math.abs(linear[v]-(m.alpha*linear[F[j]]+(1-m.alpha)*linear[m.background[j]]))));
   // Require both source and destination to agree with known independent layers.
   if(residual(a,m.foreground)>.013||residual(b,m.target)>.013)n.mixedWrong++;
  }
 }
 return Object.freeze(n);
}
export function visualReasons(n){
 const reasons=[];
 if(!n.skin||!n.eligibleStrand||!n.texturePairs)reasons.push('INSUFFICIENT_VISUAL_REFERENCE');
 if(n.skinChanged||n.alphaChanged)reasons.push('PROTECTED_PIXELS_CHANGED');
 if(n.unknownWrites)reasons.push('UNRESOLVED_REGION_WRITTEN');
 if(n.strandToward*100<n.eligibleStrand*85)reasons.push('DIRECTIONAL_STRAND_COVERAGE_BELOW_85');
 if(n.wrongDirection)reasons.push('TONE_MOVED_AWAY_FROM_ASH');
 if(n.introducedWarm)reasons.push('NEW_WARM_PATCHES');
 if(n.warmResidual)reasons.push('PERSISTENT_WARM_PATCHES');
 if(n.textureLost)reasons.push('LOCAL_TEXTURE_WAS_LOST');
 if(n.mixedWrong)reasons.push('MIXED_LAYER_RECOMPOSITE_WRONG');
 return Object.freeze(reasons);
}
