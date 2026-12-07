(() => {
  const node=id=>document.getElementById(id);
  const pack=JSON.parse(node("data").textContent);
  const locks=[node("run"),node("suite"),node("case"),node("variant"),node("guides")];
  const format=new Intl.NumberFormat("fa",{maximumFractionDigits:1});
  const caseNames={ "CROP-DARK-SHADE-TEAL":"نمونهٔ اول", "FRINGE-SILVER-MIXED-LILAC":"نمونهٔ دوم",
    ORIGINAL_157:"شیء هم‌رنگ چسبیده",BROAD_RIGHT:"اتصال پهن",MISSING_CONTOUR:"بدون مرز مستقل" };
  let guides=false;
  const decode=item=>Uint8Array.from(atob(item.rgb_b64),c=>c.charCodeAt(0));
  function message(text,state=""){ node("status").textContent=text; node("status").dataset.kind=state; }
  function draw(canvas,rgb,w,h){
    canvas.width=w; canvas.height=h;
    const ctx=canvas.getContext("2d"), frame=ctx.createImageData(w,h);
    for(let i=0;i<w*h;i++){
      frame.data.set(rgb.subarray(3*i,3*i+3),4*i);
      frame.data[4*i+3]=255;
    }
    ctx.putImageData(frame,0,0);
    return ctx;
  }

  function paintOriginal(){
    const item=pack.cases[node("case").value];
    const ctx=draw(node("source"),decode(item),item.width,item.height);
    if(!guides) return;
    const g=item.guidance;
    ctx.lineWidth=1.4;
    ctx.strokeStyle="#ffe09e";
    if(g.independent_contour.length){
      ctx.beginPath();
      g.independent_contour.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));
      ctx.closePath(); ctx.stroke();
    }
    ctx.strokeStyle="#f8f4ff";
    for(const [l,t,r,b] of g.locks) ctx.strokeRect(l,t,r-l,b-t);
    ctx.fillStyle="#94e9bf";
    for(const [x,y] of g.hair_points) ctx.fillRect(x-1,y-1,3,3);
  }

  async function digest(pixels,w,h){
    const data=new Uint8Array(8+pixels.length);
    const header=new DataView(data.buffer);
    header.setUint32(0,w);header.setUint32(4,h);data.set(pixels,8);
    const hash=await crypto.subtle.digest("SHA-256",data);
    return [...new Uint8Array(hash)].map(v=>v.toString(16).padStart(2,"0")).join("");
  }

  async function run(item,variant){
    const rgb=decode(item), start=performance.now();
    const outcome=runTrial({...item,rgb,variant});
    const compute=performance.now()-start;
    const expected=item.expected[variant], check=performance.now();
    const hash=outcome.pixels?await digest(outcome.pixels,item.width,item.height):null;
    const parity=outcome.status===expected.status&&outcome.reason===expected.reason
      && hash===expected.digest && (outcome.audit?.changed_inside??0)===expected.changed_inside;
    const matches=parity&&(!outcome.pixels||(outcome.audit?.passed===true));
    return {outcome,row:{case:item.key,variant,status:outcome.status,reason:outcome.reason,
      pinned_python_match:matches,computed_ms:Math.round(compute*10)/10,
      reference_check_ms:Math.round((performance.now()-check)*10)/10,
      counters:outcome.audit??null,output_pixel_digest:hash}};
  }

  function reset() {
    node("after").hidden=true;
    node("preview").width=128; // A stale frame must not reappear under a new decision.
    node("receipt").value="";
    node("results").replaceChildren();
  }
  function presentRows(rows){
    node("results").replaceChildren(...rows.map(row=>{
      const li=document.createElement("li");
      const status=!row.pinned_python_match?"اختلاف با مرجع":row.status==="REVIEW_ONLY"?"ساخته و کنترل شد":"درست متوقف شد";
      li.textContent=caseNames[row.case]+" · "+(row.variant==="COPPER"?"مسی":"خاکستری")+" · "+status
        +" · "+format.format(row.computed_ms)+" میلی‌ثانیه";
      return li;
    }));
    const match=rows.every(r=>r.pinned_python_match);
    node("receipt").value=JSON.stringify({version:pack.version,scope:"BROWSER_LIVE_SYNTHETIC_COLOR_TRIAL",
      result:match?"LIVE_PROBE_PASS":"LIVE_PROBE_FAIL",rows,customer_release_authorized:false},null,2);
    return match;
  }

  async function execute(all){
    locks.forEach(control=>{control.disabled=true;});
    reset();
    message("در حال پردازش محلی روی همین دستگاه…");
    try{
      if(!crypto.subtle) throw new Error("digest unavailable");
      const rows=[];
      if(all){
        for(const item of Object.values(pack.cases)){
          for(const variant of Object.keys(item.expected)) rows.push((await run(item,variant)).row);
        }
        const match=presentRows(rows);
        message(match?"۱۰ بررسی زنده مطابق انتظار بود: ۴ پیش‌نمایش ساخته شد و ۶ حالت بدون تصویر متوقف شد."
          :"دست‌کم یک بررسی با مرجع فرق داشت؛ رسید پایین صفحه آماده است.",match?"good":"blocked");
      }else{
        const item=pack.cases[node("case").value];
        const result=await run(item,node("variant").value);
        const match=presentRows([result.row]);
        if(match&&result.outcome.status==="REVIEW_ONLY"){
          draw(node("preview"),result.outcome.pixels,item.width,item.height);
          node("after").hidden=false;
          message("نتیجه روی دستگاه ساخته شد؛ بیرون مرز و نواحی قفل‌شده دست‌نخورده‌اند.","good");
        }else{
          message(match?"شرط مرز برقرار نبود. هیچ پیش‌نمایشی ساخته نشد.":"نتیجه با مرجع فرق داشت و نمایش داده نشد.","blocked");
        }
      }
    }catch{
      reset();
      message("آزمون در این مرورگر کامل نشد؛ هیچ نتیجه‌ای پذیرفته نیست.","blocked");
    }finally{
      locks.forEach(control=>{control.disabled=false;});
    }
  }
  node("suite").addEventListener("click",()=>execute(true));
  node("run").addEventListener("click",()=>execute(false));
  for(const control of [node("case"),node("variant")]) control.addEventListener("change",()=>{
    reset(); paintOriginal(); message("آماده است. پردازش یا اجرای همهٔ آزمون‌ها را بزنید.");
  });
  node("guides").addEventListener("click",()=>{
    guides=!guides; node("guides").setAttribute("aria-pressed",String(guides)); paintOriginal();
  });
  paintOriginal();
  locks.forEach(control=>{control.disabled=false;});
  message("آماده است. «اجرای همهٔ آزمون‌های زنده» را بزنید.");
})();
