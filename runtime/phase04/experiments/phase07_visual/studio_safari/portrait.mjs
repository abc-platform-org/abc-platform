import {checkLightAshCoverage} from "./light-ash-qc.mjs";
import {checkAddedSeams} from "./visual-guard.mjs";
/** Fixed guide for one cryptographically bound fictional portrait, never an automatic segmenter. */
const PORTRAIT_DIMENSIONS={
  "ABC-L07-PORTRAIT-01":[512,340],
  "ABC-L07-PORTRAIT-LIGHT":[320,480],
  "ABC-L07-PORTRAIT-CURL":[320,480],
  "ABC-L07-PORTRAIT-FRINGE":[320,480]
};
// Tune chroma and lift separately. The cool look is neutral, not a blue overlay.
const PORTRAIT_COLORS={
  COPPER:{chroma:0.80,tint:[22,3,-8],lift:6},
  ASH:{chroma:0.25,tint:[0,0,0],lift:5}
};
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
  // Only the enumerated synthetic presets are admitted; the caller separately pins file bytes.
  const dimensions = Object.hasOwn(PORTRAIT_DIMENSIONS,guidance?.portrait)
    ? PORTRAIT_DIMENSIONS[guidance.portrait] : null;
  if(!dimensions || width!==dimensions[0] || height!==dimensions[1] ||
     (width===320 && (guidance.size?.[0]!==width || guidance.size?.[1]!==height)) ||
     !(rgb instanceof Uint8Array) || rgb.length!==width*height*3 ||
     !Object.hasOwn(PORTRAIT_COLORS,variant)) return fail("PORTRAIT_FIXTURE_REQUIRED");
  const treatment = guidance.treatment;
  const treatmentByPortrait = {
    "ABC-L07-PORTRAIT-LIGHT":"light-ash-natural",
    "ABC-L07-PORTRAIT-FRINGE":"fringe-natural"
  };
  if(Object.hasOwn(treatmentByPortrait,guidance.portrait) && treatment!==treatmentByPortrait[guidance.portrait])
    return fail("REVIEWED_TREATMENT_REQUIRED");
  const lightAsh = treatment==="light-ash-natural" && variant==="ASH";
  let alpha,locked,editable,output;
  let passed=false;
  try {
    const size=width*height;
    alpha=unpackMask(lightAsh ? guidance.ash_alpha : guidance.alpha,size);
    locked=unpackMask(guidance.protected,size);
    editable=new Uint8Array(size);
    const coverage=alpha.reduce((sum,x)=>sum+(x>0),0);
    if(coverage<size/12 || coverage>size*(width===512?0.55:0.65) || !locked.includes(255)) return fail("INVALID_PORTRAIT_GUIDE");
    output=new Uint8Array(rgb);
    const selected=PORTRAIT_COLORS[variant];
    const profile=treatment==="fringe-natural"
      ? variant==="ASH" ? {chroma:0.61,tint:[0,0,0],lift:2}
                          : {chroma:0.86,tint:[15,3,-4],lift:4}
      : selected;
    for(let i=0;i<size;i++){
      if(!alpha[i])continue;
      if(locked[i])return fail("PORTRAIT_LOCK_CONFLICT");
      editable[i]=1;
      const at=i*3,y=Math.floor(i/width);
      const luminance=0.30*rgb[at]+0.59*rgb[at+1]+0.11*rgb[at+2];
      const unit=luminance/255;
      // Preserve source variation and keep the first part of the root softly shaded.
      const rise=Math.min(1,Math.max(0,(y-19)/111));
      const root=0.50+0.50*rise*rise*(3-2*rise);
      const coverage=alpha[i]/255;
      const mix=coverage*coverage*(3-2*coverage)*root*(0.62+0.38*Math.sqrt(unit));
      if(lightAsh) {
        // Reduce the yellow component without desaturating all strand contrast.
        // RGB offsets approximately conserve luma; scale by observed warm signal,
        // with a ceiling to avoid a band of silver on the brightest locks.
        const warm=Math.max(0,(rgb[at]+rgb[at+1])/2-rgb[at+2]-3);
        // The measured terminal locks have both lower matte weight and warmer
        // source color. Ease in a small correction only below the shaft;
        // zero opacity and all protected pixels remain hard limits.
        const tipProgress=Math.min(1,Math.max(0,(y-358)/30));
        const tip=tipProgress*tipProgress*(3-2*tipProgress);
        const selectedOpacity=coverage*coverage*(3-2*coverage);
        const tipOpacity=selectedOpacity+tip*0.65*selectedOpacity*(1-selectedOpacity);
        const warmExcess=Math.max(0,warm-41);
        const tipAllowance=tip*Math.min(4,0.45*warmExcess);
        const strength=Math.min(15+tipAllowance,warm*0.55)*tipOpacity*(0.28+0.72*root);
        const red=rgb[at],green=rgb[at+1],blue=rgb[at+2];
        const blueLift=Math.max(0,Math.min(strength,green-blue+0.5));
        const redDrop=Math.max(0,Math.min(0.52*strength,red-green-0.8));
        // Green absorbs the small luma correction. Bound it below red so
        // formerly warm blonde does not become violet or mint.
        const correctedGreen=green+(0.30*redDrop-0.11*blueLift)/0.59;
        const newRed=red-redDrop;
        const newGreen=Math.min(correctedGreen,Math.max(green,newRed));
        output[at]=Math.round(newRed);
        output[at+1]=Math.round(newGreen);
        output[at+2]=Math.round(Math.max(blue,Math.min(blue+blueLift,newGreen+0.5)));
        continue;
      }
      for(let c=0;c<3;c++){
        const original=rgb[at+c];
        const target=luminance+profile.chroma*(original-luminance)+profile.tint[c]+profile.lift;
        const v=Math.round(original+(target-original)*mix);
        output[at+c]=Math.min(255,Math.max(0,v));
      }
    }
    const report=audit(rgb,output,editable,locked);
    if(!report.passed)return fail("PORTRAIT_PIXEL_GUARD_FAILED");
    const visualRisk=treatment ? checkAddedSeams(rgb,output,alpha,width,height,variant==="ASH"?8:13) : null;
    if(visualRisk && !visualRisk.passed)return {...fail("VISIBLE_COLOR_SEAM_RISK"),visualRisk};
    const tonalCoverage=lightAsh ? checkLightAshCoverage(rgb,output,width) : null;
    if(tonalCoverage && !tonalCoverage.passed)return {...fail("VISIBLE_COLOR_SEAM_RISK"),tonalCoverage};
    passed=true;
    return {status:"REVIEW_ONLY",reason:"PINNED_FICTIONAL_PORTRAIT",pixels:output,editable,audit:report,visualRisk,tonalCoverage,
            identity_verified:false,customer_release_authorized:false};
  } catch { return fail("PORTRAIT_GUIDE_MALFORMED"); }
  finally {
    alpha?.fill(0);locked?.fill(0);
    if(!passed){editable?.fill(0);output?.fill(0);}
  }
}
