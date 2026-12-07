(() => {
  const byId=id=>document.getElementById(id);
  const file=byId("file"), palette=byId("variant"), preview=byId("view"), canvas=byId("canvas");
  const config=JSON.parse(byId("data").textContent);
  let pending=0;
  const context=()=>({url:location.href,offline:navigator.onLine===false,visible:document.visibilityState==="visible"});
  const status=(code,text)=>{byId("status").dataset.result=code;byId("status").textContent=text;};
  function clear(){
    canvas.width=1;canvas.height=1;preview.hidden=true;file.value="";
    byId("purge").disabled=true;
    return preview.hidden&&canvas.getContext("2d").getImageData(0,0,1,1).data.every(v=>v===0);
  }
  function paint(rgb,width,height){
    canvas.width=width;canvas.height=height;
    const ctx=canvas.getContext("2d"), frame=ctx.createImageData(width,height);
    for(let i=0;i<width*height;i++){
      frame.data.set(rgb.subarray(i*3,i*3+3),i*4);
      frame.data[i*4+3]=255;
    }
    ctx.putImageData(frame,0,0);frame.data.fill(0);
    preview.hidden=false;byId("purge").disabled=false;
  }
  async function normalize(bytes,shape){
    // No filename, EXIF or source URL is handed to the engine. Reject
    // discrepancies rather than assuming an orientation, alpha or hidden frame.
    let bitmap, scratch, rgba, rgb;
    try{
      bitmap=await createImageBitmap(new Blob([bytes],{type:shape.mime}));
      if(bitmap.width!==shape.width||bitmap.height!==shape.height) throw Error("unexpected decode dimensions");
      scratch=document.createElement("canvas");scratch.width=shape.width;scratch.height=shape.height;
      const ctx=scratch.getContext("2d");ctx.drawImage(bitmap,0,0);
      rgba=ctx.getImageData(0,0,shape.width,shape.height).data;
      rgb=new Uint8Array(shape.width*shape.height*3);
      for(let i=0;i<shape.width*shape.height;i++){
        if(rgba[i*4+3]!==255)throw Error("unsupported transparency");
        rgb.set(rgba.subarray(i*4,i*4+3),i*3);
      }
      return {rgb,width:shape.width,height:shape.height};
    }catch(error){rgb?.fill(0);throw error;}
    finally{rgba?.fill(0);if(scratch){scratch.width=1;scratch.height=1;}bitmap?.close();}
  }
  const hash=async bytes=>[...new Uint8Array(await crypto.subtle.digest("SHA-256",bytes))]
    .map(x=>x.toString(16).padStart(2,"0")).join("");
  const intake=makePrivateIntake({assetIndex:config.assets,context,digest:hash,normalize,
    compute:runTrial,paint,clear});

  function refresh(){
    const {url,offline,visible}=context();
    const allowed=trustedLocalOrigin(url)&&offline&&visible&&crypto.subtle&&typeof createImageBitmap==="function";
    file.disabled=!allowed;palette.disabled=!allowed;
    if(allowed)status("PRIVATE_READY","آزمایشگاه محلی آماده است؛ فقط فایل ساختگیِ تأییدشده را انتخاب کنید.");
    else status("PRIVATE_OFFLINE_REQUIRED","انتخاب فایل قفل است؛ تنها میزبان محلیِ آفلاین و قابل‌مشاهده مجاز است.");
  }
  function stopAndReset(){pending++;intake.purge();refresh();}
  window.addEventListener("online",stopAndReset);
  window.addEventListener("offline",refresh);
  document.addEventListener("visibilitychange",()=>{if(document.hidden)stopAndReset();else refresh();});
  window.addEventListener("pagehide",()=>{pending++;intake.purge();});
  window.addEventListener("pageshow",()=>{pending++;intake.purge();refresh();});
  palette.addEventListener("change",stopAndReset);
  byId("purge").addEventListener("click",()=>{
    stopAndReset();status("LOCAL_PREVIEW_CLEARED","پیش‌نمایش و بافرهای موقت همین صفحه پاک شدند.");
  });
  file.addEventListener("change",async()=>{
    const selected=file.files?.[0],ticket=++pending;
    file.value="";
    if(!selected)return;
    status("RUNNING","در حال بررسی فایل ساختگی روی همین دستگاه…");
    const result=await intake.open(selected,{variant:palette.value});
    if(ticket!==pending)return;
    const success=result.status==="LOCAL_SYNTHETIC_PREVIEW";
    status(result.status,success?"پیش‌نمایش ساختگی روی دستگاه ساخته شد؛ قفل‌ها دست‌نخورده‌اند."
      :"فایل یا شرایط آزمون پذیرفته نشد. پیش‌نمایشی ذخیره یا نمایش داده نشد.");
  });
  refresh();
})();
