(() => {
  'use strict';
  const copy={
    fa:{title:'کنترل کیفیت ورودی آزمایشی',intro:'فقط کارت‌های ساختگی داخل برنامه بررسی می‌شوند. این بخش دوربین یا بارگذاری تصویر ندارد.',
      choice:'نمونهٔ آزمایشی',action:'بررسی کیفیت نمونه',REFERENCE:'مرجع استاندارد',REFERENCE_ALT:'مرجع جایگزین',LOW_LIGHT:'نور کم',SOFT_FOCUS:'تاری',
      TOO_SMALL:'ابعاد کم',OVEREXPOSED:'نور زیاد',busy:'در حال بررسی کیفیت…',
      denied:'بررسی ممکن نیست. هر دو رضایت باید معتبر باشند و مشاوره در دسترس باشد.',
      error:'پاسخ قطعی دریافت نشد. دوباره تلاش کنید.',
      READY_FOR_SYNTHETIC_REVIEW:'نمونهٔ ساختگی قابل بررسی است؛ پردازش یا عکاسی فعال نشده.',
      RETAKE_REQUIRED:'به نمونهٔ جایگزین نیاز است.',
      UNDEREXPOSED:'نور ناکافی است.',INSUFFICIENT_DETAIL:'جزئیات کافی نیست؛ نمونه تار است.',
      INSUFFICIENT_RESOLUTION:'ابعاد نمونه کافی نیست.',over:'نور بیش از حد است.',
      dimensions:'ابعاد نمونه',hash:'اثر انگشت نمونه'},
    en:{title:'Synthetic input quality',intro:'Only built-in calibration cards are checked. This panel has no camera or upload.',
      choice:'Test fixture',action:'Check fixture quality',REFERENCE:'Reference card',REFERENCE_ALT:'Alternate reference card',LOW_LIGHT:'Low light',SOFT_FOCUS:'Soft focus',
      TOO_SMALL:'Low resolution',OVEREXPOSED:'Overexposure',busy:'Checking fixture quality…',
      denied:'Check unavailable. Both consents must be current and the consultation accessible.',
      error:'No confirmed result. Please retry.',READY_FOR_SYNTHETIC_REVIEW:'Synthetic fixture is ready for review. No capture or processing is enabled.',
      RETAKE_REQUIRED:'A replacement fixture is needed.',UNDEREXPOSED:'Insufficient light.',
      INSUFFICIENT_DETAIL:'Insufficient detail; the fixture is blurred.',INSUFFICIENT_RESOLUTION:'Insufficient fixture resolution.',
      over:'Too much light.',dimensions:'Fixture dimensions',hash:'Fixture fingerprint'}
  };
  const refs=['REFERENCE','REFERENCE_ALT','LOW_LIGHT','SOFT_FOCUS','TOO_SMALL','OVEREXPOSED'];
  const codes=['UNDEREXPOSED','INSUFFICIENT_DETAIL','INSUFFICIENT_RESOLUTION','OVEREXPOSED'];
  let sid='', revision=0, state='', result=null, pending=null;
  const section=document.createElement('article'), title=document.createElement('h2'), intro=document.createElement('p'),
    label=document.createElement('label'), select=document.createElement('select'), button=document.createElement('button'),
    status=document.createElement('p'), issues=document.createElement('ul'), details=document.createElement('details'),
    summary=document.createElement('summary'), fingerprint=document.createElement('bdi'), dimensions=document.createElement('p');
  section.id='capture-quality';section.hidden=true;
  status.setAttribute('role','status');
  select.id='fixture-choice';label.htmlFor=select.id;
  button.type='button';button.className='action-primary';
  fingerprint.dir='ltr';
  details.append(summary,fingerprint);
  for(const id of refs)select.append(new Option(id,id));
  section.append(title,intro,label,select,button,status,issues,dimensions,details);
  document.querySelector('#purposes').after(section);
  const t=()=>copy[document.documentElement.lang]||copy.fa;
  function render(){
    const words=t();
    title.textContent=words.title;intro.textContent=words.intro;label.textContent=words.choice;
    for(const option of select.options)option.textContent=words[option.value];
    button.textContent=words.action; status.textContent=words[state]||'';
    button.disabled=Boolean(pending)||!sid;select.disabled=Boolean(pending);
    issues.replaceChildren();
    if(result)for(const code of result.issues){
      const item=document.createElement('li');item.textContent=words[code==='OVEREXPOSED'?'over':code];issues.append(item);
    }
    dimensions.replaceChildren(); details.hidden=!result;
    if(result){
      const d=document.createElement('bdi');d.dir='ltr';d.textContent=result.width+' × '+result.height;
      dimensions.append(words.dimensions+': ',d);summary.textContent=words.hash;
      fingerprint.textContent=result.source_pixel_digest;
    }else fingerprint.textContent='';
    // This is a UI hint for the optional custody panel, not a capability.
    window.dispatchEvent(new CustomEvent('abc:quality-result',{
      detail:result?.status==='READY_FOR_SYNTHETIC_REVIEW'?{sessionId:sid,fixture:result.fixture}:null
    }));
  }
  window.addEventListener('abc:consent-context',e=>{
    const next=e.detail?.actorMode==='SPECIALIST'?e.detail.sessionId:'';
    if(next===sid)return;
    revision++;sid=next;
    if(pending)pending.abort();
    pending=null;result=null;state='';section.hidden=!sid;
    render();
  });
  new MutationObserver(render).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
  select.addEventListener('change',()=>{result=null;state='';render();});
  button.addEventListener('click',async ()=>{
    if(pending||!sid)return;
    const current=revision, fixture=select.value, controller=new AbortController();
    const timer=setTimeout(()=>controller.abort(),10000);
    pending=controller;result=null;state='busy';render();
    try{
      const r=await fetch('/_calendar/v1/synthetic-capture-quality',{
        method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},
        credentials:'same-origin',cache:'no-store',redirect:'error',
        signal:controller.signal,body:JSON.stringify({session_id:sid,fixture})
      });
      if(current!==revision)return;
      if(!r.ok){state=[401,403].includes(r.status)?'denied':'error';return;}
      const v=await r.json();
      if(current!==revision)return;
      if(!v|| v.session_id!==sid || v.fixture!==fixture || v.algorithm!=='abc.synthetic-capture-quality.v1' ||
         !['READY_FOR_SYNTHETIC_REVIEW','RETAKE_REQUIRED'].includes(v.status) || !Array.isArray(v.issues) ||
         !v.issues.every(x=>codes.includes(x)) || Boolean(v.issues.length)!==(v.status==='RETAKE_REQUIRED') ||
         !/^[0-9a-f]{64}$/.test(v.source_pixel_digest) || !Number.isInteger(v.width) || !Number.isInteger(v.height)
         || v.synthetic_only!==true || v.execution_authorized!==false || v.customer_media_accepted!==false || v.stored!==false) throw Error();
      result=v;state=v.status;
    }catch{if(current===revision)state='error';}
    finally{clearTimeout(timer);if(current===revision){pending=null;render();}}
  });
  render();
})();
