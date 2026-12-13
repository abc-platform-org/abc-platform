/** Compare source-pixel appearance with per-photo exemplars, independent of
 * the model posterior at the suspect pixel. No labels or raw media persist. */
function integral(p,w,h){
 const stride=w+1,a=new Float64Array(stride*(h+1));
 for(let y=0;y<h;y++){
  let sum=0;
  for(let x=0;x<w;x++){sum+=p[y*w+x];a[(y+1)*stride+x+1]=a[y*stride+x+1]+sum;}
 }
 return (x,y,r)=>{
  const l=Math.max(x-r,0),t=Math.max(y-r,0),rr=Math.min(x+r+1,w),b=Math.min(y+r+1,h);
  return (a[b*stride+rr]-a[b*stride+l]-a[t*stride+rr]+a[t*stride+l])/((rr-l)*(b-t));
 };
}
function appearance(rgba,w,h){
 const n=w*h,l=new Float32Array(n),lc=new Float32Array(n),e=new Float32Array(n);
 for(let i=0;i<n;i++)l[i]=.2126*rgba[i*4]+.7152*rgba[i*4+1]+.0722*rgba[i*4+2];
 for(let y=1;y<h-1;y++)for(let x=1;x<w-1;x++){
  const i=y*w+x; e[i]=Math.hypot(l[i-1]-l[i+1],l[i-w]-l[i+w])*.5;
 }
 const ave=integral(l,w,h),energy=integral(e,w,h);
 for(let i=0;i<n;i++)lc[i]=l[i]-ave(i%w,i/w|0,4);
 return (i)=>{
  const R=rgba[4*i],G=rgba[4*i+1],B=rgba[4*i+2],k=R+G+B+42;
  return [l[i]/44,(R-G)*12/k,(G-B)*12/k,energy(i%w,i/w|0,3)/10,lc[i]/14];
 };
}
function diff(a,b){
 return (a[0]-b[0])**2+4*(a[1]-b[1])**2+4*(a[2]-b[2])**2+
   .95*(a[3]-b[3])**2+.7*(a[4]-b[4])**2;
}
function prototypes(frame,base,features){
 const {width:w,height:h,face:f,skin,hair,other}=frame;
 const anchors={skin:[],hair:[]},stride=Math.max(3,Math.floor(f.width/26));
 for(let y=stride;y<h-stride;y+=stride)for(let x=stride;x<w-stride;x+=stride){
  const i=y*w+x;
  if(x<f.x-f.width||x>f.x+2*f.width||y<f.y-1.1*f.height||y>f.y+.85*f.height)continue;
  const k=[i,i-2,i+2,i-2*w,i+2*w];
  if(other[i]>.23)continue;
  if(k.every(j=>skin[j]>=.88&&hair[j]<.12))anchors.skin.push({x,y,v:features(i)});
  if(k.every(j=>base.alpha[j]===1&&hair[j]>=.87&&skin[j]<.1))anchors.hair.push({x,y,v:features(i)});
 }
 return anchors;
}
function meanBest(x,y,v,points,radius,floor){
 const best=new Float64Array(4).fill(Infinity),sq=radius*radius;
 for(const p of points){
  const d=(x-p.x)**2+(y-p.y)**2;
  if(d>sq||d<floor)continue;
  const v2=diff(v,p.v)+.16*d/sq;
  for(let j=0;j<best.length;j++)if(v2<best[j]){
   for(let k=best.length-1;k>j;k--)best[k]=best[k-1];
   best[j]=v2;break;
  }
 }
 return (best[0]+best[1]+best[2]+best[3])/4;
}
export function inferAppearance(frame,base,{restore=false}={}){
 const {rgba,width:w,height:h,face:f,hair,skin,other}=frame,feature=appearance(rgba,w,h);
 const anchors=prototypes(frame,base,feature);
 const alpha=new Float32Array(base.alpha),lock=new Uint8Array(base.lock),foreground=new Int32Array(base.foreground);
 let removed=0,recovered=0;
 // Do not let classification borrow the pixel itself or its immediate
 // neighbors as an exemplar, even when the base was fully confident there.
 const radius=Math.max(26,f.width*(restore ? .78:.46)),floor=Math.max(5,f.width*.045)**2;
 const occupied=Uint8Array.from(base.alpha,a=>a>=.96?1:0),density=integral(occupied,w,h);
 for(let i=0;i<alpha.length;i++){
  if(lock[i]||other[i]>.54)continue;
  const x=i%w,y=i/w|0;
  if(x<f.x-.58*f.width||x>f.x+1.58*f.width||y<f.y-1.03*f.height||y>f.y+.60*f.height)continue;
  if(!alpha[i]&&(!restore||hair[i]<.16||skin[i]>.19||y>f.y+.10*f.height||density(x,y,7)<.60))continue;
  const v=feature(i),s=meanBest(x,y,v,anchors.skin,radius,floor),k=meanBest(x,y,v,anchors.hair,radius,floor);
  if(alpha[i]&&y>=f.y-.40*f.height&&Number.isFinite(k)&&s<(restore ? .85:.25)&&s+(restore ? .12:.27)<k&&s<(restore ? .78:.52)*k){
   lock[i]=1;alpha[i]=0;foreground[i]=-1;removed++;
  }else if(!alpha[i]&&Number.isFinite(s)&&k<.72&&k+.24<s&&k<.62*s){
   // Restoration is confined to dense, model-supported opaque crown gaps;
   // a plausible hair color alone never acquires opacity on skin.
   alpha[i]=.97;foreground[i]=i;recovered++;
  }
 }
 for(let i=0;i<alpha.length;i++)if(alpha[i]&&lock[foreground[i]]){
  alpha[i]=0;foreground[i]=-1;removed++;
 }
 return {...base,alpha,lock,foreground,adapted:{removed,recovered,hairAnchors:anchors.hair.length,skinAnchors:anchors.skin.length}};
}
