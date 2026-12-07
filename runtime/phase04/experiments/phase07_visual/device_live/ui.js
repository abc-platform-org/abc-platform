if(typeof document!=="undefined"){
  const $=id=>document.getElementById(id),pack=JSON.parse($("data").textContent);
  const prep=$("prepare"),run=$("run"),clear=$("clear"),status=$("status"),canvas=$("canvas");
  const online=()=>navigator.onLine!==false;
  const visible=()=>!document.hidden;
  const isPreviewHarness=false; // true only in separately assembled local QA harness
  const canRun=()=>window.isSecureContext&&(!online()||isPreviewHarness)&&visible()&&!!models;
  const selection={};
  let models=null,visual=null,report=null,seq=0,busy=false,loading=false,controller=null;
  $("version").textContent=pack.version;
  const defaultStatus=()=>models?
    (canRun()?"آمادهٔ اجرای تشخیص آفلاین.":"حالت پرواز را روشن و وای‌فای را خاموش کن؛ همین صفحه را تازه نکن."):
    "با اینترنت «آماده‌سازی مدل‌ها» را بزن. حدود ۲۸ مگابایت دریافت می‌شود.";
  function controls(){prep.disabled=!!models||loading||!online();run.disabled=busy||!canRun();}
  function reset(message){
    seq++;busy=false;report=null;LiveRuntime.clear([visual?.before,visual?.after]);visual=null;
    canvas.width=canvas.height=1;$("visual").hidden=true;$("report").hidden=true;
    $("checks").replaceChildren();$("receipt").value="";clear.disabled=true;
    for(const key of Object.keys(selection))delete selection[key];
    for(const sel of $("ratings").querySelectorAll("select"))sel.value="";
    if(!loading||message)status.textContent=message??defaultStatus();
    controls();
  }
  function receipt(){
    if(!report)return;
    $("receipt").value=JSON.stringify({...report,offline_observed:!online(),
      local_preview_harness:isPreviewHarness,view:{width:window.innerWidth,height:window.innerHeight},
      owner_visual_observation:Object.keys(selection).length?{...selection}:null},null,2);
  }
  for(const [key,label] of [["crown_roots","تاج و ریشه"],["both_sides","دو کناره"],["ends","نوک مو"],["face_boundary","مرز دور صورت"]]){
    const wrapper=document.createElement("label");wrapper.textContent=label;
    const select=document.createElement("select");
    for(const [value,text] of [["","بررسی نشده"],["looks_natural","طبیعی است"],["needs_work","نیاز به اصلاح"]]){
      const option=document.createElement("option");option.value=value;option.textContent=text;select.append(option);
    }
    select.addEventListener("change",()=>{if(select.value)selection[key]=select.value;else delete selection[key];receipt();});
    wrapper.append(select);$("ratings").append(wrapper);
  }
  function paint(first){
    if(!canRun()||!visual)return;
    canvas.width=visual.width;canvas.height=visual.height;
    const frame=LiveRuntime.rgba(first?visual.before:visual.after,visual.width,visual.height);
    try{canvas.getContext("2d").putImageData(frame,0,0);}
    finally{frame.data.fill(0);}
    $("before").setAttribute("aria-pressed",String(first));$("after").setAttribute("aria-pressed",String(!first));
    $("view-label").textContent=first?"قبل کامل":"بعد کامل";
  }
  prep.addEventListener("click",async()=>{
    if(loading||models||!online())return;
    loading=true;controls();controller=new AbortController();
    const id=setTimeout(()=>controller?.abort(),120000);
    status.textContent="در حال دریافت و بررسی فایل مدل‌ها…";
    try{models=await LiveRuntime.prepare(pack,controller.signal);status.textContent=defaultStatus();}
    catch(e){status.textContent="مدل‌ها آماده نشدند. اتصال را بررسی کن و دوباره «آماده‌سازی مدل‌ها» را بزن.";
      $("checks").textContent=String(e.message).slice(0,140);}
    finally{loading=false;clearTimeout(id);controller=null;controls();}
  });
  run.addEventListener("click",async()=>{
    if(!canRun()||busy)return;
    reset();busy=true;controls();const own=seq;
    status.textContent="در حال تشخیص زندهٔ مو…";
    try{
      const r=await LiveRuntime.run(pack,models,()=>own===seq&&canRun());
      if(own!==seq||!canRun()){LiveRuntime.clear([r.visual?.before,r.visual?.after]);return;}
      report=r.report;visual=r.visual;
      status.textContent=report.technical_result==="LIVE_INFERENCE_PASS"?
        "تشخیص زنده اجرا شد. پذیرش ظاهر و استفادهٔ واقعی جداست.":"کنترل اجرای مدل نگذشت؛ پیش‌نمایش نمایش داده نشد.";
      for(const row of report.rows){
        const li=document.createElement("li");
        const name={light:"موی روشن",curl:"موی فر",fringe:"خط رویش نامنظم","portrait-fixture":"چهرهٔ مرجع",blank:"کنترل بدون چهره"}[row.fixture]??"نمونه";
        li.textContent=name+" · "+(row.render_status==="REVIEW_ONLY"?"فقط قابل بازبینی":"بدون پیش‌نمایش");$("checks").append(li);
      }
      receipt();$("report").hidden=false;clear.disabled=false;
      if(visual){$("visual").hidden=false;paint(false);}
    }catch(e){if(own===seq)reset("تشخیص متوقف شد؛ پیش‌نمایشی باقی نماند. "+String(e.message).slice(0,70));}
    finally{if(own===seq){busy=false;controls();}}
  });
  clear.addEventListener("click",()=>reset("پیش‌نمایش و رسید پاک شد."));
  $("before").addEventListener("click",()=>paint(true));$("after").addEventListener("click",()=>paint(false));
  $("select").addEventListener("click",()=>{$("receipt").focus();$("receipt").select();});
  for(const t of ["online","offline"])window.addEventListener(t,()=>reset());
  document.addEventListener("visibilitychange",()=>reset());
  window.addEventListener("pagehide",()=>{controller?.abort();models?.close();models=null;reset();});
  reset();
}
