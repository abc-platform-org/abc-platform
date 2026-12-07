const DeviceQualification=(()=>{
  const decode=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
  const zero=items=>items.forEach(b=>{if(b instanceof Uint8Array)b.fill(0);});
  const scopeOf=f=>({sessionId:"synthetic-device-replay",assetId:f.id,lookId:"ash",
    consentVersion:"synthetic-only",modelVersion:"pinned-cpu-proposal"});
  const buildProposal=(f,scope)=>Object.assign(
    Object.fromEntries(Object.entries(f.proposal).map(([k,v])=>[k,decode(v)])),
    {scope:{...scope},frameSha256:f.sourceHash});
  const diff=(before,after,locks,support)=>{
    let locked=0,outside=0,changed=0;
    for(let i=0;i<locks.length;i++){
      const p=i*3;if(before[p]===after[p]&&before[p+1]===after[p+1]&&before[p+2]===after[p+2])continue;
      changed++;if(locks[i])locked++;if(!support[i])outside++;
    }
    return {changed,locked,outside};
  };
  async function run(pack,canRun){
    if(!canRun())throw new Error("OFFLINE_REQUIRED");
    const start=performance.now(), rows=[], reviews=[];
    const publicResult={version:pack.version,scope:pack.scope,reference_inference_executed_on_device:false,
      real_photo:false,customer_release_authorized:false,phase_07_accepted:false};
    const keys=await crypto.subtle.generateKey({name:"ECDSA",namedCurve:"P-256"},false,["sign","verify"]);
    let consent=true,visual=null,saved=false;
    const host=Reviewed.createReviewedAcquisition({reviewerId:"synthetic-device-reviewer",
      modelProviderId:"precomputed-synthetic-proposal",reviewPublicKey:keys.publicKey,
      consentActive:(_,purpose)=>consent&&canRun()&&purpose==="HAIR_COLOR_PREVIEW"});
    try {
      // One independent lock is deliberately present. Other proposals must be
      // withheld rather than first checking whether they look attractive.
      for(const f of pack.fixtures){
        if(!canRun())throw new Error("LOCAL_RUN_STOPPED");
        const scope=scopeOf(f), rgb=decode(f.rgb),proposal=buildProposal(f,scope);
        const frame={width:f.width,height:f.height,rgb,scope};
        let candidate;
        try {
          const without=await host.render({...frame,proposal,receipt:null});
          rows.push({key:"NO_REVIEW_"+f.id,pass:without.pixels===null&&without.reason==="INDEPENDENT_LOCK_UNAVAILABLE"});
          if(!f.review)continue;
          const record={contract:Reviewed.REVIEW_CONTRACT,reviewer:"synthetic-device-reviewer",
            review_id:"synthetic-device-"+f.id,scope,frame_sha256:f.sourceHash,width:f.width,height:f.height,
            expires_at:Date.now()+60_000,...f.review};
          const bytes=new TextEncoder().encode(JSON.stringify(record));
          const signature=new Uint8Array(await crypto.subtle.sign({name:"ECDSA",hash:"SHA-256"},keys.privateKey,bytes));
          const fake=signature.slice();fake[0]^=1;
          const rebound=rgb.slice();rebound[0]^=1;
          let bound;
          try {
            const tampered=await host.acquire({...frame,reviewBytes:bytes,signature:fake});
            rows.push({key:"TAMPERED_REVIEW",pass:tampered.receipt===null&&tampered.reason==="REVIEW_SIGNATURE_INVALID"});
            const wrong=await host.acquire({...frame,rgb:rebound,reviewBytes:bytes,signature});
            rows.push({key:"WRONG_FRAME",pass:wrong.receipt===null&&wrong.reason==="REVIEW_FRAME_OR_SCOPE_MISMATCH"});
            bound=await host.acquire({...frame,reviewBytes:bytes,signature});
          } finally {zero([bytes,signature,fake,rebound]);}
          if(!bound.receipt){
            rows.push({key:"PROTECTED_OUTPUT",pass:false,reason:bound.reason});
            continue;
          }
          candidate=await host.render({...frame,proposal,receipt:bound.receipt});
          const locks=decode(f.locked),support=decode(f.support);
          const qa=candidate.pixels?diff(rgb,candidate.pixels,locks,support):null;
          zero([locks,support]);
          const pass=candidate.status==="REVIEW_ONLY"&&qa?.changed>0&&qa?.locked===0&&qa?.outside===0;
          rows.push({key:"PROTECTED_OUTPUT",pass:Boolean(pass),qa,reason:candidate.reason});
          if(pass)visual={width:f.width,height:f.height,before:rgb.slice(),after:candidate.pixels.slice()};
          consent=false;
          const denied=await host.render({...frame,proposal,receipt:bound.receipt});
          rows.push({key:"CONSENT_WITHDRAWN",pass:denied.pixels===null&&denied.reason==="CONSENT_OR_SESSION_INACTIVE"});
          consent=true;
          const stale=await host.render({...frame,proposal,receipt:bound.receipt});
          rows.push({key:"STALE_RECEIPT",pass:stale.pixels===null&&stale.reason==="INDEPENDENT_LOCK_UNAVAILABLE"});
          reviews.push({fixture:f.id,source_hash:f.sourceHash,model_agreement:f.modelAgreement});
        } finally {zero([rgb,candidate?.pixels,...Object.values(proposal)]);}
      }
      if(!canRun())throw new Error("LOCAL_RUN_STOPPED");
      const pass=rows.length===9&&rows.every(r=>r.pass)&&!!visual;
      if(!pass&&visual){zero([visual.before,visual.after]);visual=null;}
      saved=true;
      return {report:{...publicResult,device_runtime:"browser_local",elapsed_ms:Math.round(performance.now()-start),
        technical_result:pass?"SYNTHETIC_DEVICE_CHECKS_PASS":"SYNTHETIC_DEVICE_CHECKS_FAIL",
        rows,reviews},visual};
    } finally {
      host.revokeSession("synthetic-device-replay");
      if(!saved&&visual)zero([visual.before,visual.after]);
    }
  }
  return {run,zero};
})();
if(typeof document!=="undefined"){
  const $=id=>document.getElementById(id), pack=JSON.parse($("data").textContent);
  const action=$("run"), clear=$("clear"), status=$("status"), canvas=$("canvas");
  let visual=null, ticket=0, busy=false;
  const available=()=>window.isSecureContext&&navigator.onLine===false&&!document.hidden&&!!globalThis.crypto?.subtle;
  const control=()=>{action.disabled=busy||!available();};
  const base=()=>available()?"آمادهٔ اجرای آفلاین.":"حالت پرواز را روشن و وای‌فای را خاموش کن. همین صفحه را باز نگه دار و تازه نکن.";
  function reset(message){
    ++ticket;busy=false;
    DeviceQualification.zero([visual?.before,visual?.after]);visual=null;
    canvas.width=canvas.height=1;$("visual").hidden=true;$("report").hidden=true;
    $("checks").replaceChildren();$("receipt").value="";clear.disabled=true;
    status.textContent=message??base();control();
  }
  function paint(first){
    if(!available()||!visual)return;
    canvas.width=visual.width;canvas.height=visual.height;
    const source=first?visual.before:visual.after, ctx=canvas.getContext("2d");
    const frame=ctx.createImageData(visual.width,visual.height);
    try {
      for(let i=0;i<source.length/3;i++){
        frame.data.set(source.subarray(i*3,i*3+3),i*4);frame.data[i*4+3]=255;
      }
      ctx.putImageData(frame,0,0);
    } finally {frame.data.fill(0);}
    $("before").setAttribute("aria-pressed",String(first));
    $("after").setAttribute("aria-pressed",String(!first));
    $("view-label").textContent=first?"قبل کامل":"بعد کامل";
  }
  const labels={TAMPERED_REVIEW:"رد امضای دست‌کاری‌شده",WRONG_FRAME:"رد قفل متعلق به عکس دیگر",
    PROTECTED_OUTPUT:"حفظ قفل و مرز در خروجی",CONSENT_WITHDRAWN:"توقف پس از لغو رضایت",
    STALE_RECEIPT:"جلوگیری از اجرای مجدد با رسید قبلی"};
  $("version").textContent=pack.version;
  action.addEventListener("click",async()=>{
    if(busy||!available())return;
    reset();busy=true;control();const own=ticket;
    status.textContent="در حال اجرای آزمون روی همین دستگاه…";
    let outcome;
    try{
      outcome=await DeviceQualification.run(pack,()=>ticket===own&&available());
      if(own!==ticket||!available()){DeviceQualification.zero([outcome.visual?.before,outcome.visual?.after]);return;}
      const report={...outcome.report,offline_observed:navigator.onLine===false,
        viewport:{width:window.innerWidth,height:window.innerHeight}};
      visual=outcome.visual;
      status.textContent=report.technical_result.endsWith("_PASS")?
        "آزمون فنی ساختگی گذشت. کیفیت ظاهری جداگانه بررسی می‌شود.":"بعضی بررسی‌ها نگذشتند؛ خروجی نمایش داده نشد.";
      for(const r of report.rows){
        const li=document.createElement("li"), label=labels[r.key]??"رد نمونهٔ بدون تأیید بازبین";
        li.textContent=(r.pass?"✓ ":"✗ ")+label;$("checks").append(li);
      }
      $("receipt").value=JSON.stringify(report,null,2);$("report").hidden=false;
      if(visual){$("visual").hidden=false;paint(false);}
      clear.disabled=false;
    }catch(e){if(own===ticket)reset("آزمون متوقف شد و پیش‌نمایشی باقی نماند.");}
    finally {if(own===ticket){busy=false;control();}}
  });
  clear.addEventListener("click",()=>reset("نتیجه و پیش‌نمایش پاک شد."));
  $("before").addEventListener("click",()=>paint(true));$("after").addEventListener("click",()=>paint(false));
  $("select").addEventListener("click",()=>{$("receipt").focus();$("receipt").select();});
  for(const event of ["online","offline","pageshow","pagehide"])window.addEventListener(event,()=>reset());
  document.addEventListener("visibilitychange",()=>reset());
  reset();
}
