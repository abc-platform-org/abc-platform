/* In-memory pinned MediaPipe sessions. Browser never fetches a remote asset. */
const bytes=s=>Uint8Array.from(atob(s),a=>a.charCodeAt(0));
const hex=s=>Array.from(new Uint8Array(s),a=>a.toString(16).padStart(2,'0')).join('');
export async function createVision(pins){
 if(!globalThis.crypto?.subtle||typeof DecompressionStream!=='function')throw Error('LOCAL_RUNTIME_UNSUPPORTED');
 const data={},urls=[],tasks=[];
 try{
  for(const key of ['module','loader','wasm','face','hair','multi']){
   const z=pins[key], packed=bytes(z.payload);
   const b=new Uint8Array(await new Response(new Blob([packed]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
   packed.fill(0);
   if(b.length!==z.size||hex(await crypto.subtle.digest('SHA-256',b))!==z.hash)throw Error('LOCAL_ASSET_INTEGRITY_FAILED');
   data[key]=b;
  }
  const object=k=>{
   const url=URL.createObjectURL(new Blob([data[k]],{type:pins[k].type}));urls.push(url);return url;
  };
  const {ImageSegmenter,FaceDetector}=await import(object('module'));
  const wasm={wasmLoaderPath:object('loader'),wasmBinaryPath:object('wasm')};
  for(const key of ['hair','multi']){
   const t=await ImageSegmenter.createFromOptions(wasm,{
     baseOptions:{modelAssetBuffer:data[key],delegate:'CPU'},runningMode:'IMAGE',
     outputConfidenceMasks:true,outputCategoryMask:false,
   });
   tasks.push(t);
   if(JSON.stringify(t.getLabels())!==JSON.stringify(pins[key].labels))throw Error('LOCAL_MODEL_LABELS_INVALID');
  }
  const face=await FaceDetector.createFromOptions(wasm,{
     baseOptions:{modelAssetBuffer:data.face,delegate:'CPU'},runningMode:'IMAGE',
     minDetectionConfidence:.59,minSuppressionThreshold:.32,
  });
  tasks.push(face);
  return Object.freeze({read:({rgba,width,height})=>read(tasks,rgba,width,height),close:()=>tasks.forEach(x=>x.close())});
 }catch(e){for(const x of tasks)x.close();throw e;}
 finally{
  for(const u of urls)URL.revokeObjectURL(u);
  for(const b of Object.values(data))b.fill(0);
 }
}
function gate(detections,w,h){
 const cand=detections.filter(x=>(x.categories?.[0]?.score??0)>=.65);
 if(cand.length>1)throw Error('MULTIPLE_RELIABLE_FACES');
 if(cand.length!==1||(cand[0].categories[0].score??0)<.77)throw Error('NO_RELIABLE_FACE');
 const {originX:x,originY:y,width:W,height:H}=cand[0].boundingBox;
 const x0=Math.max(0,Math.floor(x)),y0=Math.max(0,Math.floor(y));
 const x1=Math.min(w,Math.ceil(x+W)),y1=Math.min(h,Math.ceil(y+H));
 const vw=x1-x0,vh=y1-y0;
 if(vw<57||vh<57||vw*vh<.026*w*h)throw Error('FACE_TOO_DISTANT_FOR_STRANDS');
 if(vw<.76*W||vh<.76*H)throw Error('RETAKE_REQUIRED');
 return {x:x0,y:y0,width:vw,height:vh};
}
function resample(a,w,h,W,H){
 if(a.length!==w*h||w*h>1048576||a.some(x=>!Number.isFinite(x)||x<0||x>1))throw Error('MASK_VALUES_INVALID');
 if(w===W&&h===H)return new Float32Array(a);
 const p=new Float32Array(W*H);
 for(let y=0;y<H;y++)for(let x=0;x<W;x++){
  const X=Math.max(0,Math.min(w-1,(x+.5)*w/W-.5)),Y=Math.max(0,Math.min(h-1,(y+.5)*h/H-.5));
  const i=X|0,j=Y|0,ix=Math.min(w-1,i+1),jy=Math.min(h-1,j+1);
  const u=X-i,v=Y-j;
  p[y*W+x]=(1-v)*((1-u)*a[j*w+i]+u*a[j*w+ix])+v*((1-u)*a[jy*w+i]+u*a[jy*w+ix]);
 }
 return p;
}
function read(tasks,rgba,w,h){
 const c=document.createElement('canvas');c.width=w;c.height=h;
 let planes=[];
 try{
  c.getContext('2d').putImageData(new ImageData(rgba,w,h),0,0);
  const box=gate(tasks[2].detect(c).detections??[],w,h);
  const x=new Float32Array(w*h),s=new Float32Array(w*h),other=new Float32Array(w*h);
  for(const t of tasks.slice(0,2)){
   const r=t.segment(c);
   try{planes.push(r.confidenceMasks.map(m=>resample(m.getAsFloat32Array(),m.width,m.height,w,h)));}
   finally{r.close();}
  }
  const [a,b]=planes;
  if(a.length!==2||b.length!==6)throw Error('LOCAL_MODEL_LABELS_INVALID');
  for(let i=0;i<w*h;i++){
   x[i]=Math.min(a[1][i],b[1][i]);s[i]=b[3][i];other[i]=Math.max(b[0][i],b[2][i],b[4][i],b[5][i]);
  }
  return {hair:x,skin:s,other,face:box};
 }finally{
  for(const a of planes.flat())a.fill(0);
  c.width=c.height=1;
 }
}
