/** Numerical context from the same one-shot frame: coarse hair/skin/other
 * maps at multiple distances, plus location relative to the detected head.
 * No review marks, name, pixel image, or manually placed face box are model inputs. */
const D=[[1,0],[0,1],[-1,0],[0,-1],[1,1],[-1,1],[-1,-1],[1,-1]];
export const CONTEXT_SIZE=57;
export function headContext({hair,skin,other,face,width:w,height:h},x,y){
 if(!face||!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||
   !Number.isInteger(x)||!Number.isInteger(y)||x<0||x>=w||y<0||y>=h||
   ![face.x,face.y,face.width,face.height].every(Number.isFinite)||
   face.width<=0||face.height<=0||![hair,skin,other].every(p=>p instanceof Float32Array&&p.length===w*h))
  throw Error('INVALID_SEGMENTATION_CONTEXT');
 const u=(x-face.x)/face.width-.5,v=(y-face.y)/face.height;
 const read=(p,X,Y)=>p[Math.max(0,Math.min(h-1,Y))*w+Math.max(0,Math.min(w-1,X))];
 const out=[u,v,Math.abs(u),u*u+v*v,face.width/w,face.height/h];
 const maps=[hair,skin,other];
 for(const p of maps)out.push(read(p,x,y));
 for(const radius of [.045,.12]){
  const r=Math.max(1,Math.round(radius*Math.sqrt(face.width*face.height)));
  for(const [dx,dy] of D)
   for(const p of maps)out.push(read(p,x+dx*r,y+dy*r));
 }
 if(out.length!==CONTEXT_SIZE||out.some(a=>!Number.isFinite(a)))throw Error('INVALID_CONTEXT_FEATURES');
 return Float32Array.from(out);
}
