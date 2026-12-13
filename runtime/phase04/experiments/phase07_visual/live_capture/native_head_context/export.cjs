/* Disposable instrumentation of ABC's hashed local browser build. */
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const assert=require('node:assert/strict'),{spawnSync}=require('node:child_process');
const {views,projected}=require('./context.cjs');
const [html,manifest,out]=process.argv.slice(2);
assert(html&&manifest&&out,'Expected private HTML, frozen manifest and a local output directory');
function once(s,key,edit){assert.equal(s.split(key).length,2,'Pinned hook changed');return s.replace(key,()=>edit);}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'abc-head-native-'));
try{
 const rows=JSON.parse(fs.readFileSync(path.join(__dirname,'../strand_segment/sources.v24.json'))).cases;
 assert.deepEqual(JSON.parse(fs.readFileSync(manifest)).cases,rows.map(({id,source,sha256})=>({id,source,sha256})));
 const a=path.join(tmp,'local.html'),b=path.join(tmp,'export.cjs');
 const hook='close:()=>tasks.forEach(x=>x.close())';
 const vision=once(fs.readFileSync(html,'utf8'),hook,`
  cropHair:(rgba,w,h,box)=>{
   const {x,y,width,height}=box;
   const c=document.createElement('canvas');c.width=width;c.height=height;
   const local=new Uint8ClampedArray(width*height*4);
   for(let j=0;j<height;j++)local.set(rgba.subarray(((y+j)*w+x)*4,((y+j)*w+x+width)*4),j*width*4);
   const all=[];
   try{
    c.getContext('2d').putImageData(new ImageData(local,width,height),0,0);
    for(const t of tasks.slice(0,2)){
     const r=t.segment(c);
     try{
      const m=r.confidenceMasks[1];
      all.push(resample(m.getAsFloat32Array(),m.width,m.height,width,height));
     }finally{r.close();}
    }
    for(let i=0;i<all[0].length;i++)all[0][i]=Math.min(all[0][i],all[1][i]);
    return {box,values:all[0].slice()};
   }finally{all.forEach(q=>q.fill(0));local.fill(0);c.width=c.height=1;}
  },${hook}`);
 fs.writeFileSync(a,vision);
 // Escape nested template characters: the bridge itself embeds this string.
 const code=`
  const viewBoxes=(${views.toString()})(fields.face,frame.width,frame.height);
  const get=k=>labVision.cropHair(frame.rgba,frame.width,frame.height,viewBoxes[k]);
  const head=get('head'),detail=get('forehead'),variants={};
  for(const mode of ['headOnly','headAndDetail']){
   let variant;
   const hair=(${projected.toString()})(mode,head,detail,fields.hair,frame.width,frame.height);
   try{
    variant=ABCMatte.buildMatte({...frame,...fields,hair,strands:true});
    let blocked=0;
    // No diagnostic arm can produce a candidate on a baseline-locked pixel.
    for(let i=0;i<variant.alpha.length;i++)if(matte.lock[i]&&variant.alpha[i]>0){blocked++;variant.alpha[i]=0;}
    variants[mode]={alpha:pack(variant.alpha),lock:pack(variant.lock,1),blocked};
   }catch(e){variants[mode]={reason:e.message};}
   finally{hair.fill(0);ABCMatte.disposeMatte(variant);}
  }
  head.values.fill(0);detail.values.fill(0);
 `;
 let bridge=fs.readFileSync(path.join(__dirname,'../segment_anything/export-evidence.cjs'),'utf8');
 bridge=once(bridge,"return {status:'FROZEN_FIELDS'",code+"return {status:'FROZEN_FIELDS'");
 bridge=once(bridge,'hair:pack(fields.hair),','viewBoxes,variants,hair:pack(fields.hair),');
 fs.writeFileSync(b,bridge);
 const r=spawnSync(process.execPath,[b,a,manifest,out],{stdio:'inherit'});
 if(r.error)throw r.error;
 assert.equal(r.status,0,'Offline field export failed');
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
