/* Headless browser acceptance using one operator-provided, licensed fake-camera
 * video only. No actual camera/device or person is enrolled by this test. */
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const dep=process.env.ABC_BROWSER_DEPS||'/tmp/abc-live-browser/node_modules';
const {chromium}=require(path.join(dep,'playwright-core'));
const executable=require(path.join(dep,'@sparticuz/chromium'));

(async()=>{
 const html=process.env.ABC_LIVE_CAPTURE_HTML, clip=process.env.ABC_CAMERA_Y4M;
 if(!html||!clip||!fs.existsSync(html)||!fs.existsSync(clip))throw Error('provide compiled HTML and a separately authorized Y4M fixture');
 const browser=await chromium.launch({executablePath:await executable.executablePath(),headless:true,
  args:executable.args.filter(x=>!x.includes('disable-webgl')).concat(['--use-angle=swiftshader','--enable-webgl','--enable-unsafe-swiftshader',
  '--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream','--use-file-for-fake-video-capture='+clip])});
 try{
  const page=await browser.newPage({viewport:{width:390,height:844}});
  const net=[],err=[];
  await page.route(/^https?:/,(route)=>{net.push(route.request().url());return route.abort();});
  page.on('pageerror',e=>err.push(e.message));
  await page.goto(pathToFileURL(path.resolve(html)).href,{waitUntil:'load',timeout:90000});
  assert.equal(await page.locator('#begin').isDisabled(),true);
  await page.locator('#prepare').click();
  await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('مدل محلی آماده است'));
  assert.equal(await page.locator('#begin').isDisabled(),true);
  await page.locator('#consent').check();
  await page.locator('#begin').click();
  await page.waitForFunction(()=>!document.querySelector('#capture').disabled);
  await page.locator('#capture').click();
  await page.locator('#report').waitFor({state:'visible',timeout:30000});
  const q=JSON.parse(await page.locator('#report').textContent());
  assert.equal(q.captureAccepted,true); assert.equal(q.analysisExecuted,true);
  const expected=process.env.ABC_EXPECT_CAMERA_RESULT||'intake-only';
  console.error(JSON.stringify(q));
  const rendered=expected==='render'||(expected==='observe'&&q.recolorExecuted);
  assert.equal(q.decision,'WITHHELD');assert.equal(q.releaseAccepted,false);
  const review=page.locator('#review');
  let targetSwitches=0;
  if(rendered){
   assert.equal(q.recolorExecuted,true);assert.equal(q.privateReviewOnly,true);
   assert.equal(q.reason,'QUALITY_VALIDATION_PENDING');
   assert.equal(await review.isVisible(),true);
   const read=()=>page.locator('#comparison').evaluate(c=>{
    const data=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
    // Return a signature only, not the source or recolored frame.
    let hash=2166136261;
    for(const v of data)hash=Math.imul(hash^v,16777619);
    return [c.width,c.height,hash];
   });
   const color=await read();await page.locator('#before').click();const original=await read();
   assert.notEqual(color[2],original[2]);
   await page.locator('#after').click();
   const switchTo=async swatch=>{
    await page.locator('#custom-shade').fill(swatch);
    return (await read())[2];
   };
   const plum=await switchTo('#6844B4'),teal=await switchTo('#037C70');
   assert.notEqual(plum,teal);assert.notEqual(teal,color[2]);assert.notEqual(teal,original[2]);
   assert.equal(await switchTo('#654c41'),color[2]); // deterministic rerender of the same frame
   targetSwitches=3;
   await page.locator('#before').click();assert.deepEqual(await read(),original);
   assert.equal(await page.locator('#view').evaluate(x=>x.srcObject===null),true);
   { const note=JSON.parse(await page.locator('#report').textContent());
    assert.deepEqual(note,q); } // changes do not rerun or mutate the capture receipt
   await page.locator('#detail').click();assert.ok((await read())[0]<original[0]);
   await page.locator('#after').click();assert.equal(await page.locator('#after').getAttribute('aria-pressed'),'true');
  }else{
   assert.equal(q.recolorExecuted,false);assert.equal(await review.isHidden(),true);
   if(expected==='intake-only'){assert.equal(q.reason,'QUALITY_VALIDATION_PENDING');assert.ok(q.corePixels>100);}
   else if(expected==='retake')assert.notEqual(q.reason,'QUALITY_VALIDATION_PENDING');
  }
  assert.equal(await page.locator('#view').evaluate(x=>x.srcObject===null),true);
  if(!rendered)assert.equal(await page.locator('#comparison').evaluate(c=>c.width*c.height),1);
  await page.locator('#consent').uncheck();
  assert.equal(await page.locator('#report').isHidden(),true);
  assert.equal(await review.isHidden(),true);
  assert.equal(await page.locator('#comparison').evaluate(c=>c.width*c.height),1);
  assert.equal(await page.locator('#begin').isDisabled(),true);
  assert.equal(await page.locator('#capture').isDisabled(),true);
  assert.deepEqual(net,[]);assert.deepEqual(err,[]);
  const storage=await page.evaluate(()=>({local:localStorage.length,session:sessionStorage.length}));
  assert.deepEqual(storage,{local:0,session:0});
  console.log(JSON.stringify({viewport:[390,844],capture_source:'BROWSER_FAKE_CAMERA_PUBLIC_FIXTURE',physical_iphone:false,
    requests:net.length,storage,checks:expected,targetSwitches,details:q},null,2));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
