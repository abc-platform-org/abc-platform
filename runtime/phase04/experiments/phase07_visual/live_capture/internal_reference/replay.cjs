/* Offline development replay of real, CC0 reference portraits. Labels enter
 * only after rendering; outputs show neither customer images nor label masks. */
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const [compiled,manifest,out]=process.argv.slice(2);
const deps=process.env.ABC_BROWSER_DEPS;
if(!compiled||!manifest||!out||!deps)throw Error('needs HTML, inputs manifest, disposable HTML and ABC_BROWSER_DEPS');
const {chromium}=require(path.join(deps,'playwright-core'));
const bin=require(path.join(deps,'@sparticuz/chromium'));
const hash=(data)=>crypto.createHash('sha256').update(data).digest('hex');
(async()=>{
 const code=fs.readFileSync(path.join(__dirname,'tonal-continuity.mjs'),'utf8').replace(/^export /gm,'');
 const boundary=fs.readFileSync(path.join(__dirname,'../boundary.mjs'),'utf8').replace(/^export /gm,'');
 const veto=fs.readFileSync(path.join(__dirname,'skin-veto.mjs'),'utf8').replace(/^export /gm,'');
 const marker='/* One camera capture;';
 const original=fs.readFileSync(compiled,'utf8');assert.equal(original.split(marker).length,2);
 const js=`const challenger=(()=>{${code};return {continuousAsh,referenceScore};})();
const boundary=(()=>{${boundary};return {refineBoundary};})();
const veto=(()=>{${veto};return {vetoSkinLookalikes};})();
let localVision;
async function raster(base64){
 const bytes=Uint8Array.from(atob(base64),x=>x.charCodeAt(0));
 const bmp=await createImageBitmap(new Blob([bytes],{type:'image/png'}));bytes.fill(0);
 const c=document.createElement('canvas');c.width=bmp.width;c.height=bmp.height;
 const ctx=c.getContext('2d');ctx.drawImage(bmp,0,0);
 const img=ctx.getImageData(0,0,c.width,c.height);bmp.close();c.width=c.height=1;return img;
}
window.runInternal=async({source,mask})=>{
 localVision??=await ABCVision.createVision(JSON.parse(document.querySelector('#local-assets').textContent));
 const src=await raster(source);
 try{
  const f={rgba:src.data,width:src.width,height:src.height};
  let base,edge,guarded;
  try{Object.assign(f,localVision.read(f));base=ABCMatte.buildMatte({...f,strands:true});}
  catch(e){return {status:'RETAKE_REQUIRED',reason:e.message};}
  const label=await raster(mask);
  if(label.width!==src.width||label.height!==src.height)throw Error('reference mask geometry mismatch');
  const score=(r,mat)=>{
   let unsupportedWarm=0;
   const faults=[];
   for(let i=0;i<mat.alpha.length;i++){
    const p=4*i;
    if(label.data[p]===144&&src.data[p]-src.data[p+1]>=14&&src.data[p]-src.data[p+2]>=26&&
       r.pixels[p]-r.pixels[p+1]>=14&&r.pixels[p]-r.pixels[p+2]>=26&&mat.alpha[i]===0)unsupportedWarm++;
    if(label.data[p]===48&&r.pixels.subarray(p,p+3).some((v,j)=>v!==src.data[p+j])&&faults.length<3){
     faults.push({alpha:+mat.alpha[i].toFixed(3),hair:+f.hair[i].toFixed(3),skin:+f.skin[i].toFixed(3)});
    }
   }
   const s=challenger.referenceScore(src.data,r.pixels,label.data,src.width,src.height);
   r.pixels.fill(0);return {...s,unsupportedWarm,faults};
  };
  try{
   edge=boundary.refineBoundary(f,base);
   guarded=veto.vetoSkinLookalikes(f,base);
   return {status:'REPLAYED',baseline:score(ABCMatte.renderDiagnostic(src.data,base),base),
    edgeOnly:score(ABCMatte.renderDiagnostic(src.data,edge),edge),
    toneOnly:score(challenger.continuousAsh(src.data,base),base),
    combined:score(challenger.continuousAsh(src.data,edge),edge),
    guardedTone:score(challenger.continuousAsh(src.data,guarded),guarded),vetoed:guarded.vetoed};
  }finally{
   ABCMatte.disposeMatte(base);ABCMatte.disposeMatte(edge);ABCMatte.disposeMatte(guarded);label.data.fill(0);
  }
 }finally{src.data.fill(0);}
};\n`;
 assert.notEqual(path.resolve(out),path.resolve(compiled));
 fs.writeFileSync(out,original.replace(marker,()=>js+marker));
 const browser=await chromium.launch({executablePath:await bin.executablePath(),headless:true,
  args:bin.args.filter(x=>!x.includes('disable-webgl')).concat(['--use-angle=swiftshader','--enable-webgl','--enable-unsafe-swiftshader'])});
 try{
  const page=await browser.newPage();const requests=[];
  await page.route(/^https?:/,r=>{requests.push(r.request().url());return r.abort();});
  await page.goto(pathToFileURL(path.resolve(out)).href,{waitUntil:'load',timeout:90000});
  const rows=[];
  for(const c of JSON.parse(fs.readFileSync(manifest)).cases){
   const read=(file,expected)=>{
    assert.equal(file,path.basename(file));
    const data=fs.readFileSync(path.join(path.dirname(manifest),file));
    assert.equal(hash(data),expected);return data.toString('base64');
   };
   const row=await page.evaluate(x=>window.runInternal(x),{source:read(c.source,c.sha256),mask:read(c.mask,c.maskSha256)});
   rows.push({id:c.id,expected:c.expected,labels:c.labels,...row});
  }
  assert.deepEqual(requests,[]);
  console.log(JSON.stringify({id:'ABC-L07-INTERNAL-REPLAY-08',status:'DIAGNOSTIC_ONLY',
   baselinedProduct:false,independentReview:false,physicalIphone:false,releaseAccepted:false,
   networkRequests:0,inputSha256:hash(fs.readFileSync(manifest)),results:rows},null,2));
 }finally{await browser.close();fs.rmSync(out,{force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
