/** Camera-frame color engine for arbitrary sRGB swatches. The detector does
 * not see the target. Keep all frame data local and dispose it with the session. */
const linear=Float32Array.from({length:256},(_,i)=>{
 const x=i/255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;
});
const W=[.2126,.7152,.0722];
const luma=(r,g,b)=>r*W[0]+g*W[1]+b*W[2];
const bound=(v,l,h)=>Math.max(l,Math.min(h,v));
const byte=v=>Math.round(255*(v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055));
const odds=v=>v/(1-v);
const rgb=(p,i)=>[linear[p[i*4]],linear[p[i*4+1]],linear[p[i*4+2]]];

export function parseTarget(value){
 if(typeof value!=='string'||!/^#[0-9a-f]{6}$/i.test(value))throw Error('INVALID_SRGB_TARGET');
 return [1,3,5].map(i=>parseInt(value.slice(i,i+2),16));
}
function colorAt(Y,T,L,anchor){
 // Monotonic tone curve transfers the pick at the diffuse hair median
 // without flattening the shape of shadows and highlights. Pure extremes
 // retain headroom; this is a preview, not a prediction of dye chemistry.
 const gain=odds(bound(L,.008,.965))/odds(anchor);
 const light=gain*Y/(1+(gain-1)*Y);
 const ratios=L>.0001?T.map(c=>c/L-1):[0,0,0];
 // Keep channel limits together; clipping colors independently shifts hue.
 const highlight=1-.68*bound((light-.68)/.30,0,1);
 let s=highlight;
 for(const v of ratios){
  const d=light*v;
  if(d>0)s=Math.min(s,(1-light)/d);
  if(d<0)s=Math.min(s,-light/d);
 }
 return ratios.map(v=>bound(light+light*v*s,0,1));
}

export function prepareColorFrame(rgba,matte){
 const {alpha,lock,foreground}=matte??{},n=alpha?.length;
 if(!(rgba instanceof Uint8ClampedArray)||!(alpha instanceof Float32Array)||!(lock instanceof Uint8Array)||
    !(foreground instanceof Int32Array)||rgba.length!==n*4||lock.length!==n||foreground.length!==n||!n)
  throw Error('INVALID_COLOR_FRAME');
 const write=[],weights=[],refs=[],hist=new Uint32Array(256);
 let anchored=0,mixedWithheld=0;
 for(let i=0;i<n;i++){
  const a=alpha[i],j=foreground[i];
  if(rgba[4*i+3]!==255||!Number.isFinite(a)||a<0||a>1||
    (lock[i]&&a!==0)||(a>0&&(j<0||j>=n||lock[j])))throw Error('COLOR_MASK_CONTRACT_FAILURE');
  if(a===0)continue;
  const X=rgb(rgba,i),F=rgb(rgba,j);
  // For a partial pixel, a foreground change can move only the hair
  // contribution. Do not guess a background when its implied RGB is invalid.
  // Reduce the contribution to a physically feasible bound for every channel.
  let usable=a;
  if(i!==j||a<.999){
   for(let c=0;c<3;c++){
    if(F[c]>0)usable=Math.min(usable,X[c]/F[c]);
    if(F[c]<1)usable=Math.min(usable,(1-X[c])/(1-F[c]));
   }
   if(usable<.08||usable<a*.6){mixedWithheld++;continue;}
  }
  write.push(i);weights.push(usable);refs.push(j);
  if(a>=.96&&i===j){
   const Y=luma(...X);
   hist[Math.round(255*Y)]++;anchored++;
  }
 }
 if(!anchored)throw Error('NO_DIFFUSE_HAIR_REFERENCE');
 let acc=0,idx=0;
 for(;idx<256;idx++){acc+=hist[idx];if(acc>=anchored/2)break;}
 const anchor=bound(idx/255,.009,.965);
 const source=new Uint8ClampedArray(rgba),
   positions=Int32Array.from(write),A=Float32Array.from(weights),F=Int32Array.from(refs);
 write.fill(0);weights.fill(0);refs.fill(0);hist.fill(0);
 let live=true;
 return Object.freeze({
  render(value){
   if(!live)throw Error('COLOR_FRAME_DISPOSED');
   const T=parseTarget(value).map(x=>linear[x]),Y=luma(...T),out=new Uint8ClampedArray(source);
   let changedPixels=0;
   for(let k=0;k<positions.length;k++){
    const i=positions[k],X=rgb(source,i),orig=rgb(source,F[k]);
    const t=colorAt(luma(...orig),T,Y,anchor);
    for(let j=0;j<3;j++)out[i*4+j]=byte(bound(X[j]+A[k]*(t[j]-orig[j]),0,1));
    if(out[4*i]!==source[4*i]||out[4*i+1]!==source[4*i+1]||out[4*i+2]!==source[4*i+2])changedPixels++;
   }
   return {pixels:out,changedPixels,mixedWithheld,eligiblePixels:positions.length};
  },
  dispose(){live=false;source.fill(0);positions.fill(0);A.fill(0);F.fill(0);}
 });
}
