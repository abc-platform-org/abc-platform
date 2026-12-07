(() => {
  const id=x=>document.getElementById(x), button=id("run"), canvas=id("preview"), view=id("view");
  const pack=JSON.parse(id("data").textContent);
  const say=(text,kind="")=>{id("status").textContent=text;id("status").dataset.kind=kind;};
  const clear=()=>{
    canvas.width=1;
    canvas.height=1;
    view.hidden=true;
    return canvas.getContext("2d").getImageData(0,0,1,1).data.every(value=>value===0)&&view.hidden;
  };
  const draw=(rgb,w,h)=>{
    canvas.width=w;canvas.height=h;
    const ctx=canvas.getContext("2d"), frame=ctx.createImageData(w,h);
    for(let i=0;i<w*h;i++){frame.data.set(rgb.subarray(3*i,3*i+3),4*i);frame.data[4*i+3]=255;}
    ctx.putImageData(frame,0,0);
    frame.data.fill(0);
    view.hidden=false;
  };
  const fileFactory=fixture=>{
    const raw=Uint8Array.from(atob(fixture.rgb_b64),c=>c.charCodeAt(0));
    try{return new File([raw],"abc-generated-fixture.rgb",{type:"application/octet-stream"});}
    finally{raw.fill(0);}
  };
  function fresh(readFile=file=>file.arrayBuffer().then(buffer=>new Uint8Array(buffer))){
    return makeRehearsal({fixtures:pack.cases,makeFile:fileFactory,
      compute:(fixture,rgb)=>runTrial({...fixture,rgb,variant:"COPPER"}),read:readFile,draw,clear});
  }
  const active=fresh();
  let connectedDuringTest=false;
  let running=false;
  window.addEventListener("online",()=>{if(running)connectedDuringTest=true;});
  window.addEventListener("pagehide",()=>active.purge());
  window.addEventListener("pageshow",event=>{if(event.persisted){active.purge();id("receipt").value="";}});

  async function cancellationCheck(){
    let resolveRead;
    const waiting=new Promise(resolve=>{resolveRead=resolve;});
    const rehearsal=fresh(()=>waiting);
    const inFlight=rehearsal.run("CROP-DARK-SHADE-TEAL");
    const cleaned=rehearsal.purge();
    const late=new Uint8Array([1,2,3,4]);
    resolveRead(late);
    const done=await inFlight;
    return done.status==="STALE_DROPPED"&&late.every(x=>x===0)&&cleaned.display_cleared&&!rehearsal.hasActive();
  }

  button.addEventListener("click",async()=>{
    button.disabled=true;
    id("receipt").value="";
    connectedDuringTest=false;
    running=true;
    const startedOffline=navigator.onLine===false;
    const resourcesAtStart=performance.getEntriesByType("resource").length;
    say("نمونهٔ ساختگی در حافظهٔ همین صفحه در حال بررسی است…");
    try{
      const good=await active.run("CROP-DARK-SHADE-TEAL");
      const seen=!view.hidden&&canvas.width>1;
      const cleanup=active.purge();
      const bad=await active.run("ORIGINAL_157");
      const noAdversarialImage=view.hidden&&!active.hasActive();
      const stale=await cancellationCheck();
      const newResources=performance.getEntriesByType("resource").length-resourcesAtStart;
      const check=newResources===0&&good.status==="PAINTED_SYNTHETIC"&&good.outside===0&&good.protected===0
        &&seen&&cleanup.working_input_zero&&cleanup.working_output_zero&&cleanup.synthetic_file_reference_released
        &&cleanup.display_cleared&&!cleanup.active_after
        &&bad.status==="BLOCKED_NO_OUTPUT"&&noAdversarialImage&&stale;
      const offline=startedOffline&&!connectedDuringTest&&navigator.onLine===false;
      const result=check?(offline?"OFFLINE_PRIVACY_REHEARSAL_PASS":"LIFECYCLE_PASS_OFFLINE_NOT_OBSERVED"):"PRIVACY_REHEARSAL_FAIL";
      id("receipt").value=JSON.stringify({version:pack.version,scope:"SYNTHETIC_APP_OWNED_MEMORY_ONLY",
        result,offline_observed:offline,observed_resource_loads_during_run:newResources,painted_and_locked:seen&&good.outside===0&&good.protected===0,
        cleanup,negative_no_preview:noAdversarialImage,late_result_discarded:stale,
        real_media_ingest_authorized:false,phase_07_accepted:false},null,2);
      say(offline&&check?"تمرین آفلاین موفق شد؛ پیش‌نمایش موقت پاک شد و نتیجهٔ دیررس برنگشت."
        :check?"پاک‌سازی محلی موفق شد، ولی مرورگر حالت آفلاین را تأیید نکرد."
         :"تمرین مطابق معیار نبود. برای عکس واقعی ادامه ندهید.",offline&&check?"good":"hold");
    }catch{
      active.purge();
      say("تمرین روی این دستگاه کامل نشد. هیچ عکس واقعی وارد نکنید.","hold");
    }finally{
      running=false;button.disabled=false;
    }
  });
  clear();
  button.disabled=false;
  say("صفحه آماده است. برای شاهد آفلاین، اینترنت را قطع کن و تمرین را اجرا کن.");
})();
