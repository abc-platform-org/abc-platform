/** Same-photo perturbation, not an independent capture or a new observer.
 * Auxiliaries may challenge a hair prediction but cannot waive intake or skin locks. */
export function viewOf(frame,{flip=false,pad=0}={}){
 const {width:w,height:h,rgba:p}=frame;
 if(!Number.isInteger(pad)||pad<0||pad>70||p.length!==w*h*4)throw Error('VIEW_INPUT');
 const W=w+2*pad,H=h+2*pad,rgba=new Uint8ClampedArray(W*H*4);
 for(let y=0;y<H;y++)for(let x=0;x<W;x++){
  const rx=Math.max(0,Math.min(w-1,x-pad)),ry=Math.max(0,Math.min(h-1,y-pad));
  const i=(ry*w+(flip?w-1-rx:rx))*4,j=(y*W+x)*4;
  rgba[j]=p[i];rgba[j+1]=p[i+1];rgba[j+2]=p[i+2];rgba[j+3]=255;
 }
 return {width:W,height:H,rgba,flip,pad,originalWidth:w,originalHeight:h};
}
export function invertView(m,v){
 const {originalWidth:w,originalHeight:h,width:W,height:H,pad,flip}=v;
 if(['hair','skin','other'].some(k=>!(m[k] instanceof Float32Array)||m[k].length!==W*H))
  throw Error('AUX_FIELD_SHAPE');
 const box=m.face,x=box.x-pad,y=box.y-pad;
 const dist={x:flip?w-x-box.width:x,y,width:box.width,height:box.height};
 const out={face:dist};
 for(const key of ['hair','skin','other']){
  const result=new Float32Array(w*h);
  for(let yy=0;yy<h;yy++)for(let xx=0;xx<w;xx++)result[yy*w+xx]=m[key][(yy+pad)*W+pad+(flip?w-1-xx:xx)];
  out[key]=result;
 }
 return out;
}
export function overlaps(a,b){
 const w=Math.max(0,Math.min(a.x+a.width,b.x+b.width)-Math.max(a.x,b.x));
 const h=Math.max(0,Math.min(a.y+a.height,b.y+b.height)-Math.max(a.y,b.y));
 const sum=a.width*a.height+b.width*b.height-w*h;
 return sum>0?w*h/sum:0;
}
export function fuseViews(primary,votes,base,{restrict=false}={}){
 if(!votes.length||votes.some(v=>overlaps(v.face,primary.face)<.44))throw Error('UNALIGNED_FACE_VOTE');
 const n=primary.hair.length,hair=new Float32Array(n),skin=new Float32Array(n),other=new Float32Array(n);
 for(const v of votes)if(['hair','skin','other'].some(k=>v[k].length!==n))throw Error('AUX_FIELD_SHAPE');
 for(let i=0;i<n;i++){
  const h=primary.hair[i],s=primary.skin[i],o=primary.other[i];
  const consensus=Math.min(h,...votes.map(v=>v.hair[i]));
  const mean=(h+votes.reduce((sum,v)=>sum+v.hair[i],0))/(1+votes.length);
  const risk=Math.max(s,...votes.map(v=>v.skin[i]));
  const bg=Math.max(o,...votes.map(v=>v.other[i]));
  if(base.lock[i]||risk>=.67){
   // Preserves locked skin, background and the protected mid-face even
   // when the view reports increased hair probability at the same pixel.
   hair[i]=0;skin[i]=1;other[i]=bg;continue;
  }
  skin[i]=Math.max(s,risk*.94);other[i]=Math.max(o,bg*.90);
  hair[i]=restrict?consensus:Math.min(mean,h+.14);
 }
 return {hair,skin,other,face:primary.face};
}
