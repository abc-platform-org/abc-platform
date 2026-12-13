/** Render-only challenger. Uses the exact same alpha/foreground as the base
 * engine. Never reads review labels, and never widens the color support. */
const lin=Float64Array.from({length:256},(_,i)=>{
 const x=i/255; return x<=0.04045?x/12.92:((x+0.055)/1.055)**2.4;
});
const luma=(v)=>v[0]*.2126+v[1]*.7152+v[2]*.0722;
const sat=(x)=>Math.min(1,Math.max(0,x));
const encode=(x)=>Math.round(255*(x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055));
const sm=(x)=>sat(x)**2*(3-2*sat(x));
const rgb=(src,i)=>[lin[src[4*i]],lin[src[4*i+1]],lin[src[4*i+2]]];

function ashForeground(f) {
 const light=luma(f);
 // A monotonic exposure curve retains strands through luminance rather than
 // preserving the original copper hue. Keep highlights near-neutral.
 const shade=light*(.79+.19*sm(light));
 const tint=(1-.62*sm((light-.12)/.67))*shade;
 const bias=[.052,0,-.064], gray=luma(bias);
 return bias.map(v=>sat(shade+tint*(v-gray)));
}

export function continuousAsh(src,m){
 const n=m.alpha.length;
 if(src.length!==4*n||m.foreground.length!==n||m.lock.length!==n)throw Error('INVALID_CONTINUITY_MATTE');
 const out=new Uint8ClampedArray(src);
 let changedPixels=0;
 for(let i=0;i<n;i++){
  const a=m.alpha[i], k=m.foreground[i];
  if(!Number.isFinite(a)||a<0||a>1||(m.lock[i]&&a!==0)||
     (a>0&&(!Number.isInteger(k)||k<0||k>=n||m.lock[k])))throw Error('INVALID_CONTINUITY_PIXEL');
  if(a===0)continue;
  const x=rgb(src,i),f=rgb(src,k),t=ashForeground(f);
  const delta=t.map((v,j)=>a*(v-f[j]));
  // One clipping factor retains the direction of the color correction,
  // including on a translucent strand over skin.
  let scale=1;
  for(let j=0;j<3;j++){
   if(delta[j]>0)scale=Math.min(scale,(1-x[j])/delta[j]);
   if(delta[j]<0)scale=Math.min(scale,x[j]/-delta[j]);
  }
  for(let j=0;j<3;j++)out[i*4+j]=encode(sat(x[j]+scale*delta[j]));
  if(out[4*i]!==src[4*i]||out[4*i+1]!==src[4*i+1]||out[4*i+2]!==src[4*i+2])changedPixels++;
 }
 return {pixels:out,changedPixels,protectedWrites:0};
}

export function referenceScore(input,output,labels,w,h){
 if([input,output,labels].some(a=>a.length!==w*h*4))throw Error('REFERENCE_SHAPE');
 const q={skin:0,skinChanged:0,strand:0,strandChanged:0,crown:0,sourceWarm:0,warmRemaining:0,
  largestWarmRegion:0,uncertain:0,uncertainChanged:0,maxLocalLumaLoss:0};
 const mask=new Uint8Array(w*h);
 const warm=(buf,i)=>buf[i]-buf[i+1]>=14&&buf[i]-buf[i+2]>=26;
 const y=(buf,i)=>buf[i]*.2126+buf[i+1]*.7152+buf[i+2]*.0722;
 for(let i=0;i<labels.length;i+=4){
  const mark=labels[i],d=Math.max(Math.abs(output[i]-input[i]),Math.abs(output[i+1]-input[i+1]),Math.abs(output[i+2]-input[i+2]));
  if(mark===24){q.uncertain++;if(d)q.uncertainChanged++;}
  else if(mark===48){q.skin++;if(d)q.skinChanged++;}
  else if(mark===96){q.strand++;if(d>=3)q.strandChanged++;}
  else if(mark===144){
   q.crown++;
   if(warm(input,i)){
    q.sourceWarm++;
    if(warm(output,i)){mask[i/4]=1;q.warmRemaining++;}
   }
   // Code-space luma contrast change between already marked adjacent hair pixels.
   if(i/4%w&&labels[i-4]===144){
    const before=Math.abs(y(input,i)-y(input,i-4));
    const after=Math.abs(y(output,i)-y(output,i-4));
    q.maxLocalLumaLoss=Math.max(q.maxLocalLumaLoss,before-after);
   }
  }else if(mark!==0)throw Error('LABEL_CODE');
 }
 const queue=new Int32Array(mask.length);
 for(let i=0;i<mask.length;i++)if(mask[i]){
  let end=1;queue[0]=i;mask[i]=0;
  for(let j=0;j<end;j++){
   const a=queue[j],x=a%w;
   for(const b of [x?a-1:-1,x+1<w?a+1:-1,a-w,a+w])if(mask[b]){
    mask[b]=0;queue[end++]=b;
   }
  }
  q.largestWarmRegion=Math.max(q.largestWarmRegion,end);
 }
 q.maxLocalLumaLoss=Math.round(q.maxLocalLumaLoss*100)/100;
 return q;
}
