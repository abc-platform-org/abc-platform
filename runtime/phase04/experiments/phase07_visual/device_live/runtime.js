const LiveRuntime=(()=>{
  const bytes=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
  const hex=ds=>Array.from(new Uint8Array(ds),b=>b.toString(16).padStart(2,"0")).join("");
  const sha=async arr=>hex(await crypto.subtle.digest("SHA-256",arr));

  async function fetchPinned(spec,signal){
    const r=await fetch(spec.url,{method:"GET",cache:"no-store",credentials:"omit",redirect:"error",referrerPolicy:"no-referrer",signal});
    if(!r.ok||!r.body)throw new Error("ASSET_DOWNLOAD_FAILED");
    const reader=r.body.getReader(), out=new Uint8Array(spec.size);
    let offset=0;
    try{
      while(true){
        const part=await reader.read();
        if(part.done)break;
        if(part.value.length>out.length-offset)throw new Error("ASSET_SIZE_MISMATCH");
        out.set(part.value,offset);offset+=part.value.length;
      }
      if(offset!==out.length||await sha(out)!==spec.hash)throw new Error("ASSET_INTEGRITY_FAILED");
      return out;
    }catch(e){out.fill(0);await reader.cancel().catch(()=>{});throw e;}
    finally{reader.releaseLock();}
  }

  async function prepare(pack,signal){
    const files=pack.assets.files, all={};
    const objects=[],models=[];
    try{
      for(const name of ["module","loader","wasm","hair","multi"])all[name]=await fetchPinned(files[name],signal);
      if(signal.aborted)throw new Error("STOPPED");
      const object=name=>{
        const u=URL.createObjectURL(new Blob([all[name]],{type:files[name].type}));objects.push(u);return u;
      };
      const {ImageSegmenter}=await import(object("module"));
      const wasm={wasmLoaderPath:object("loader"),wasmBinaryPath:object("wasm")};
      for(const key of ["hair","multi"]){
        if(signal.aborted)throw new Error("STOPPED");
        const model=await ImageSegmenter.createFromOptions(wasm,{
          baseOptions:{modelAssetBuffer:all[key],delegate:"CPU"},
          runningMode:"IMAGE",outputConfidenceMasks:true,outputCategoryMask:false
        });
        models.push(model);
        if(JSON.stringify(model.getLabels())!==JSON.stringify(files[key].labels))throw new Error("MODEL_LABEL_MISMATCH");
      }
      if(signal.aborted)throw new Error("STOPPED");
      return Object.freeze({models,close:()=>models.forEach(m=>m.close())});
    }catch(e){models.forEach(m=>m.close());throw e;}
    finally{objects.forEach(u=>URL.revokeObjectURL(u));for(const b of Object.values(all))b.fill(0);}
  }

  function resize(values,w,h,tw,th){
    if(!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||w*h!==values.length||
       w*h>1024*1024||values.some(x=>!Number.isFinite(x)||x<0||x>1))throw new Error("MODEL_OUTPUT_INVALID");
    if(w===tw&&h===th)return new Float32Array(values);
    const out=new Float32Array(tw*th);
    for(let y=0;y<th;y++)for(let x=0;x<tw;x++){
      const sx=Math.max(0,Math.min(w-1,(x+.5)*w/tw-.5)),sy=Math.max(0,Math.min(h-1,(y+.5)*h/th-.5));
      const ix=Math.floor(sx),iy=Math.floor(sy),jx=Math.min(ix+1,w-1),jy=Math.min(iy+1,h-1);
      const dx=sx-ix,dy=sy-iy;
      out[y*tw+x]=(values[iy*w+ix]*(1-dx)+values[iy*w+jx]*dx)*(1-dy)+(values[jy*w+ix]*(1-dx)+values[jy*w+jx]*dx)*dy;
    }
    return out;
  }

  // Same candidate policy as the local reference; probability agreement is
  // diagnostic, not permission to display. An independent review still gates.
  function fuse(hair,multi,scope,frameSha256){
    if(hair.length!==2||multi.length!==6||!hair[1].length||
       [...hair,...multi].some(b=>b.length!==hair[1].length||
       b.some(x=>!Number.isFinite(x)||x<0||x>1)))throw new Error("MODEL_TENSOR_MISMATCH");
    const n=hair[1].length,matte=new Uint8Array(n),support=new Uint8Array(n),
      locked=new Uint8Array(n),confidence=new Uint8Array(n);
    let both=0,union=0,selected=0;
    for(let i=0;i<n;i++){
      const a=hair[1][i]>=.55,b=multi[1][i]>=.55;
      if(a||b)union++;if(a&&b)both++;
      const guard=multi[0][i]>=.55||Math.max(multi[2][i],multi[3][i],multi[4][i],multi[5][i])>=.25;
      if(guard)locked[i]=1;
      if(a&&b&&!guard){
        support[i]=1;confidence[i]=255;selected++;
        matte[i]=Math.round(255*Math.max(0,Math.min(1,(Math.min(hair[1][i],multi[1][i])-.50)/.40)));
      }
    }
    const agreement=union?both/union:0;
    const eligible=selected>=96&&agreement>=.82&&selected<=n*.65;
    if(!eligible){matte.fill(0);support.fill(0);locked.fill(0);confidence.fill(0);}
    return {proposal:eligible?{matte,support,locked,confidence,scope:{...scope},frameSha256}:null,
      stats:{agreement_iou:Number(agreement.toFixed(4)),proposal_pixels:selected}};
  }

  function rgba(rgb,w,h){
    if(rgb.length!==w*h*3)throw new Error("INPUT_INVALID");
    const frame=new ImageData(w,h);
    for(let i=0;i<w*h;i++){
      frame.data.set(rgb.subarray(3*i,3*i+3),4*i);frame.data[4*i+3]=255;
    }
    return frame;
  }

  const clear=arrays=>{for(const a of arrays)if(ArrayBuffer.isView(a))a.fill(0);};
  const diff=(f,source,after)=>{
    const locked=bytes(f.locked),support=bytes(f.support);
    let changed=0,insideLocks=0,outside=0;
    for(let i=0;i<locked.length;i++){
      const p=i*3;
      if(source[p]===after[p]&&source[p+1]===after[p+1]&&source[p+2]===after[p+2])continue;
      changed++;if(locked[i])insideLocks++;if(!support[i])outside++;
    }
    clear([locked,support]);
    return {changed,locked:insideLocks,outside};
  };
  async function run(pack,loaded,allowed){
    if(!allowed()||loaded?.models?.length!==2)throw new Error("OFFLINE_READY_REQUIRED");
    const now=performance.now(),rows=[],scope={sessionId:"live-synthetic",assetId:"",lookId:"ash",
      consentVersion:"synthetic-only",modelVersion:pack.assets.version};
    const keys=await crypto.subtle.generateKey({name:"ECDSA",namedCurve:"P-256"},false,["sign","verify"]);
    const review=Reviewed.createReviewedAcquisition({reviewerId:"test-light-review",reviewPublicKey:keys.publicKey,
      modelProviderId:"live-browser-dual-model",consentActive:s=>allowed()&&s.consentVersion==="synthetic-only"});
    let visual=null,returned=false,segments=0;
    try{
      for(const f of pack.fixtures){
        if(!allowed())throw new Error("STOPPED");
        const rgb=bytes(f.rgb),frame=rgba(rgb,f.width,f.height), masks=[];
        let candidate,proposal;
        try{
          if(await sha(rgb)!==f.sourceHash)throw new Error("FIXTURE_INTEGRITY_FAILED");
          if(!allowed())throw new Error("STOPPED");
          const start=performance.now();
          for(const model of loaded.models){
            let channel;
            model.segment(frame,out=>{
              if(!out.confidenceMasks)throw new Error("MODEL_HAS_NO_MASKS");
              channel=out.confidenceMasks.map(m=>resize(m.getAsFloat32Array(),m.width,m.height,f.width,f.height));
            });
            if(!channel)throw new Error("MODEL_CALLBACK_MISSING");
            masks.push(channel);segments++;
          }
          const inferMs=Math.round(performance.now()-start), localScope={...scope,assetId:f.id};
          const fused=fuse(masks[0],masks[1],localScope,f.sourceHash);
          proposal=fused.proposal;
          const row={fixture:f.id,inference_ms:inferMs,...fused.stats,render_status:"WITHHELD",reason:proposal?"NO_INDEPENDENT_REVIEW":"MODEL_REGION_NOT_QUALIFIED"};
          if(proposal&&f.review){
            const boundFrame={width:f.width,height:f.height,scope:localScope,rgb};
            const record={contract:Reviewed.REVIEW_CONTRACT,reviewer:"test-light-review",
              review_id:"live-"+f.id,scope:localScope,frame_sha256:f.sourceHash,width:f.width,height:f.height,
              expires_at:Date.now()+60_000,...f.review};
            const body=new TextEncoder().encode(JSON.stringify(record));
            const sig=new Uint8Array(await crypto.subtle.sign({name:"ECDSA",hash:"SHA-256"},keys.privateKey,body));
            let result;
            try{result=await review.acquire({...boundFrame,reviewBytes:body,signature:sig});}
            finally{clear([body,sig]);}
            candidate=result.receipt?await review.render({...boundFrame,receipt:result.receipt,proposal}):result;
            row.reason=candidate.reason;
            if(candidate.pixels){
              const qa=diff(f,rgb,candidate.pixels);row.qa=qa;
              if(qa.changed>0&&!qa.locked&&!qa.outside){
                row.render_status="REVIEW_ONLY";
                visual={width:f.width,height:f.height,before:rgb.slice(),after:candidate.pixels.slice()};
              }else row.reason="REFERENCE_PIXEL_QA_FAILED";
            }
          }
          rows.push(row);
        }finally{clear([rgb,frame.data,candidate?.pixels,...masks.flat(),...Object.values(proposal??{})]);}
      }
      if(!allowed())throw new Error("STOPPED");
      const blank=rows.find(r=>r.fixture==="blank");
      const inferencePassed=segments===pack.fixtures.length*2&&blank?.reason==="MODEL_REGION_NOT_QUALIFIED";
      if(!inferencePassed&&visual){clear([visual.before,visual.after]);visual=null;}
      returned=true;
      return {visual,report:{version:pack.version,scope:pack.scope,runtime:"MediaPipe "+pack.assets.version+" WASM CPU",
        reference_inference_executed_on_device:segments>0,inference_calls:segments,
        technical_result:inferencePassed?"LIVE_INFERENCE_PASS":"LIVE_INFERENCE_FAIL",
        elapsed_ms:Math.round(performance.now()-now),rows,real_photo:false,customer_release_authorized:false,
        phase_07_accepted:false}};
    }finally{
      review.revokeSession(scope.sessionId);
      if(!returned&&visual)clear([visual.before,visual.after]);
    }
  }
  return {prepare,run,fuse,resize,clear,rgba};
})();
