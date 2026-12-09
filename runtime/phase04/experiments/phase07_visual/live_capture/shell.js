/* Strict local capture shell. No image output or production authorization. */
(() => {
'use strict';
const $=id=>document.getElementById(id);
let ready=null, vision=null, stream=null, ticket=null, gen=0, timer=null, openedAt=0, busy=false;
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
 $('fresh').disabled=!active;
 $('capture').disabled=!active||!stream||$('view').readyState<2;
}
function clearReport(){$('report').textContent='';$('report').hidden=true;}
function cancel(message){
 gen++;ticket=null;openedAt=0;busy=false;
 clearTimer();session.cancel();releaseCamera();$('fresh').value='';
 clearReport();controls();if(message)say(message);
}
const session=ABCSession.createLiveCaptureSession({analyze:async(frame,{signal})=>{
 const start=performance.now();
 let model=null,mat=null;
 const metrics=(reason,core=0,unknown=0)=>({decision:'WITHHELD',reason,elapsedMs:Math.round(performance.now()-start),
                                          leftProtected:true,corePixels:core,uncertainPixels:unknown});
 if(!vision||signal.aborted)return metrics('RETAKE_REQUIRED');
 try{
  model=vision.read(frame);
  if(signal.aborted)return metrics('RETAKE_REQUIRED');
  mat=ABCMatte.buildMatte({...frame,...model});
  return metrics('QUALITY_VALIDATION_PENDING',mat.corePixels,mat.uncertainPixels);
 }catch(e){
  const reason=REPORT_REASONS.has(e?.message)?e.message:
    e?.message==='UNRESOLVED_HAIR_OR_SKIN'?'NO_RELIABLE_HAIR_CORE':'RETAKE_REQUIRED';
  return metrics(reason);
 }finally{
  if(model)for(const key of ['hair','skin','other'])model[key].fill(0);
  ABCMatte.disposeMatte(mat);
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
 $('fresh').value='';controls();clearReport();say('عکس همین جلسه روی دستگاه بررسی می‌شود…');
 const report=await session.submit(tok,frame);
 if(gen!==g||!$('consent').checked)return;
 busy=false;
 $('report').textContent=JSON.stringify(report,null,2);$('report').hidden=false;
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
  if(gen===g&&ticket)say('دوربین در دسترس نیست. فقط فایل همین جلسه را می‌توان انتخاب کرد.');
 }finally{controls();}
};
$('capture').onclick=()=>{
 if(!ticket||busy||!stream||$('view').readyState<2)return;
 const g=gen;const v=$('view');const capturedAt=Date.now();
 try{void deliver(g,{...raster(v,v.videoWidth,v.videoHeight),source:'live-camera',capturedAt});}
 catch{cancel('این قاب قابل خواندن نبود. یک عکس واضح‌تر بگیر.');}
};
$('fresh').onchange=async()=>{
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
