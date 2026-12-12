/* Local dev stage: extract matrices from caller-pinned public fixtures only.
 * Browser uses the exact same ABCVision detector as the private Studio.
 * Neither labels nor manually drawn boxes are supplied to the detector. */
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),zlib=require('node:zlib');
const {pathToFileURL}=require('node:url'),assert=require('node:assert/strict');
const deps=process.env.ABC_BROWSER_DEPS;
if(!deps)throw Error('ABC_BROWSER_DEPS required');
const {chromium}=require(path.join(deps,'playwright-core')), bin=require(path.join(deps,'@sparticuz/chromium'));
const sha=data=>crypto.createHash('sha256').update(data).digest('hex');
(async()=>{
 const compiled=process.env.ABC_LIVE_CAPTURE_HTML,input=process.env.ABC_CONTEXT_MANIFEST,save=process.env.ABC_CONTEXT_RESULTS;
 if(!compiled||!input||!save)throw Error('compiled HTML, manifest and local results directory required');
 const tmp=path.join(save,'context-replay-only.html');fs.mkdirSync(save,{recursive:true});
 const original=fs.readFileSync(compiled,'utf8'),marker='/* One camera capture;';
 assert.equal(original.split(marker).length,2);
 const source=fs.readFileSync(path.join(__dirname,'head-context.mjs'),'utf8').replace(/^export /gm,'');
 const hook=`const ABCHead=(()=>{${source};return {headContext,CONTEXT_SIZE};})();
 window.replayContext=(()=>{
  let model;
  return async (packed,points)=>{
   model??=await ABCVision.createVision(JSON.parse(document.querySelector('#local-assets').textContent));
   const bytes=Uint8Array.from(atob(packed),c=>c.charCodeAt(0));
   const bitmap=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
   const c=document.createElement('canvas');c.width=bitmap.width;c.height=bitmap.height;
   const ctx=c.getContext('2d');ctx.drawImage(bitmap,0,0);const {data,width,height}=ctx.getImageData(0,0,c.width,c.height);
   bitmap.close();c.width=c.height=1;bytes.fill(0);
   let generated;
   try{generated=model.read({rgba:data,width,height});}
   catch(e){return {stopped:e.message};}
   finally{data.fill(0);}
   const out=new Float32Array(points.length/2*ABCHead.CONTEXT_SIZE);
   try{
    for(let i=0;i<points.length;i+=2)out.set(ABCHead.headContext({...generated,width,height},points[i],points[i+1]),i/2*ABCHead.CONTEXT_SIZE);
    const raw=new Uint8Array(out.buffer);let chars='';
    for(let i=0;i<raw.length;i+=0x8000)chars+=String.fromCharCode(...raw.subarray(i,i+0x8000));
    return {data:btoa(chars)};
   }finally{
    out.fill(0);for(const k of ['hair','skin','other'])generated[k].fill(0);
   }
  };
 })();\n`;
 fs.writeFileSync(tmp,original.replace(marker,()=>hook+marker));
 const browser=await chromium.launch({executablePath:await bin.executablePath(),headless:true,
  args:bin.args.filter(x=>!x.includes('disable-webgl')).concat(['--use-angle=swiftshader','--enable-webgl','--enable-unsafe-swiftshader'])});
 try{
  const page=await browser.newPage(),requests=[];
  await page.route(/^https?:/,r=>{requests.push(r.request().url());return r.abort();});
  await page.goto(pathToFileURL(tmp).href,{waitUntil:'load',timeout:90000});
  const manifest=JSON.parse(fs.readFileSync(input)),out=[];
  for(const c of manifest.frames){
   if(!/^[A-Z0-9]+$/.test(c.id)||!['native','jpeg45','dim28'].includes(c.variant))throw Error('invalid replay key');
   const file=fs.readFileSync(path.join(path.dirname(input),c.file));
   assert.equal(sha(file),c.sha256);
   const positions=fs.readFileSync(path.join(path.dirname(input),c.positions));
   assert.equal(sha(positions),c.positionsSha256);
   const points=JSON.parse(positions);
   const r=await page.evaluate(({p,points})=>window.replayContext(p,points),{p:file.toString('base64'),points});
   const result={id:c.id,variant:c.variant,stopped:r.stopped??null,points:points.length/2};
   if(r.data){
    const bytes=Buffer.from(r.data,'base64');assert.equal(bytes.length,points.length/2*57*4);
    result.matrix=c.id+'-'+c.variant+'.f32.gz'; result.sha256=sha(bytes);
    fs.writeFileSync(path.join(save,result.matrix),zlib.gzipSync(bytes));
   }
   out.push(result);console.error(c.id,c.variant,r.stopped??'ready');
  }
  assert.deepEqual(requests,[]);
  fs.writeFileSync(path.join(save,'results.json'),JSON.stringify({out,requests:0,manifestSha256:sha(fs.readFileSync(input))},null,2));
 }finally{await browser.close();fs.rmSync(tmp,{force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
