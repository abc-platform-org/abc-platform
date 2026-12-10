/* Compare palette-independent segmentation with arbitrary color rendering.
 * Inputs are hash-checked licensed development frames, never a customer. */
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const assert=require('node:assert/strict'),{createHash}=require('node:crypto');
const [compiled,manifest,temp]=process.argv.slice(2),deps=process.env.ABC_BROWSER_DEPS;
if(!compiled||!manifest||!temp||!deps)throw Error('Expected compiled HTML, manifest, temp HTML and browser dependencies');
const {chromium}=require(path.join(deps,'playwright-core')),bin=require(path.join(deps,'@sparticuz/chromium'));
const swatches=['#231815','#49302D','#654C41','#774937','#A84C25','#9D7652','#B5956F','#D3B38C',
 '#DCCFC3','#8D9396','#653856','#A32E54','#6844B4','#294E9F','#037C70','#546C2A'];
const sha=b=>createHash('sha256').update(b).digest('hex');
(async()=>{
 assert.notEqual(path.resolve(temp),path.resolve(compiled));
 const original=fs.readFileSync(compiled,'utf8'),marker='/* One camera capture;';
 assert.equal(original.split(marker).length,2);assert.match(original,/const ABC_PRIVATE_REVIEW=true/);
 const injection=`
let privateVision;
window.runColorReplay=async({b64,m64,swatches})=>{
 const load=async(s)=>{
  const data=Uint8Array.from(atob(s),x=>x.charCodeAt(0));
  const bmp=await createImageBitmap(new Blob([data],{type:'image/png'}));data.fill(0);
  const c=document.createElement('canvas');c.width=bmp.width;c.height=bmp.height;
  try{const ctx=c.getContext('2d');ctx.drawImage(bmp,0,0);return ctx.getImageData(0,0,c.width,c.height);}
  finally{bmp.close();c.width=c.height=1;}
 };
 privateVision??=await ABCVision.createVision(JSON.parse(document.querySelector('#local-assets').textContent));
 const before=await load(b64),labels=await load(m64);
 let matte,color;
 try{
  const frame={rgba:before.data,width:before.width,height:before.height};
  if(before.width!==labels.width||before.height!==labels.height)throw Error('LABEL_SHAPE');
  let maps;
  try{
   maps=privateVision.read(frame);
   matte=ABCMatte.buildMatte({...frame,...maps,strands:true});
   color=ABCColor.prepareColorFrame(before.data,matte);
  }catch(e){return {status:'RETAKE_REQUIRED',reason:e.message};}
  finally{if(maps)for(const k of ['hair','skin','other'])maps[k].fill(0);}
  const cases={};
  for(const target of swatches){
   const q=color.render(target),scores={skin:0,skinChanged:0,strand:0,strandChanged:0,lockedChanged:0,alphaChanged:0,
    changed:q.changedPixels,eligible:q.eligiblePixels,mixedWithheld:q.mixedWithheld};
   try{
    for(let i=0;i<matte.alpha.length;i++){
     const j=i*4,d=Math.max(Math.abs(q.pixels[j]-before.data[j]),Math.abs(q.pixels[j+1]-before.data[j+1]),
                            Math.abs(q.pixels[j+2]-before.data[j+2]));
     if(labels.data[j]===48){scores.skin++;if(d)scores.skinChanged++;}
     if(labels.data[j]===96){scores.strand++;if(d>=3)scores.strandChanged++;}
     if(matte.lock[i]&&d)scores.lockedChanged++;
     if(before.data[j+3]!==q.pixels[j+3])scores.alphaChanged++;
    }
   }finally{q.pixels.fill(0);}
   cases[target]=scores;
  }
  return {status:'REPLAYED',buildMatteCalls:1,cases};
 }finally{before.data.fill(0);labels.data.fill(0);color?.dispose();ABCMatte.disposeMatte(matte);}
};
`;
 fs.writeFileSync(temp,original.replace(marker,()=>injection+marker));
 const browser=await chromium.launch({executablePath:await bin.executablePath(),headless:true,
  args:bin.args.filter(x=>!x.includes('disable-webgl')).concat(['--use-angle=swiftshader','--enable-webgl','--enable-unsafe-swiftshader'])});
 try{
  const page=await browser.newPage(),requests=[];
  await page.route(/^https?:/,r=>{requests.push(r.request().url());return r.abort();});
  await page.goto(pathToFileURL(path.resolve(temp)).href,{waitUntil:'load',timeout:90000});
  const frozen=fs.readFileSync(manifest),results=[];
  for(const row of JSON.parse(frozen).cases){
   const read=(file,hash)=>{
    assert.equal(path.basename(file),file);
    const data=fs.readFileSync(path.join(path.dirname(manifest),file));
    assert.equal(sha(data),hash);return data.toString('base64');
   };
   const q=await page.evaluate(x=>window.runColorReplay(x),{b64:read(row.source,row.sha256),m64:read(row.mask,row.maskSha256),swatches});
   results.push({id:row.id,expected:row.expected,...q});
  }
  assert.deepEqual(requests,[]);
  console.log(JSON.stringify({id:'ABC-L07-ARBITRARY-SRGB-12',inputSha256:sha(frozen),swatches,networkRequests:0,
   productionRelease:false,independentReview:false,physicalIphone:false,results},null,2));
 }finally{await browser.close();fs.rmSync(temp,{force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
