/* One camera capture; private-review output is compile-time opt-in. No production authorization. */
(() => {
'use strict';
const $=id=>document.getElementById(id);
let ready=null, vision=null, stream=null, ticket=null, gen=0, timer=null, openedAt=0, busy=false;
const reviewBuild=ABC_PRIVATE_REVIEW===true;
let review=null,reviewTimer=null,showAfter=true,zoom=false;
const presetTargets=Object.freeze({'ash-brown':'#654C41',espresso:'#332320',copper:'#A84C25',plum:'#653856'});
if(reviewBuild){
 $('mode').textContent='نسخهٔ آزمون خصوصی. پیش‌نمایش روی همان عکس تازه و همین دستگاه ساخته می‌شود؛ برای مشتری فعال نیست.';
 $('palette').hidden=false;$('file-path').hidden=true;$('file-note').hidden=true;
}
function clearPreview(){
 clearTimeout(reviewTimer);reviewTimer=null;
 review?.original.fill(0);review?.result.fill(0);review?.color.dispose();review=null;
 const c=$('comparison');c.width=c.height=1;$('review').hidden=true;
}
function display(){
 if(!review||document.hidden||!$('consent').checked)return;
 const {original,result,width:w,height:h,face:f}=review;
 const c=$('comparison'),src=document.createElement('canvas');
 src.width=w;src.height=h;
 try{
  src.getContext('2d').putImageData(new ImageData(showAfter?result:original,w,h),0,0);
  const x=zoom?Math.max(0,Math.floor(f.x-.27*f.width)):0;
  const y=zoom?Math.max(0,Math.floor(f.y-.45*f.height)):0;
  const right=zoom?Math.min(w,Math.ceil(f.x+1.27*f.width)):w;
  const lower=zoom?Math.min(h,Math.ceil(f.y+.42*f.height)):h;
  c.width=right-x;c.height=lower-y;
  c.getContext('2d').drawImage(src,x,y,c.width,c.height,0,0,c.width,c.height);
  $('before').setAttribute('aria-pressed',String(!showAfter));
  $('after').setAttribute('aria-pressed',String(showAfter));
  $('detail').setAttribute('aria-pressed',String(zoom));
 }finally{src.width=src.height=1;}
}
$('before').onclick=()=>{showAfter=false;display();};
$('after').onclick=()=>{showAfter=true;display();};
$('detail').onclick=()=>{zoom=!zoom;display();};
function recolor(){
 if(!reviewBuild||!review||busy||ticket||document.hidden||!$('consent').checked)return;
 try{
  const next=review.color.render($('custom-shade').value);
  review.result.fill(0);review.result=next.pixels;showAfter=true;display();
 }catch{cancel('پیش‌نمایش این رنگ در دسترس نیست.');}
}
$('shade').onchange=()=>{
 $('custom-shade').value=presetTargets[$('shade').value];
 recolor();
};
$('custom-shade').onchange=recolor;
const REPORT_REASONS=new Set(['QUALITY_VALIDATION_PENDING','RETAKE_REQUIRED','NO_RELIABLE_FACE',
 'FACE_TOO_DISTANT_FOR_STRANDS','NO_RELIABLE_HAIR_CORE','MULTIPLE_RELIABLE_FACES']);
const say=s=>{$('status').textContent=s;};
const clearTimer=()=>{if(timer){clearTimeout(timer);timer=null;}};
function releaseCamera(){
 if(stream){for(const t of stream.getTracks())t.stop();stream=null;}
 $('view').pause();$('view').srcObject=null;$('view').hidden=true;
}
function controls(){
 const active=!!ticket&&!busy&&$('consent').checked;
 $('begin').disabled=!vision||!$('consent').checked||busy;
 $('fresh').disabled=!active||reviewBuild;
 $('shade').disabled=!!ticket||busy;
 $('custom-shade').disabled=!!ticket||busy;
 $('capture').disabled=!active||!stream||$('view').readyState<2;
}
function clearReport(){$('report').textContent='';$('report').hidden=true;}
function cancel(message){
 gen++;ticket=null;openedAt=0;busy=false;
 clearTimer();session.cancel();releaseCamera();$('fresh').value='';
 clearReport();clearPreview();controls();if(message)say(message);
}
const session=ABCSession.createLiveCaptureSession({analyze:async(frame,{signal})=>{
 const start=performance.now();
 let model=null,mat=null,color=null;
 const metrics=(reason,core=0,unknown=0)=>({decision:'WITHHELD',reason,elapsedMs:Math.round(performance.now()-start),
                                          leftProtected:true,corePixels:core,uncertainPixels:unknown});
 const g=gen;const shade=$('custom-shade').value;
 if(!vision||signal.aborted)return metrics('RETAKE_REQUIRED');
 try{
  model=vision.read(frame);
  if(signal.aborted)return metrics('RETAKE_REQUIRED');
  mat=ABCMatte.buildMatte({...frame,...model,strands:reviewBuild});
  if(reviewBuild){
   // Screen excessive ambiguous area, not the ratio of area to the much
   // thinner strand traces. This is a reviewer-intake guard, not a quality gate.
   if(mat.corePixels<.018*frame.width*frame.height||
       mat.matteBoundary<12||mat.uncertainPixels>.12*mat.corePixels)
    return metrics('RETAKE_REQUIRED',mat.corePixels,mat.uncertainPixels);
   color=ABCColor.prepareColorFrame(frame.rgba,mat);
   const rendered=color.render(shade);
   if(signal.aborted||gen!==g||document.hidden||!$('consent').checked||
       performance.now()-start>14000||rendered.changedPixels<150){
    rendered.pixels.fill(0);return metrics('RETAKE_REQUIRED');
   }
   // Neither raster leaves this closure or enters the metrics-only receipt.
   // The verified capture result below still must allow the canvas handoff.
   review={original:new Uint8ClampedArray(frame.rgba),result:rendered.pixels,
           width:frame.width,height:frame.height,face:model.face,color};
   color=null; // review owns it until consent withdrawal, expiry, or recapture.
  }
  return metrics('QUALITY_VALIDATION_PENDING',mat.corePixels,mat.uncertainPixels);
 }catch(e){
  const reason=REPORT_REASONS.has(e?.message)?e.message:
    e?.message==='UNRESOLVED_HAIR_OR_SKIN'?'NO_RELIABLE_HAIR_CORE':'RETAKE_REQUIRED';
  return metrics(reason);
 }finally{
  if(model)for(const key of ['hair','skin','other'])model[key].fill(0);
  ABCMatte.disposeMatte(mat);color?.dispose();
 }
}});
function raster(src,width,height){
 if(!Number.isInteger(width)||!Number.isInteger(height)||Math.min(width,height)<128||width*height>38_000_000)
  throw Error('local_raster_bounds');
 const factor=Math.min(1,768/Math.max(width,height)), tmp=document.createElement('canvas');
 tmp.width=Math.round(width*factor);tmp.height=Math.round(height*factor);
 try{
  const c=tmp.getContext('2d',{willReadFrequently:true});c.drawImage(src,0,0,tmp.width,tmp.height);
  const j=c.getImageData(0,0,tmp.width,tmp.height);
  return {rgba:j.data,width:tmp.width,height:tmp.height};
 }finally{tmp.width=tmp.height=1;}
}
async function deliver(g,frame){
 if(gen!==g||!ticket||!$('consent').checked){frame.rgba.fill(0);return;}
 const tok=ticket;ticket=null;busy=true;clearTimer();releaseCamera();
 $('fresh').value='';controls();clearReport();clearPreview();say('عکس همین جلسه روی دستگاه بررسی می‌شود…');
 const report=await session.submit(tok,frame);
 if(gen!==g||!$('consent').checked)return;
 busy=false;
 $('report').textContent=JSON.stringify(report,null,2);$('report').hidden=false;
 if(reviewBuild&&review&&report.captureAccepted&&report.analysisExecuted&&
    report.reason==='QUALITY_VALIDATION_PENDING'){
  showAfter=true;zoom=false;
  try{display();}catch{clearPreview();}
  if(review){
   $('review').hidden=false;
   $('report').textContent=JSON.stringify({...report,recolorExecuted:true,privateReviewOnly:true},null,2);
   reviewTimer=setTimeout(()=>cancel('مهلت بازبینی تمام شد و تصویر پاک شد.'),120000);
   say('نمونهٔ رنگی خصوصی آماده است. تصویر کامل و خط مو را مقایسه کن.');
   controls();return;
  }
 }
 clearPreview();
 if(reviewBuild&&report.analysisExecuted){
  say('مو از پوست با اطمینان کافی جدا نشد. با نور یکنواخت و خط رویش واضح، عکس تازه بگیر.');
  controls();return;
 }
 say(report.analysisExecuted?'بررسی محلی انجام شد؛ پیش‌نمایش رنگی برای مشتری تأیید نشده است.':
     'این عکس پذیرفته نشد. برای ثبت دوباره، یک جلسهٔ تازه آغاز کن.');
 controls();
}
$('prepare').onclick=async()=>{
 if(ready)return;
 const g=gen;$('prepare').disabled=true;say('مدل از فایل همین صفحه آماده می‌شود؛ شبکه استفاده نمی‌شود.');
 ready=ABCVision.createVision(JSON.parse($('local-assets').textContent));
 try{
  vision=await ready;
  if(gen===g)say('مدل محلی آماده است. پس از رضایت، دوربین را باز کن.');
 }catch{
  ready=null;$('prepare').disabled=false;
  if(gen===g)say('این مرورگر مدل محلی را آماده نکرد. هیچ تصویری پردازش نشده است.');
 }finally{controls();}
};
$('begin').onclick=async()=>{
 if(!vision||!$('consent').checked||busy)return;
 cancel();
 const g=gen;
 ticket=session.arm({adult:true,privateLocal:true,noTraining:true});openedAt=Date.now();
 timer=setTimeout(()=>{if(gen===g&&ticket)cancel('فرصت ثبت تمام شد. در صورت نیاز دوباره آغاز کن.');},20000);
 controls();say('در حال باز کردن دوربین. صورت، خط رویش و نوک مو را در قاب نگه دار.');
 try{
  const s=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
  if(gen!==g||!ticket||!$('consent').checked){s.getTracks().forEach(t=>t.stop());return;}
  stream=s;$('view').srcObject=s;$('view').hidden=false;await $('view').play();
 }catch{
  if(gen===g&&ticket)say('دوربین در دسترس نیست. مجوز دوربین مرورگر را بررسی کن.');
 }finally{controls();}
};
$('capture').onclick=()=>{
 if(!ticket||busy||!stream||$('view').readyState<2)return;
 const g=gen;const v=$('view');const capturedAt=Date.now();
 try{void deliver(g,{...raster(v,v.videoWidth,v.videoHeight),source:'live-camera',capturedAt});}
 catch{cancel('این قاب قابل خواندن نبود. یک عکس واضح‌تر بگیر.');}
};
$('fresh').onchange=async()=>{
 if(reviewBuild)return;
 const f=$('fresh').files[0];const g=gen;
 if(!ticket||busy||!f)return;
 if(f.lastModified<openedAt||Date.now()-f.lastModified>20000||f.size>20*1024*1024||
  !/^image\/(jpeg|png|heic|heif)$/.test(f.type)){
  cancel('فایل قدیمی یا نامعتبر است. فقط عکس همین جلسه پذیرفته می‌شود.');return;
 }
 let bm;
 try{
  bm=await createImageBitmap(f,{imageOrientation:'from-image'});
  if(gen!==g||!ticket)return;
  const frame=raster(bm,bm.width,bm.height);
  await deliver(g,{...frame,source:'fresh-file',capturedAt:Date.now(),lastModified:f.lastModified,operatorConfirmedFresh:true});
 }catch{
  if(gen===g)cancel('فایل را نتوانستم محلی باز کنم. JPEG یا PNG همین جلسه را انتخاب کن.');
 }finally{bm?.close();}
};
$('view').addEventListener('loadeddata',controls);
$('reset').onclick=()=>cancel('دوربین و بررسی محلی متوقف شدند.');
$('consent').onchange=()=>{if(!$('consent').checked)cancel('رضایت پس گرفته شد؛ بررسی و دوربین متوقف شدند.');controls();};
document.addEventListener('visibilitychange',()=>{if(document.hidden)cancel('جلسه با خروج از صفحه متوقف شد.');});
window.addEventListener('pagehide',()=>{cancel();vision?.close();vision=null;ready=null;});
controls();
})();
