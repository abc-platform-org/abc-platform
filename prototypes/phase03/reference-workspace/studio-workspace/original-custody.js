(() => {
  'use strict';
  // Separate optional surface; the standard consultation does not load this script.
  const text={
    fa:{title:'ثبت اصلِ نمونهٔ ساختگی',intro:'اصل فقط در محیط آزمایش نگهداری می‌شود. ثبت آن به معنی تحویل یا مجوز پردازش نیست.',
      register:'ثبت اصلِ نمونهٔ تأییدشده',read:'خواندن اصل فعلی',check:'پیش‌بررسی تحویل',version:'نسخهٔ اصل',
      fingerprint:'اثر انگشت اصل',busy:'در حال بررسی…',saved:'اصل نمونه ثبت شد.',restored:'اصل فعلی خوانده شد.',
      checked:'اصل برای مرور آزمایشی معتبر است؛ تحویل واقعی مجاز نیست.',missing:'اصل قابل خواندن پیدا نشد.',
      denied:'دسترسی به این اصل یا ادامهٔ فرایند مجاز نیست.',error:'پاسخ قطعی نرسید. دوباره تلاش کنید.'},
    en:{title:'Keep the synthetic original',intro:'Stored in the lab only. Registration is not delivery or permission to process.',
      register:'Register the checked original',read:'Read current original',check:'Check handoff eligibility',version:'Original version',
      fingerprint:'Original fingerprint',busy:'Checking…',saved:'Original registered.',restored:'Current original restored.',
      checked:'Current for synthetic review only; delivery is disabled.',missing:'No readable original was found.',
      denied:'This original or action is not accessible.',error:'No confirmed response. Try again.'}
  };
  const root=document.createElement('article');
  root.id='original-custody';root.hidden=true;
  const title=document.createElement('h2'),intro=document.createElement('p'),actions=document.createElement('div'),
    status=document.createElement('p'),version=document.createElement('p'),details=document.createElement('details'),
    summary=document.createElement('summary'),digest=document.createElement('bdi');
  const controls={};
  actions.className='actions'; status.setAttribute('role','status');digest.dir='ltr';
  for(const name of ['register','read','check']){
    const button=document.createElement('button');button.type='button';button.dataset.action=name;
    button.addEventListener('click',()=>void send(name));actions.append(button);controls[name]=button;
  }
  controls.register.className='action-primary';
  details.append(summary,digest);root.append(title,intro,actions,status,version,details);
  document.querySelector('#capture-quality').after(root);
  let sessionId='',qualityChoice=null,currentOriginal=null,feedback='',request=null,contextVersion=0;
  const pendingKeys=new Map();
  const uuid=/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;

  function render(){
    const labels=text[document.documentElement.lang]||text.fa;
    title.textContent=labels.title;intro.textContent=labels.intro;summary.textContent=labels.fingerprint;
    for(const [name,button] of Object.entries(controls)){
      button.textContent=labels[name];
      button.disabled=Boolean(request)||!sessionId||
        (name==='register'&&!qualityChoice)||(name==='check'&&currentOriginal?.is_current!==true);
    }
    status.textContent=labels[feedback]||'';
    version.replaceChildren();
    details.hidden=!currentOriginal;
    digest.textContent=currentOriginal?.pixel_digest||'';
    if(currentOriginal){
      const isolated=document.createElement('bdi');isolated.dir='ltr';isolated.textContent=currentOriginal.original_version;
      version.append(labels.version+': ',isolated);
    }
  }

  function publishCurrentOriginal(){
    // UI context only: the preview broker independently checks current source and consent.
    const current=currentOriginal?.is_current===true?currentOriginal:null;
    window.dispatchEvent(new CustomEvent('abc:current-original',{detail:current
      ? {sessionId,assetId:current.asset_id,sourceVersion:current.original_version}
      : null}));
  }

  window.addEventListener('abc:consent-context',event=>{
    const next=event.detail?.actorMode==='SPECIALIST'?event.detail.sessionId:'';
    if(next===sessionId)return;
    contextVersion++;sessionId=next;root.hidden=!next;
    if(request)request.abort();
    request=null;currentOriginal=null;qualityChoice=null;feedback='';pendingKeys.clear();
    render();publishCurrentOriginal();
  });
  window.addEventListener('abc:quality-result',event=>{
    const proof=event.detail;
    qualityChoice=proof?.sessionId===sessionId?proof.fixture:null;render();
  });
  new MutationObserver(render).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});

  async function send(action){
    if(controls[action].disabled)return;
    const snapshot=contextVersion,payload={session_id:sessionId};
    let retryFixture=null;
    if(action==='register'){
      retryFixture=qualityChoice;
      // An ambiguous reply may be retried in this view using the exact command ID.
      if(!pendingKeys.has(retryFixture))pendingKeys.set(retryFixture,crypto.randomUUID());
      payload.fixture=retryFixture; payload.request_id=pendingKeys.get(retryFixture);
    }
    if(action==='check')payload.asset_id=currentOriginal.asset_id;
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12000);
    request=controller;feedback='busy';render();
    try{
      const response=await fetch('/_calendar/v1/synthetic-original/'+action,{
        method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(payload),
        credentials:'same-origin',cache:'no-store',redirect:'error',signal:controller.signal
      });
      if(snapshot!==contextVersion)return;
      if(!response.ok){
        if([401,403,404,409].includes(response.status))currentOriginal=null;
        if(response.status===409&&retryFixture)pendingKeys.delete(retryFixture);
        feedback=response.status===404?'missing':response.status<500?'denied':'error';
        return;
      }
      const answer=await response.json();
      if(snapshot!==contextVersion)return;
      if(answer?.session_id!==sessionId||!uuid.test(answer.asset_id)||!Number.isInteger(answer.original_version)
         ||answer.original_version<1||!/^[0-9a-f]{64}$/.test(answer.pixel_digest)||typeof answer.is_current!=='boolean'
         ||answer.synthetic_only!==true||answer.handoff_authorized!==false||answer.customer_media_accepted!==false)throw Error();
      currentOriginal=answer;
      if(retryFixture)pendingKeys.delete(retryFixture);
      feedback=({register:'saved',read:'restored',check:'checked'})[action];
    }catch{if(snapshot===contextVersion)feedback='error';}
    finally{clearTimeout(timer);if(snapshot===contextVersion){request=null;render();publishCurrentOriginal();}}
  }
  render();
})();
