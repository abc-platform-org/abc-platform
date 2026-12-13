/* Compare palette-independent segmentation with arbitrary color rendering.
 * Inputs are hash-checked licensed development frames, never a customer. */
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const assert=require('node:assert/strict'),{createHash}=require('node:crypto');
const [compiled,manifest,temp]=process.argv.slice(2),deps=process.env.ABC_BROWSER_DEPS;
if(!compiled||!manifest||!temp||!deps)throw Error('Expected compiled HTML, manifest, temp HTML and browser dependencies');
const {chromium}=require(path.join(deps,'playwright-core')),bin=require(path.join(deps,'@sparticuz/chromium'));
const swatches=['#654C41','#A84C25','#DCCFC3','#6844B4','#037C70'];
const sha=b=>createHash('sha256').update(b).digest('hex');
(async()=>{
 assert.notEqual(path.resolve(temp),path.resolve(compiled));
 const original=fs.readFileSync(compiled,'utf8'),marker='/* One camera capture;';
 assert.equal(original.split(marker).length,2);assert.match(original,/const ABC_PRIVATE_REVIEW=true/);
 const src=fs.readFileSync(path.join(__dirname,'mirror.mjs'),'utf8').replace(/^export /gm,'');
 const injection=`
const views=(()=>{${src};return {viewOf,invertView,overlaps,fuseViews};})();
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
 let primary,base;
 const aux=[];
 const evidence={};
 const disposeMaps=m=>{if(m)for(const k of ['hair','skin','other'])m[k]?.fill(0);};
 try{
  const frame={rgba:before.data,width:before.width,height:before.height};
  if(before.width!==labels.width||before.height!==labels.height)throw Error('LABEL_SHAPE');
  let primaryError;
  try{primary=privateVision.read(frame);base=ABCMatte.buildMatte({...frame,...primary,strands:true});}
  catch(e){primaryError=e.message;}
  // Always measure auxiliary detector availability, even where the
  // native capture gate rejects the frame. Never replace that gate.
  for(const [name,g] of [['mirror',{flip:true}],['margin',{pad:36}]]){
   const v=views.viewOf(frame,g);let maps,mapped;
   try{
    maps=privateVision.read(v);mapped=views.invertView(maps,v);
    const overlap=primary?views.overlaps(mapped.face,primary.face):null;
    evidence[name]={status:'FACE',iou:overlap===null?null:Math.round(overlap*1000)/1000};
    if(overlap!==null&&overlap>=.44){aux.push(mapped);mapped=null;}
   }catch(e){evidence[name]={status:'WITHHELD',reason:e.message};}
   finally{v.rgba.fill(0);disposeMaps(maps);disposeMaps(mapped);}
  }
  if(!base)return {status:'RETAKE_REQUIRED',reason:primaryError,evidence};
  const arm=(matte)=>{
  const color=ABCColor.prepareColorFrame(before.data,matte);
  try{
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
   return cases;
  }finally{color.dispose();}
  };
  const arms={baseline:arm(base)};
  if(aux.length===2)for(const [key,restrict] of [['restrict',true],['fusion',false]]){
   const fields=views.fuseViews(primary,aux,base,{restrict});let m;
   try{m=ABCMatte.buildMatte({...frame,...fields,strands:true});arms[key]=arm(m);}
   catch(e){arms[key]={withheld:true,reason:e.message};}
   finally{disposeMaps(fields);ABCMatte.disposeMatte(m);}
  }
  return {status:'REPLAYED',arms,evidence};
 }finally{before.data.fill(0);labels.data.fill(0);ABCMatte.disposeMatte(base);disposeMaps(primary);aux.forEach(disposeMaps);}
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
  console.log(JSON.stringify({id:'ABC-L07-SAME-FRAME-VOTE-13',inputSha256:sha(frozen),swatches,networkRequests:0,
   productionRelease:false,independentReview:false,physicalIphone:false,results},null,2));
 }finally{await browser.close();fs.rmSync(temp,{force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
