import {traceStrand} from './strand.mjs';
/* ABC-L07: only diagnostic analysis; customer output must be independently admitted.
 * This port separates confident whole-head geometry, dark strand opacity, and protected skin. */
const Q=new Float32Array(256);
for(let i=0;i<256;i++){const x=i/255;Q[i]=x<=.04045?x/12.92:((x+.055)/1.055)**2.4;}
const W=[.2126,.7152,.0722];
const shades={
 'ash-brown':[[1.13,1.,.87],.79],'espresso':[[1.18,1.,.76],.62],
 'copper':[[1.49,1.,.66],.92],'plum':[[1.21,1.,1.12],.79],
};
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const ramp=(a,b,c)=>Math.min(1,Math.max(0,(a-b)/(c-b)));
const rgb=(p,i)=>[Q[p[4*i]],Q[p[4*i+1]],Q[p[4*i+2]]];
const byte=v=>Math.round(255*(v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055));
function near(mark,W,H,max){
 const k=W*H, at=new Int32Array(k).fill(-1),dist=new Uint8Array(k).fill(255),q=new Int32Array(k);
 let end=0;
 for(let i=0;i<k;i++)if(mark[i]){at[i]=i;dist[i]=0;q[end++]=i;}
 for(let j=0;j<end;j++){
  const i=q[j];if(dist[i]>=max)continue;
  const x=i%W,y=i/W|0;
  for(let dy=-1;dy<2;dy++)for(let dx=-1;dx<2;dx++){
   if(x+dx<0||x+dx>=W||y+dy<0||y+dy>=H)continue;
   const p=i+dx+W*dy;if(at[p]>=0)continue;
   at[p]=at[i];dist[p]=dist[i]+1;q[end++]=p;
  }
 }
 return {at,dist};
}
function neighborDensity(m,W,H){
 const arr=new Uint32Array((W+1)*(H+1)),M=W+1;
 for(let y=0;y<H;y++){let acc=0;for(let x=0;x<W;x++){acc+=m[y*W+x];arr[(y+1)*M+x+1]=arr[y*M+x+1]+acc;}}
 return (x,y,r)=>{
  const l=Math.max(0,x-r),u=Math.max(0,y-r),rr=Math.min(W,x+r+1),bb=Math.min(H,y+r+1);
  return (arr[bb*M+rr]-arr[u*M+rr]-arr[bb*M+l]+arr[u*M+l])/((rr-l)*(bb-u));
 };
}
function valid(a,n){
 return a instanceof Float32Array&&a.length===n&& !a.some(x=>!Number.isFinite(x)||x<0||x>1);
}
function boxAllowed(b,w,h){return b&&['x','y','width','height'].every(k=>Number.isInteger(b[k]))&&
 b.x>=0&&b.y>=0&&b.width>=40&&b.height>=40&&b.x+b.width<=w&&b.y+b.height<=h;}
