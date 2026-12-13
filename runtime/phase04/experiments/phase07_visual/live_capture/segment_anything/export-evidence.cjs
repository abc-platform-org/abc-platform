/* Local-only bridge from ABC's current detector to a separate CPU benchmark.
 * Neither source nor developer labels are sent to a network model. */
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const assert=require('node:assert/strict'),{createHash}=require('node:crypto');
const [compiled,manifest,out]=process.argv.slice(2),deps=process.env.ABC_BROWSER_DEPS;
if(!compiled||!manifest||!out||!deps)throw Error('Expected private HTML and local inputs');
const {chromium}=require(path.join(deps,'playwright-core')),bin=require(path.join(deps,'@sparticuz/chromium'));
const sha=b=>createHash('sha256').update(b).digest('hex');
(async()=>{
 const original=fs.readFileSync(compiled,'utf8'),mark='/* One camera capture;';
 assert.equal(original.split(mark).length,2);fs.mkdirSync(out,{recursive:true});
 const temp=path.join(out,'bridge.html');
 assert.notEqual(path.resolve(temp),path.resolve(compiled));
 const code=`
let labVision;
window.detectorFields=async(image)=>{
 const bytes=Uint8Array.from(atob(image),x=>x.charCodeAt(0));
 const bmp=await createImageBitmap(new Blob([bytes],{type:'image/png'}));bytes.fill(0);
 const c=document.createElement('canvas');c.width=bmp.width;c.height=bmp.height;
 const ctx=c.getContext('2d');ctx.drawImage(bmp,0,0);bmp.close();
 const img=ctx.getImageData(0,0,c.width,c.height);c.width=c.height=1;
 let fields,matte;
 try{
  labVision??=await ABCVision.createVision(JSON.parse(document.querySelector('#local-assets').textContent));
  const frame={rgba:img.data,width:img.width,height:img.height};
  fields=labVision.read(frame);matte=ABCMatte.buildMatte({...frame,...fields,strands:true});
  const pack=(a,scale=255)=>{
   let out='';
   for(let i=0;i<a.length;i++)out+=String.fromCharCode(Math.round(a[i]*scale));
   return btoa(out);
  };
  return {status:'FROZEN_FIELDS',face:fields.face,width:img.width,height:img.height,
   hair:pack(fields.hair),skin:pack(fields.skin),other:pack(fields.other),lock:pack(matte.lock,1),alpha:pack(matte.alpha)};
 }catch(e){return {status:'RETAKE_REQUIRED',reason:e.message};}
 finally{
  img.data.fill(0);if(fields)for(const k of ['hair','skin','other'])fields[k].fill(0);
  ABCMatte.disposeMatte(matte);
 }
};\n`;
 fs.writeFileSync(temp,original.replace(mark,()=>code+mark));
 const browser=await chromium.launch({executablePath:await bin.executablePath(),headless:true,
  args:bin.args.filter(x=>!x.includes('disable-webgl')).concat(['--use-angle=swiftshader','--enable-webgl','--enable-unsafe-swiftshader'])});
 try{
  const page=await browser.newPage(),requests=[];
  await page.route(/^https?:/,r=>{requests.push(r.request().url());return r.abort();});
  await page.goto(pathToFileURL(path.resolve(temp)).href,{waitUntil:'load',timeout:90000});
  const input=fs.readFileSync(manifest);
  for(const r of JSON.parse(input).cases){
   assert.match(r.id,/^[DE]\d\d$/);assert.equal(path.basename(r.source),r.source);
   const file=fs.readFileSync(path.join(path.dirname(manifest),r.source));assert.equal(sha(file),r.sha256);
   const q=await page.evaluate(b=>window.detectorFields(b),file.toString('base64'));
   fs.writeFileSync(path.join(out,r.id+'.json'),JSON.stringify({...q,photoSha256:r.sha256,manifestSha256:sha(input)}));
  }
  assert.deepEqual(requests,[]);
 }finally{await browser.close();fs.rmSync(temp,{force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
