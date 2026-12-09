/** Experimental single-frame contact segmentation. Two RGB-edge-connected
 * fields compete from eroded semantic seeds. No reference marks, palette
 * changes, learned per-photo thresholds, or second picture enter this code. */
const LIN=Float32Array.from({length:256},(_,i)=>{
 const p=i/255;return p<=.04045?p/12.92:((p+.055)/1.055)**2.4;
});
const cap=(x,a,b)=>Math.max(a,Math.min(x,b));
const side=[[-1,-1],[0,-1],[1,-1],[-1,0]];
const colorCost=(rgb,i,j)=>Math.hypot(rgb[4*i]-rgb[4*j],rgb[4*i+1]-rgb[4*j+1],rgb[4*i+2]-rgb[4*j+2]);
function seeds({rgba,width:w,height:h,hair,skin,other},base){
 const n=w*h,H=new Uint8Array(n),S=new Uint8Array(n);
 for(let y=1;y<h-1;y++)for(let x=1;x<w-1;x++){
  const i=y*w+x, adjacent=[i-1,i+1,i-w,i+w];
  // Only interior seed pixels: a single false confident pixel cannot
  // seed a false strand across the contact frontier.
  if(base.alpha[i]===1&&hair[i]>=.88&&skin[i]<=.085&&other[i]<.18&&
     adjacent.every(j=>hair[j]>=.75&&skin[j]<.18)&&
     adjacent.every(j=>colorCost(rgba,i,j)<=38))H[i]=1;
  if(skin[i]>=.84&&hair[i]<=.15&&other[i]<.2&&
     adjacent.every(j=>skin[j]>=.73&&hair[j]<=.24))S[i]=1;
 }
 return {H,S};
}
export function field(rgba,w,h,seed,domain,max){
 const d=new Float32Array(w*h).fill(max),at=new Int32Array(w*h).fill(-1);
 for(let i=0;i<d.length;i++)if(seed[i]&&domain[i]){d[i]=0;at[i]=i;}
 // Bounded chamfer sweeps with edge-aware costs; deterministic and does not
 // allocate a per-edge graph. Return nearest connected color exemplar, too.
 for(let sweep=0;sweep<6;sweep++){
  const step=sweep%2===0?1:-1;
  for(let k=0;k<d.length;k++){
   const i=step===1?k:d.length-1-k;
   if(!domain[i]||seed[i])continue;
   const x=i%w,y=i/w|0;
   for(const [dx,dy] of side){
    const xx=x+dx*step,yy=y+dy*step,j=yy*w+xx;
    if(xx<0||xx>=w||yy<0||yy>=h||at[j]<0)continue;
    const cost=d[j]+(dx&&dy?1.414:1)+.34*colorCost(rgba,i,j);
    if(cost<d[i]){d[i]=cost;at[i]=at[j];}
   }
  }
 }
 return {d,at};
}
function mix(rgba,i,h,s){
 let denom=0,numer=0,r=0,vs=[],xs=[];
 for(let j=0;j<3;j++){
  const b=LIN[rgba[s*4+j]],v=LIN[rgba[h*4+j]]-b,x=LIN[rgba[i*4+j]]-b;
  denom+=v*v;numer+=x*v;vs.push(v);xs.push(x);
 }
 if(denom<.018)return null;
 const a=numer/denom;
 for(let j=0;j<3;j++)r+=(xs[j]-a*vs[j])**2;
 if(r>.0020||a<=.12||a>=.94)return null;
 return a;
}
export function separateContact(frame,base,{restore=false}={}){
 const {rgba,width:w,height:h,hair,skin,other,face:b}=frame,n=w*h;
 const {H,S}=seeds(frame,base),domain=new Uint8Array(n),alpha=new Float32Array(base.alpha),
  foreground=new Int32Array(base.foreground),lock=new Uint8Array(base.lock);
 const inHead=(x,y)=>x>=b.x-.72*b.width&&x<=b.x+1.72*b.width&&y>=b.y-1.18*b.height&&y<=b.y+.66*b.height;
 for(let i=0;i<n;i++)if(inHead(i%w,i/w|0)&&other[i]<.84)domain[i]=1;
 const A=field(rgba,w,h,H,domain,78),B=field(rgba,w,h,S,domain,78);
 const r={skinSuppressed:0,mixedAdmitted:0,coreRestored:0};
 for(let i=0;i<n;i++){
  if(!domain[i]||lock[i])continue;
  const x=i%w,y=i/w|0,hd=A.d[i],sd=B.d[i],hf=A.at[i],sf=B.at[i];
  const nearContact=x>=b.x-.18*b.width&&x<=b.x+1.18*b.width&&y>=b.y-.48*b.height;
  if(nearContact&&alpha[i]>0&&sf>=0&&sd<.78*hd&&sd<=45&&colorCost(rgba,i,sf)<34){
   // Even an existing opaque candidate is suppressed when the source pixels
   // connect to skin across a weaker edge than to the nearest hair seed.
   alpha[i]=0;foreground[i]=-1;lock[i]=1;r.skinSuppressed++;continue;
  }
  if(!restore||alpha[i]>0||hf<0||other[i]>.52||hair[i]<.16)continue;
  if(sf>=0&&nearContact&&sd<58){
   if(hd>=sd*1.10||colorCost(rgba,hf,sf)<45||skin[i]>.52)continue;
   const a=mix(rgba,i,hf,sf);
   if(a!==null&&a>=.37){
    alpha[i]=Math.min(.88,a);foreground[i]=hf;r.mixedAdmitted++;
   }
   continue;
  }
  // Interior recovery only if core occurs in three cardinal directions
  // and no reliable near skin. Do not dilate into the background.
  if(y>b.y+.08*b.height||hd>49||hair[i]<.22||skin[i]>.19)continue;
  const span=cap(Math.round(b.width*.085),5,19);
  let enclosure=0;
  for(const [dx,dy] of [[1,0],[-1,0],[0,1],[0,-1]]){
   for(let t=1;t<=span;t++){
    const xx=x+dx*t,yy=y+dy*t,j=yy*w+xx;
    if(xx<0||xx>=w||yy<0||yy>=h||S[j]||other[j]>.63)break;
    if(H[j]){enclosure++;break;}
   }
  }
  if(enclosure>=3){alpha[i]=.97;foreground[i]=i;r.coreRestored++;}
 }
 // A newly locked skin reference must not tint any other mixed pixel.
 for(let i=0;i<n;i++)if(alpha[i]>0&&lock[foreground[i]]){
  alpha[i]=0;foreground[i]=-1;r.skinSuppressed++;
 }
 return {...base,alpha,foreground,lock,geodesic:r};
}
