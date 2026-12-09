/* Controlled offline replay. Reads pre-labeled, licensed fixture inputs from
 * a separately supplied manifest; writes just aggregate metrics to stdout.
 * Never replace the customer input with fixtures inside the product shell. */
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const deps=process.env.ABC_BROWSER_DEPS;
if(!deps)throw Error('ABC_BROWSER_DEPS required');
const {chromium}=require(path.join(deps,'playwright-core'));
const bin=require(path.join(deps,'@sparticuz/chromium'));
const sha=data=>crypto.createHash('sha256').update(data).digest('hex');
(async()=>{
 const compiled=process.env.ABC_LIVE_CAPTURE_HTML,replay=process.env.ABC_BOUNDARY_REPLAY_INPUTS;
 if(!compiled||!replay)throw Error('compiled HTML and frozen replay manifest required');
 const data=JSON.parse(fs.readFileSync(replay));
 const root=path.dirname(replay);
 const out=path.resolve(process.env.ABC_BOUNDARY_TEMP||'/tmp/abc-boundary-test-only.html');
 const marker='/* One camera capture;';
 const original=fs.readFileSync(compiled,'utf8');assert.equal(original.split(marker).length,2);
 const src=fs.readFileSync(path.join(__dirname,'boundary.mjs'),'utf8').replace(/^export /gm,'');
 const cropped=fs.readFileSync(path.join(__dirname,'crop-evidence.mjs'),'utf8').replace(/^export /gm,'');
 const scorer=fs.readFileSync(path.join(__dirname,'replay-metrics.mjs'),'utf8').replace(/^export /gm,'');
 const lab=original.replace(marker,()=>`const ABCBoundary=(()=>{${src};return {refineBoundary};})();
const ABCCrop=(()=>{${cropped};return {faceCrop,fuseCrop};})();
const ABCReplayMetrics=(()=>{${scorer};return {scorePixels};})();
window.abcReplay=(()=>{
 let vision;
 async function raster(bytes){
  const raw=Uint8Array.from(atob(bytes),(c)=>c.charCodeAt(0));
  const bitmap=await createImageBitmap(new Blob([raw],{type:'image/png'}));
  const c=document.createElement('canvas');c.width=bitmap.width;c.height=bitmap.height;
  const ctx=c.getContext('2d');ctx.drawImage(bitmap,0,0);const p=ctx.getImageData(0,0,c.width,c.height);
  c.width=c.height=1;bitmap.close();return p;
 }
 async function run(input,mask){
  vision??=await ABCVision.createVision(JSON.parse(document.querySelector('#local-assets').textContent));
  const img=await raster(input),labels=await raster(mask);
  if(labels.width!==img.width||labels.height!==img.height)throw Error('frozen label shape mismatch');
  let region;
  try{region=vision.read({rgba:img.data,width:img.width,height:img.height});}
  catch(e){return {status:'RETAKE_REQUIRED',reason:e.message};}
  const f={rgba:img.data,width:img.width,height:img.height,...region};
  let a,b;
  try{
   a=ABCMatte.buildMatte({...f,strands:true});b=ABCBoundary.refineBoundary(f,a);
  }catch(e){return {status:'RETAKE_REQUIRED',reason:e.message};}
  function evalOne(mat){
   const cases={};
   for(const shade of ['ash-brown','espresso','copper','plum']){
    const r=ABCMatte.renderDiagnostic(img.data,mat,shade);
    try{cases[shade]=ABCReplayMetrics.scorePixels(img.data,r.pixels,labels.data,r.protectedWrites);}
    finally{r.pixels.fill(0);}
   }
   return cases;
  }
  let paired=null,crop=ABCCrop.faceCrop(f),cropFailure=null,trimmed;
  if(crop){
   try{
    const loc=vision.read(crop),joined=ABCCrop.fuseCrop(f,crop,loc,a.lock);
    trimmed=ABCMatte.buildMatte({...joined,strands:true});
    paired=ABCBoundary.refineBoundary(joined,trimmed);
    for(const plane of [...Object.values(loc),joined.hair,joined.skin,joined.other])
     if(plane instanceof Float32Array)plane.fill(0);
   }catch(e){cropFailure=e.message;}
   finally{crop.rgba.fill(0);ABCMatte.disposeMatte(trimmed);}
  }else cropFailure='NO_USEFUL_DETAIL_CROP';
  const r={status:'REPLAYED',refined:b.refined,baseline:evalOne(a),candidate:evalOne(b),
   multiScale:paired?evalOne(paired):null,cropFailure};
  ABCMatte.disposeMatte(paired);
  ABCMatte.disposeMatte(a);ABCMatte.disposeMatte(b);img.data.fill(0);labels.data.fill(0);return r;
 }
 return {run};
})();\n${marker}`);
 assert.notEqual(out,path.resolve(compiled));fs.writeFileSync(out,lab);
 const browser=await chromium.launch({executablePath:await bin.executablePath(),headless:true,
  args:bin.args.filter(x=>!x.includes('disable-webgl')).concat(['--use-angle=swiftshader','--enable-webgl','--enable-unsafe-swiftshader'])});
 try{
  const page=await browser.newPage();const requests=[];
  await page.route(/^https?:/,route=>{requests.push(route.request().url());return route.abort();});
  await page.goto(pathToFileURL(out).href,{waitUntil:'load',timeout:90000});
  const results=[];
  for(const c of data.cases){
   const image=fs.readFileSync(path.resolve(root,c.source)),mask=fs.readFileSync(path.resolve(root,c.mask));
   assert.equal(sha(image),c.sha256);assert.equal(sha(mask),c.maskSha256);
   const metrics=await page.evaluate(({image,mask})=>window.abcReplay.run(image,mask),
     {image:image.toString('base64'),mask:mask.toString('base64')});
   const row={id:c.id,variant:c.variant,expected:c.expected,...metrics};results.push(row);
   console.error(row.id,row.variant,row.status,row.refined??row.reason);
  }
  assert.deepEqual(requests,[]);
  console.log(JSON.stringify({origin:'BROWSER_FROZEN_PHOTOGRAPHIC_REPLAY',physicalIphone:false,independentReview:false,
    releaseAccepted:false,networkRequests:0,manifestSha256:sha(fs.readFileSync(replay)),results},null,2));
 }finally{await browser.close();fs.rmSync(out,{force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
