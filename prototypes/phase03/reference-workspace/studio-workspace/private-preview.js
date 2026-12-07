(() => {
  'use strict';
  const words={
    fa:{title:'پیش‌نمایش خصوصیِ آزمایشی',info:'این تصویر ساختگی از اصل جداست و اجازهٔ استفاده یا انتشار ندارد.',
      build:'ساخت پیش‌نمایش',read:'نمایش پیش‌نمایش ثبت‌شده',wait:'در حال بررسی…',
      ready:'آمادهٔ مرور آزمایشی؛ اصل تغییر نکرد.',denied:'رضایت یا دسترسی معتبر نیست.',
      stale:'اصل یا مجوز تغییر کرده؛ پیش‌نمایش قبلی کنار گذاشته شد.',
      missing:'پیش‌نمایش ثبت‌شده‌ای پیدا نشد.',error:'پاسخ قطعی نرسید. دوباره بررسی کنید.',
      alt:'پیش‌نمایش ساختگی از کارت آزمون'},
    en:{title:'Private synthetic preview',info:'Separate from the original and not authorized for use or release.',
      build:'Build preview',read:'Show stored preview',wait:'Checking…',
      ready:'Ready for synthetic review; the original is unchanged.',denied:'Permission or consent is not valid.',
      stale:'Source or consent changed; the old preview was discarded.',
      missing:'No saved preview was found.',error:'No confirmed result. Check again.',
      alt:'Synthetic preview of the calibration card'}
  };
  const panel=document.createElement('article'),title=document.createElement('h2'),info=document.createElement('p'),
    actions=document.createElement('div'),build=document.createElement('button'),read=document.createElement('button'),
    status=document.createElement('p'),image=document.createElement('img');
  panel.id='private-preview';panel.hidden=true;actions.className='actions';
  build.type=read.type='button';build.className='action-primary';
  image.hidden=true;status.setAttribute('role','status');
  actions.append(build,read);panel.append(title,info,actions,status,image);
  document.querySelector('#original-custody').after(panel);
  let original=null,revision=0,retryId=null,request=null,shownJob=null,feedback='',checking=false;
  const copy=()=>words[document.documentElement.lang]||words.fa;
  function render(){
    const labels=copy();
    title.textContent=labels.title;info.textContent=labels.info;build.textContent=labels.build;read.textContent=labels.read;
    image.alt=labels.alt;status.textContent=labels[feedback]||'';
    build.disabled=read.disabled=!original||Boolean(request);
  }
  function clearImage(){
    image.removeAttribute('src');image.hidden=true;shownJob=null;
  }
  function reset(view){
    revision++;if(request)request.abort();
    request=null;original=view;retryId=null;feedback='';panel.hidden=!view;
    clearImage();render();
  }
  window.addEventListener('abc:current-original',event=>{
    const next=event.detail;
    if(next?.assetId===original?.assetId&&next?.sessionId===original?.sessionId)return;
    reset(next);
  });
  new MutationObserver(render).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});

  async function ask(action,fields,signal,scope){
    const response=await fetch('/_calendar/v1/synthetic-private-preview/'+action,
      {method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',
       headers:{'Content-Type':'application/json',Accept:'application/json'},signal,body:JSON.stringify(fields)});
    if(!response.ok)throw Error(({401:'denied',403:'denied',404:'missing',409:'stale'})[response.status]||'error');
    const result=await response.json();
    if(result?.session_id!==scope.sessionId||result.source_asset_id!==scope.assetId||
       result.source_version!==scope.sourceVersion||result.synthetic_only!==true||
       result.execution_authorized!==false||result.customer_media_accepted!==false ||
       !/^[0-9a-f-]{36}$/.test(result.job_id))throw Error('error');
    return result;
  }
  async function run(start){
    if(!original||request)return;
    const state=revision,scope=original,controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12000);
    const payload={session_id:scope.sessionId};
    request=controller;feedback='wait';clearImage();render();
    try{
      let job=null;
      if(start){
        retryId=retryId||crypto.randomUUID();
        const prepared=await ask('prepare',{...payload,asset_id:scope.assetId,request_id:retryId},controller.signal,scope);
        job=prepared.job_id;
        await ask('render',{...payload,job_id:job},controller.signal,scope);
      }
      const visible=await ask('view',job?{...payload,job_id:job}:payload,controller.signal,scope);
      if(state!==revision)return;
      if(visible.status!=='REVIEW_ONLY'||!visible.preview_id||
         typeof visible.preview_data_url!=='string'||visible.preview_data_url.length>100000||
         !/^data:image\/png;base64,[A-Za-z0-9+/=]+$/.test(visible.preview_data_url))throw Error('error');
      image.src=visible.preview_data_url;image.hidden=false;shownJob=visible.job_id;
      feedback='ready';retryId=null;
    }catch(error){
      if(state!==revision)return;
      clearImage();feedback=['denied','stale','missing'].includes(error.message)?error.message:'error';
      if(feedback!=='error')retryId=null;
    }finally{
      clearTimeout(timer);
      if(state===revision){request=null;render();}
    }
  }
  // A displayed synthetic preview is not a continuing access token. Remove it
  // on failed revalidation, disconnect, or on leaving the visible page.
  async function revalidate(){
    if(!original||!shownJob||request||checking||document.hidden)return;
    const state=revision,job=shownJob,scope=original,controller=new AbortController();
    const timer=setTimeout(()=>controller.abort(),4000);
    checking=true;
    try{await ask('check',{session_id:scope.sessionId,job_id:job},controller.signal,scope);}
    catch(error){if(state===revision&&shownJob===job){clearImage();feedback=error.message==='stale'?'stale':'denied';render();}}
    finally{clearTimeout(timer);checking=false;}
  }
  build.addEventListener('click',()=>void run(true));read.addEventListener('click',()=>void run(false));
  window.addEventListener('offline',()=>{clearImage();feedback='denied';render();});
  document.addEventListener('visibilitychange',()=>{if(document.hidden){
    if(request){revision++;request.abort();request=null;}
    clearImage();feedback='';render();
  }});
  setInterval(()=>void revalidate(),2500);
  render();
})();
