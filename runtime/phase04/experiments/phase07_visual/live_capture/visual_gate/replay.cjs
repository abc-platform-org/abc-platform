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
 const code=fs.readFileSync(path.join(__dirname,'../internal_reference/tonal-continuity.mjs'),'utf8').replace(/^export /gm,'');
 const geodesic=fs.readFileSync(path.join(__dirname,'../photo_adaptive/appearance.mjs'),'utf8').replace(/^export /gm,'');
 const visual=fs.readFileSync(path.join(__dirname,'pixels.mjs'),'utf8').replace(/^export /gm,'');
 const marker='/* One camera capture;';
 const raw=fs.readFileSync(compiled,'utf8');assert.equal(raw.split(marker).length,2);
 const hook='function gate(detections,w,h){';
 assert.equal(raw.split(hook).length,2);
 // Telemetry only in this disposable diagnostic build; preserve the gates.
 const original=raw.replace(hook,hook+`globalThis.abcDetectorSummary=(()=>{
  const scores=detections.map(x=>x.categories?.[0]?.score??0);
  return {reported:scores.length,aboveCandidate:scores.filter(x=>x>=.65).length,
   best:Math.round(Math.max(0,...scores)*1000)/1000};
 })();`);
 const js=`const scoreTool=(()=>{${code};return {referenceScore};})();
const geodesic=(()=>{${geodesic};return {inferAppearance};})();
const visuals=(()=>{${visual};return {scoreVisual,visualReasons};})();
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
  let base,conservative,balanced;
  globalThis.abcDetectorSummary=null;
  try{Object.assign(f,localVision.read(f));base=ABCMatte.buildMatte({...f,strands:true});}
  catch(e){return {status:'RETAKE_REQUIRED',reason:e.message,detector:globalThis.abcDetectorSummary};}
  const label=await raster(mask);
  if(label.width!==src.width||label.height!==src.height)throw Error('reference mask geometry mismatch');
  const measure=(mat)=>{
   // Keep the original ash renderer *verbatim* in every comparison arm.
   const r=ABCMatte.renderDiagnostic(src.data,mat,'ash-brown');
   const marks=new Uint8ClampedArray(label.data);
   const classes=Uint8Array.from({length:mat.alpha.length},(_,i)=>{
    switch(marks[i*4]){
     case 0:return 7; // sparse development sample, outside the scored marks
     case 24:case 72:return 3;
     case 48:return 2;
     case 96:return 5;
     case 144:return 1;
     default:throw Error('UNEXPECTED_DEVELOPMENT_MARK');
    }
   });
   const visual=visuals.scoreVisual({width:src.width,height:src.height,before:src.data,
    after:r.pixels,reference:classes});
   const visualFailures=visuals.visualReasons(visual);
   classes.fill(0);
   let mixed=0,mixedChanged=0,mixedAssignedSoft=0,unsupportedWarm=0;
   for(let i=0;i<mat.alpha.length;i++){
    const p=4*i;
    if(marks[p]===72){
     mixed++;marks[p]=0;
     if(mat.alpha[i]>0&&mat.alpha[i]<1)mixedAssignedSoft++;
     if(r.pixels.subarray(p,p+3).some((v,j)=>Math.abs(v-src.data[p+j])>=3))mixedChanged++;
    }
    if(marks[p]===144&&src.data[p]-src.data[p+1]>=14&&src.data[p]-src.data[p+2]>=26&&mat.alpha[i]===0)unsupportedWarm++;
   }
   const q=scoreTool.referenceScore(src.data,r.pixels,marks,src.width,src.height);
   marks.fill(0);r.pixels.fill(0);
   return {...q,visual,visualFailures,mixed,mixedChanged,mixedAssignedSoft,unsupportedWarm,protectedWrites:r.protectedWrites};
  };
  try{
   conservative=geodesic.inferAppearance(f,base);
   balanced=geodesic.inferAppearance(f,base,{restore:true});
   return {status:'REPLAYED',baseline:measure(base),
    conservative:measure(conservative),balanced:measure(balanced),
    changes:{conservative:conservative.adapted,balanced:balanced.adapted}};
  }finally{
   ABCMatte.disposeMatte(base);ABCMatte.disposeMatte(conservative);ABCMatte.disposeMatte(balanced);label.data.fill(0);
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
  // A positive input that never reached rendering cannot count as passed.
  const arms=['baseline','conservative','balanced'];
  const decisions=Object.fromEntries(arms.map(arm=>{
   const evaluations=rows.map(row=>{
    const reasons=row.expected==='withhold'?(row.status==='RETAKE_REQUIRED'?[]:['UNSAFE_NEGATIVE_RENDER']):(
      row.status==='REPLAYED'?row[arm].visualFailures:['POSITIVE_WITHHELD_BEFORE_SCORING']);
    return {id:row.id,reasons};
   });
   return [arm,{status:evaluations.some(x=>x.reasons.length)?'REJECTED':'DEVELOPMENT_ONLY_PASS',evaluations}];
  }));
  console.log(JSON.stringify({id:'ABC-L07-VISUAL-COUNTEREXAMPLE-11',status:'DIAGNOSTIC_ONLY',
   routedInStudio:false,renderer:'UNCHANGED_ASH_BROWN',independentReview:false,physicalIphone:false,releaseAccepted:false,
   networkRequests:0,decisions,inputSha256:hash(fs.readFileSync(manifest)),results:rows},null,2));
 }finally{await browser.close();fs.rmSync(out,{force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
