/** Match a single bounded crop and resize without interpolating class labels.
 * Only cells whose entire source footprint agrees can be scored. */
import {checkedCase} from '../blind_reference/reference.mjs';
const i=Number.isSafeInteger;
export function alignConsensus(c,labels,g){
 checkedCase(c);
 if(!(labels instanceof Uint8Array)||labels.length!==c.roi.width*c.roi.height||labels.some(x=>x>4))
  throw Error('INVALID_NATIVE_CONSENSUS');
 const {x,y,cropWidth:cw,cropHeight:ch,width:w,height:h}=g??{};
 if(![x,y,cw,ch,w,h].every(i)||x<0||y<0||w<1||h<1||w>768||h>768||
    cw<w||ch<h||x+cw>c.width||y+ch>c.height||Math.abs(cw*h-ch*w)>Math.max(cw,ch))
  throw Error('INVALID_OR_DISTORTED_RENDER_GEOMETRY');
 const rx=c.roi.x,ry=c.roi.y,rw=c.roi.width,rh=c.roi.height;
 if(x>rx||y>ry||x+cw<rx+rw||y+ch<ry+rh)throw Error('CROP_OMITS_SIGNED_REGION');
 const native=[0,0,0,0,0],accepted=[0,0,0,0,0],rendered=[0,0,0,0,0];
 for(const k of labels)native[k]++;
 const mask=new Uint8Array(w*h).fill(7),check=new Uint8Array(labels.length);
 let uncertain=0;
 for(let j=0;j<h;j++)for(let k=0;k<w;k++){
  const l=x+Math.floor(k*cw/w),r=x+Math.ceil((k+1)*cw/w),
   t=y+Math.floor(j*ch/h),b=y+Math.ceil((j+1)*ch/h);
  if(l>=rx+rw||r<=rx||t>=ry+rh||b<=ry)continue;
  if(l<rx||r>rx+rw||t<ry||b>ry+rh){mask[j*w+k]=3;uncertain++;continue;}
  const p=(t-ry)*rw+l-rx,v=labels[p];let agree=true;
  for(let yy=t;yy<b&&agree;yy++)for(let xx=l;xx<r;xx++)
   if(labels[(yy-ry)*rw+xx-rx]!==v){agree=false;break;}
  if(!agree){mask[j*w+k]=3;uncertain++;continue;}
  mask[j*w+k]=v;rendered[v]++;
  for(let yy=t;yy<b;yy++)for(let xx=l;xx<r;xx++){
   const q=(yy-ry)*rw+xx-rx;
   if(!check[q]){check[q]=1;accepted[v]++;}
  }
 }
 return {mask,native,accepted,rendered,uncertain};
}
