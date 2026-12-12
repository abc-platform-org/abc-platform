/* Data-only verified model runtime for a local high-resolution patch.
 * Do not feed its score into a Studio material mask without quality admission.
 * No model asset, pixel, or texture leaves the browser in this module. */
const W=[.2126,.7152,.0722],directions=[[1,0],[1,1],[0,1],[-1,1],[-1,0],[-1,-1],[0,-1],[1,-1]];
const offsets=[[0,0],...[1,2,4,7].flatMap(r=>directions.map(([x,y])=>[x*r,y*r]))];
const round=Math.fround;
const size=99;

export function patchFeatures(rgba,w,h,x,y){
 if(!(rgba instanceof Uint8ClampedArray)||!Number.isInteger(w)||!Number.isInteger(h)||
    w<1||h<1||w*h>1048576||rgba.length!==4*w*h||
    !Number.isInteger(x)||!Number.isInteger(y)||x<0||x>=w||y<0||y>=h)throw Error('INVALID_PATCH_RASTER');
 const p=offsets.map(([u,v])=>{
  const i=4*(Math.min(h-1,Math.max(0,y+v))*w+Math.min(w-1,Math.max(0,x+u)));
  return [round(rgba[i]/255),round(rgba[i+1]/255),round(rgba[i+2]/255)];
 });
 const Y=p.map(a=>round(a.reduce((s,v,j)=>s+v*round(W[j]),0)));
 const c=Y.slice(1).map(v=>round(v-Y[0]));
 const sym=[],div=[];
 for(let scale=0;scale<4;scale++)for(let a=0;a<4;a++){
  const i=scale*8+a;sym.push(Math.min(c[i],c[i+4]));div.push(round(c[i]-c[i+4]));
 }
 const con=p.slice(17).flatMap(([r,g,b])=>[round(round(r-g)-round(p[0][0]-p[0][1])),
   round(round(g-b)-round(p[0][1]-p[0][2]))]);
 return new Float32Array([...p[0],...c,...sym,...div,...con]);
}

export function compilePatchModel(data){
 function vec(x,n){return Array.isArray(x)&&x.length===n&&x.every(Number.isFinite);}
 const dims=[size,32,12,1];
 if(!data||data.featureSize!==size||JSON.stringify(data.offsets)!==JSON.stringify(offsets)||
   !vec(data.mean,size)||!vec(data.scale,size)||data.scale.some(x=>x<=0)||
   !Number.isFinite(data.strictLogit)||
   !Array.isArray(data.layerWeights)||!Array.isArray(data.layerBias)||data.layerWeights.length!==3||data.layerBias.length!==3)
  throw Error('INVALID_PATCH_MODEL');
 const layers=data.layerWeights.map((rows,i)=>{
  if(!Array.isArray(rows)||rows.length!==dims[i]||
   rows.some(row=>!vec(row,dims[i+1]))||!vec(data.layerBias[i],dims[i+1]))throw Error('INVALID_LAYER');
  return {w:rows.map(x=>new Float64Array(x)),b:new Float64Array(data.layerBias[i])};
 });
 const mean=new Float64Array(data.mean),scale=new Float64Array(data.scale),cut=data.strictLogit;
 function score(features){
  if(!(features instanceof Float32Array)||features.length!==size||features.some(x=>!Number.isFinite(x)))
   throw Error('INVALID_PATCH_FEATURES');
  let act=Float64Array.from(features,(x,j)=>(x-mean[j])/scale[j]);
  for(let k=0;k<layers.length;k++){
   const {w,b}=layers[k],next=new Float64Array(b);
   for(let i=0;i<act.length;i++)for(let j=0;j<next.length;j++)next[j]+=act[i]*w[i][j];
   act=k===2?next:next.map(v=>Math.max(0,v));
  }
  return act[0];
 }
 return Object.freeze({score,propose:features=>score(features)>=cut});
}