export function buildMatte({rgba,width:w,height:h,hair,skin,other,face,strands=false}){
 const n=w*h;
 if(!Number.isInteger(w)||!Number.isInteger(h)||w<96||h<96||w>768||h>768||
   !(rgba instanceof Uint8ClampedArray)||rgba.length!==4*n||![hair,skin,other].every(v=>valid(v,n))||!boxAllowed(face,w,h))
   throw Error('INVALID_LIVE_MATTE_INPUT');
 const s=new Uint8Array(n),l=new Uint8Array(n),c=new Uint8Array(n),paint=new Uint8Array(n),a=new Float32Array(n),src=new Int32Array(n).fill(-1);
 const {x:x0,y:y0,width:fw,height:fh}=face;
 const min=Math.min(w,h);
 let nSkin=0,nCore=0,uncertain=0;
 const head=(x,y)=>x>=x0-.84*fw&&x<=x0+1.84*fw&&y>=y0-1.24*fh&&y<=y0+1.26*fh;
 for(let i=0;i<n;i++){
  if(rgba[4*i+3]!==255)throw Error('OPAQUE_INPUT_REQUIRED');
  const x=i%w,y=i/w|0;
  // Never broaden the hair mask through the lower central face, closed
  // semantics, neck, or high-confidence skin.
  const protectedCenter=(x>x0+.15*fw&&x<x0+.85*fw&&y>y0+.28*fh&&y<y0+1.12*fh);
  if(skin[i]>.76&&hair[i]<.25){s[i]=1;nSkin++;}
  if(s[i]||skin[i]>.69||protectedCenter||(other[i]>.78&&hair[i]<.52)){l[i]=1;continue;}
  if(head(x,y)&&(!strands||y<=y0+.66*fh)&&hair[i]>=.68&&skin[i]<.22&&other[i]<.48){c[i]=1;nCore++;}
 }
 if(strands){
  // Start only from hair anchored at the crown/temples; allow connected
  // high-confidence lengths below the face, not detached clothes or objects.
  const queue=new Int32Array(n);let tail=0;
  for(let i=0;i<n;i++)if(c[i])queue[tail++]=i;
  for(let j=0;j<tail;j++){
   const i=queue[j],x=i%w,y=i/w|0;
   for(const [dx,dy] of [[1,0],[-1,0],[0,-1],[0,1]]){
    const xx=x+dx,yy=y+dy,q=yy*w+xx;
    if(xx<0||xx>=w||yy<y0||yy>=h||c[q]||l[q]||hair[q]<.74||skin[q]>.16||other[q]>.28)continue;
    c[q]=1;queue[tail++]=q;nCore++;
   }
  }
 }
 if(nSkin<100||nCore<150) throw Error('UNRESOLVED_HAIR_OR_SKIN');
 const nearC=near(c,w,h,Math.round(Math.min(.125*min,56)));
 const nearS=near(s,w,h,Math.round(Math.min(.075*min,36)));
 // The low-resolution model should not decide whether two neighboring
 // samples are individual skin pixels. This permissive flank mask is used
 // only for reference colors; the stricter lock still controls all writes.
 const flanks=strands?new Uint8Array(n):null;
 if(flanks)for(let i=0;i<n;i++)if(s[i]||(skin[i]>=.29&&other[i]<.5&&!c[i]))flanks[i]=1;
 const density=neighborDensity(c,w,h);
 let recoveredCrown=0,matteBoundary=0;
 for(let i=0;i<n;i++){
  if(l[i])continue;
  if(c[i]){a[i]=1;src[i]=i;continue;}
  if(nearC.at[i]<0)continue;
  const x=i%w,y=i/w|0;
  if(!head(x,y))continue;
  // Fill only a surrounded internal gap within the head and outside the
  // skin-contact belt. No threshold-based dilation into the forehead.
  if((nearS.dist[i]===255||nearS.dist[i]>Math.min(14,min*.034))&&
     skin[i]<.20 && hair[i]>.28 && other[i]<.59 && density(x,y,10)>.58){
    a[i]=.975;src[i]=i;recoveredCrown++;continue;
  }
  if(nearS.at[i]<0||other[i]>.66||hair[i]<.105)continue;
  if(strands){
   const alpha=traceStrand({rgba,width:w,height:h},i,flanks,c,nearC.at[i],nearS.at[i]);
   if(alpha===null){uncertain++;continue;}
   a[i]=alpha;src[i]=nearC.at[i];matteBoundary++;continue;
  }
  const F=rgb(rgba,nearC.at[i]);const B=rgb(rgba,nearS.at[i]);const X=rgb(rgba,i);
  const V=F.map((v,j)=>v-B[j]),step=X.map((v,j)=>v-B[j]);
  const d=dot(V,V);
  if(d<.018){uncertain++;continue;}
  const t=dot(step,V)/d;
  const diff=step.map((v,j)=>v-t*V[j]); const err=Math.hypot(...diff);
  const yB=dot(B,W),yX=dot(X,W);
  // A mixed-edge alpha is a physical estimate, not a paint opacity derived
  // directly from a classifier. Retain ambiguity rather than changing skin.
  if(t<.16||t>1.12||err>.065||Math.abs(yX-yB)<.021){uncertain++;continue;}
  a[i]=Math.min(.92,t)*ramp(.071-err,0,.042);
  if(a[i]>.13){src[i]=nearC.at[i];matteBoundary++;}else a[i]=0;
 }
 return {alpha:a,lock:l,foreground:src,corePixels:nCore,uncertainPixels:uncertain,recoveredCrown,matteBoundary};
}

function tone(F,pal){
 const [ratio,exposure]=shades[pal],y=dot(F,W),t=y*(exposure+(1-exposure)*ramp(y,.30,.95));
 const norm=dot(ratio,W),sat=1-.75*ramp(y,.23,.84),max=.021+.085*y;
 const residual=F.map(x=>Math.min(max,Math.max(-max,x-y))),ry=dot(residual,W);
 return ratio.map((r,j)=>Math.min(1,Math.max(0,t*(1+sat*(r/norm-1))+.12*(residual[j]-ry))));
}
export function renderDiagnostic(rgba,m,palette='ash-brown'){
 if(!Object.hasOwn(shades,palette))throw Error('PALETTE_UNSUPPORTED');
 const out=new Uint8ClampedArray(rgba);
 let changed=0,protectedWrites=0;
 for(let i=0;i<m.alpha.length;i++){
  const a=m.alpha[i];
  if(m.lock[i]&&a!==0)throw Error('PROTECTED_PIXEL_IN_MATTE');
  if(a<=0||m.foreground[i]<0)continue;
  const source=rgb(rgba,i),F=rgb(rgba,m.foreground[i]),T=tone(F,palette);
  const diff=T.map((t,j)=>a*(t-F[j]));
  let safe=1;
  for(let j=0;j<3;j++){
   if(diff[j]>0)safe=Math.min(safe,(1-source[j])/diff[j]);
   if(diff[j]<0)safe=Math.min(safe,source[j]/-diff[j]);
  }
  for(let j=0;j<3;j++)out[4*i+j]=byte(source[j]+safe*diff[j]);
  if(out[4*i]!==rgba[4*i]||out[4*i+1]!==rgba[4*i+1]||out[4*i+2]!==rgba[4*i+2])changed++;
 }
 for(let i=0;i<m.alpha.length;i++)if(m.lock[i]||m.alpha[i]===0)
  for(let j=0;j<4;j++)if(out[4*i+j]!==rgba[4*i+j])protectedWrites++;
 if(protectedWrites){out.fill(0);throw Error('PROTECTED_RENDER_WRITE');}
 return {pixels:out,changedPixels:changed,protectedWrites};
}
export function disposeMatte(m){
 if(!m)return;
 for(const k of ['alpha','lock','foreground'])m[k]?.fill?.(0);
}
