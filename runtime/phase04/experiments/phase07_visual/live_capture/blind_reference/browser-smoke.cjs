/** Same offline HTML a reviewer would use. Local public fixtures only. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require(path.join(process.env.ABC_BROWSER_DEPS,'playwright-core'));
const bin=require(path.join(process.env.ABC_BROWSER_DEPS,'@sparticuz/chromium'));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:await bin.executablePath(),args:bin.args});
 try{
  const page=await browser.newPage({viewport:{width:390,height:844},acceptDownloads:true});
  const req=[],err=[];
  page.on('request',r=>{if(/^https?:/.test(r.url()))req.push(r.url());});
  page.on('pageerror',e=>err.push(e.message));
  await page.goto(pathToFileURL(process.env.ABC_REFERENCE_HTML).href);
  await page.locator('#cohort').setInputFiles(process.env.ABC_REFERENCE_COHORT);
  await page.waitForFunction(()=>!document.querySelector('#photo').disabled);
  await page.locator('#photo').setInputFiles(process.env.ABC_BAD_PORTRAIT);
  await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('یکی نیست'));
  assert.equal(await page.locator('#workspace').isHidden(),true);
  await page.locator('#photo').setInputFiles(process.env.ABC_REVIEW_PHOTO);
  await page.locator('#workspace').waitFor({state:'visible'});
  await page.locator('#challenge').fill('1'.repeat(64));
  await page.locator('#plot').click({position:{x:44,y:52}});
  await page.locator('#export').click();
  const result=JSON.parse(await page.locator('#out').inputValue());
  assert.equal(result.schema,'ABC-L07-BLIND-REVIEW-07');
  assert.equal(result.blindToModel,true);
  assert.deepEqual(Object.keys(result).sort(),['blindToModel','caseKey','challenge','cohortSha256','runs','schema','workMode']);
  assert.equal(result.runs.filter(x=>x[0]===1).reduce((sum,r)=>sum+r[1],0),1);
  const download=page.waitForEvent('download');
  await page.locator('#save').click();
  assert.equal((await download).suggestedFilename(),'blind-reference.json');
  await page.locator('#wipe').click();
  assert.equal(await page.locator('#workspace').isHidden(),true);
  assert.equal(await page.locator('#out').inputValue(),'');
  assert.deepEqual(await page.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
  assert.deepEqual(req,[]);assert.deepEqual(err,[]);
  console.log(JSON.stringify({viewport:[390,844],browser:'Chromium',photos:'licensed_public_fixture_only',
   result:'PASS_TECHNICAL_REHEARSAL',physicalIphone:false,independentSignedReviews:0,networkRequests:req.length,
   checks:['locked frame accepted','wrong frame stopped','mark export contains no image','wipe','no storage','no network']},null,2));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
