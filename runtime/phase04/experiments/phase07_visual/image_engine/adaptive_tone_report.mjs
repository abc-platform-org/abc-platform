/** Numeric review only: use the pinned synthetic cohorts, not customer data. */
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {ASH_CONTRACT,renderNaturalAsh} from "./ash.mjs";

const data=JSON.parse(execFileSync("python",[fileURLToPath(new URL("portrait_benchmark.py",import.meta.url))],
  {encoding:"utf8",maxBuffer:12*1024*1024}));
const bytes=s=>new Uint8Array(Buffer.from(s,"base64"));
const warmth=(a,i)=>(a[3*i]+a[3*i+1])/2-a[3*i+2];
function sample(f,result,eligible){
  const values=[];
  for(let i=0;i<f.matte.length;i++)if(eligible(f.matte[i])&&warmth(f.rgb,i)>=32)
    values.push(warmth(result,i));
  values.sort((a,b)=>a-b);
  return {count:values.length,median:values[Math.floor(values.length*.5)]??null,
    p90:values[Math.floor(values.length*.9)]??null};
}
const rows=data.map(r=>{
  const f={contract:ASH_CONTRACT,width:r.width,height:r.height,rgb:bytes(r.rgb),
    matte:bytes(r.matte),support:bytes(r.support),locked:bytes(r.locked),
    confidence:new Uint8Array(r.width*r.height).fill(255)};
  const result=renderNaturalAsh(f);
  if(!result.pixels)throw Error("Unexpected withheld synthetic cohort: "+r.name+" "+result.reason);
  const values={fixture:r.name,edge:sample(f,result.pixels,n=>n>=64&&n<=210),
    dense:sample(f,result.pixels,n=>n>=230),qa:result.qa};
  result.pixels.fill(0);f.rgb.fill(0);
  return values;
});
console.log(JSON.stringify({scope:"PINNED_SYNTHETIC_REVIEW_ONLY",rows,
  full_visual_acceptance:false,real_media:false,release:false},null,2));
