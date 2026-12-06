(() => {
  'use strict';
  const api='/_calendar/v1/';
  // Retain an uncertain command only in this document's memory. Switching between
  // the calendar and directory does not mint another key for the same branch.
  const pendingRegistration=new Map();
  function scope(){
    let branch='', selected=null, items=[], record=null, searchTerm='', issue='', busy=false, active=null, request=null;
    let regOpen=false, regName='', regLanguage='', regIssue='', regRequest=null;
    function clear(nextBranch=''){
      request?.abort();request=null;
      const previous=regRequest;regRequest=null;previous?.abort();
      branch=nextBranch;regOpen=pendingRegistration.has(branch);regName='';regLanguage='';regIssue='';
      selected=null;items=[];record=null;searchTerm='';issue='';busy=false;
    }
    async function read(path,body,stage,accept){
      request?.abort();
      const op=new AbortController();
      request=op;busy=true;issue=stage;draw();
      const timer=setTimeout(()=>op.abort(),12000);
      try {
        const r=await fetch(api+path,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',
          signal:op.signal,headers:{'Content-Type':'application/json','Accept':'application/json'},body:JSON.stringify(body)});
        if(request!==op)return;
        if(!r.ok){
          if(r.status===401||r.status===403){selected=null;items=[];record=null;issue='denied';}
          else issue=r.status===400?'invalid':'failure';
          return;
        }
        const payload=await r.json();
        if(request!==op)return;
        accept(payload);
      }catch{if(request===op)issue='failure';}
      finally{clearTimeout(timer);if(request===op){request=null;busy=false;draw(true);}}
    }
    async function register(){
      if(!branch||active?.locked||busy||regRequest)return;
      const target=branch;
      let flight=pendingRegistration.get(target);
      const retry=Boolean(flight);
      if(!flight){
        const name=regName.trim().normalize('NFC');
        if(!name||Array.from(name).length>120){regIssue='invalid';draw(true);return;}
        const body={branch_id:target,display_name:name};
        if(regLanguage)body.preferred_language=regLanguage;
        flight={body,key:crypto.randomUUID()};
        pendingRegistration.set(target,flight);
      }
      selected=null;record=null;items=[];
      const op=new AbortController();regRequest=op;regIssue='sending';draw();
      const timer=setTimeout(()=>op.abort(),12000);
      try{
        const res=await fetch('/v1/clients',{method:'POST',credentials:'same-origin',redirect:'error',cache:'no-store',
          headers:{'Content-Type':'application/json','Accept':'application/json','Idempotency-Key':flight.key},
          body:JSON.stringify(flight.body),signal:op.signal});
        if(regRequest!==op)return;
        if(!res.ok){
          if(res.status>=500||retry){regIssue='unknown';return;}
          pendingRegistration.delete(target);
          regIssue=res.status===401||res.status===403?'denied':res.status===409?'conflict':'invalid';return;
        }
        const result=await res.json();
        if(regRequest!==op)return;
        if(!entry(result)||result.branch_id!==target||result.display_name!==flight.body.display_name||
           result.preferred_language!==flight.body.preferred_language)throw Error();
        pendingRegistration.delete(target);
        selected={client_id:result.client_id,display_name:result.display_name};
        regName='';regLanguage='';regOpen=false;regIssue='done';items=[];searchTerm='';
        regRequest=null;history();
      }catch{if(regRequest===op)regIssue='unknown';}
      finally{clearTimeout(timer);if(regRequest===op){regRequest=null;draw(true);}}
    }
    function runSearch(){
      if(!branch||active?.locked||regRequest)return;
      const query=searchTerm.trim();
      selected=null;items=[];record=null;
      if(query.length<2){request?.abort();request=null;busy=false;issue='invalid';draw(true);return;}
      void read('client-search',{branch_id:branch,query},'searching',payload=>{
        if(!Array.isArray(payload.items)||payload.items.length>12||payload.items.some(x=>!entry(x)))throw Error();
        items=payload.items;issue=payload.refine?'refine':items.length?'matches':'empty';
      });
    }
    const entry=x=>x&&typeof x.client_id==='string'&&x.client_id.length>0&&typeof x.display_name==='string';
    function history(after=null){
      if(!branch||!selected)return;
      const target=selected.client_id;
      const args={branch_id:branch,client_id:target};
      if(after)args.after=after;
      record=null;
      void read('client-history',args,'history',payload=>{
        if(!entry(payload.client)||payload.client.client_id!==target||!Array.isArray(payload.items)||
           payload.items.length>25|| !(payload.next===null||typeof payload.next==='string'))throw Error();
        const dt=x=>Number.isFinite(Date.parse(x));
        if(payload.items.some(r=>!r||typeof r.service_id!=='string'||!dt(r.start_at)||!dt(r.end_at)||
          !Object.hasOwn(statuses,r.state)||typeof r.timezone!=='string'))throw Error();
        for(const row of payload.items)new Intl.DateTimeFormat('en',{timeZone:row.timezone});
        record=payload;issue=record.items.length?'shown':'none';
      });
    }
    const statuses={CONFIRMED:['تأیید شده','Confirmed'],REQUESTED:['درخواست شده','Requested'],
      IN_SERVICE:['در حال انجام','In service'],COMPLETED:['تکمیل شده','Completed'],CANCELLED:['لغو شده','Cancelled'],BLOCKED:['مسدود','Blocked']};
    const messages={
      idle:['دست‌کم دو حرف از نام را وارد کنید.','Enter at least two characters of the name.'],
      branch:['ابتدا شعبه را انتخاب کنید.','Choose a branch first.'],
      searching:['در حال جست‌وجو…','Searching…'],
      history:['در حال خواندن سابقه…','Loading history…'],
      matches:['مشتری را از نتیجه‌ها انتخاب کنید.','Choose a customer from the results.'],
      refine:['نتیجه زیاد است؛ برای یافتن دقیق‌تر نام را کامل‌تر وارد کنید.','Many matches. Enter more of the name to narrow the results.'],
      empty:['مشتری مجاز منطبق پیدا نشد.','No matching accessible customer.'],
      none:['سابقهٔ نوبتی در این شعبه پیدا نشد.','No appointments in this branch history.'],
      shown:['سابقهٔ نوبت‌ها به‌روز شد.','Appointment history updated.'],
      denied:['این پرونده در محدودهٔ دسترسی شما نیست.','This record is outside your access.'],
      invalid:['نام جست‌وجو را بررسی کنید.','Check the search name.'],
      failure:['پرونده در دسترس نبود. دوباره تلاش کنید.','The record could not be loaded. Try again.']
    };
    function draw(focus=false){
      if(!active?.root.isConnected)return;
      const {root,lang,locked,change}=active;
      const tr=(fa,en)=>lang==='fa'?fa:en;
      root.innerHTML='<h3>'+tr('پروندهٔ مشتری','Customer record')+'</h3><div class="customer-search-row"><label>'+
        tr('جست‌وجو با نام مشتری','Search by customer name')+'<input type="search" maxlength="80" autocomplete="off" spellcheck="false"></label>'+
        '<button type="button">'+tr('جست‌وجوی مشتری','Find customer')+'</button></div>'+
        '<p role="status" tabindex="-1" class="customer-status"></p>';
      const input=root.querySelector('input'), button=root.querySelector('button'), status=root.querySelector('[role="status"]');
      input.value=searchTerm;input.disabled=locked||!branch||Boolean(regRequest);
      button.disabled=locked||!branch||busy||Boolean(regRequest);
      input.addEventListener('input',e=>{searchTerm=e.target.value;});
      input.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();e.stopPropagation();void runSearch();}});
      button.addEventListener('click',runSearch);
      status.textContent=tr(...messages[branch?(issue||'idle'):'branch']);
      if(items.length){
        const list=document.createElement('ul');list.className='customer-matches';
        for(const item of items){
          const li=document.createElement('li'), b=document.createElement('button'), label=document.createElement('bdi');
          label.textContent=item.display_name;b.append(label);b.type='button';
          if(items.some(other=>other!==item&&other.display_name===item.display_name)){
            const reference=document.createElement('bdi');
            reference.dir='ltr';reference.textContent=item.client_id;
            b.append(' · ',reference);
          }
          b.setAttribute('aria-pressed',String(selected?.client_id===item.client_id));
          b.setAttribute('aria-label',tr('انتخاب ','Select ')+b.textContent);
          b.disabled=locked||busy||Boolean(regRequest);
          b.addEventListener('click',()=>{selected=item;items=[];searchTerm='';history();});
          li.append(b);list.append(li);
        }
        root.append(list);
      }
      if(selected){
        const name=document.createElement('p'), value=document.createElement('bdi'), note=document.createElement('small');
        value.textContent=selected.display_name;name.append(tr('مشتری انتخاب‌شده: ','Selected customer: '),value);
        note.textContent=tr('رزرو نوبت، رضایت عکس، هوش مصنوعی یا پیام تبلیغاتی نیست.','Booking does not give consent for photos, AI or marketing.');
        root.append(name,note);
        if(record?.items.length){
          const list=document.createElement('ul'); list.className='customer-history';
          for(const item of record.items){
            const li=document.createElement('li'), service=document.createElement('bdi'), time=document.createElement('time');
            service.textContent=item.service_id;time.dateTime=item.start_at;
            time.textContent=new Intl.DateTimeFormat(lang==='fa'?'fa-IR':'en-GB',{
              dateStyle:'medium',timeStyle:'short',timeZone:item.timezone
            }).format(new Date(item.start_at));
            li.append(service,' · ',time,' · ',tr(...statuses[item.state]));list.append(li);
          }
          root.append(list);
        }
        if(record?.next){
          const more=document.createElement('button');more.type='button';more.disabled=locked;
          more.textContent=tr('نوبت‌های قدیمی‌تر','Older appointments');
          more.addEventListener('click',()=>history(record.next));root.append(more);
        }
      }
      let registrationStatus=null;
      if(branch){
        const panel=document.createElement('details');
        panel.className='customer-registration';panel.open=regOpen||Boolean(regRequest)||pendingRegistration.has(branch);
        panel.addEventListener('toggle',()=>{regOpen=panel.open;});
        panel.innerHTML='<summary>'+tr('ثبت مشتری جدید','Register new customer')+'</summary><div class="customer-registration-fields">'+
          '<label>'+tr('نام نمایشی مشتری','Customer display name')+'<input data-registration-name maxlength="120" autocomplete="off"></label>'+
          '<label>'+tr('زبان ترجیحی (اختیاری)','Preferred language (optional)')+'<select data-registration-language></select></label>'+
          '<button type="button" class="primary" data-registration-submit></button></div><p class="registration-status" role="status" tabindex="-1"></p>';
        const name=panel.querySelector('[data-registration-name]'), language=panel.querySelector('select'), submit=panel.querySelector('button');
        const pending=pendingRegistration.has(branch);
        name.value=regName;
        for(const [label,code] of [[tr('ثبت نشود','Not specified'),''],[tr('فارسی','Persian'),'fa'],[tr('انگلیسی','English'),'en'],[tr('زبان دیگر','Other'),'other']])
          language.add(new Option(label,code));
        language.value=regLanguage;
        name.disabled=language.disabled=locked||pending||Boolean(regRequest);
        submit.disabled=locked||busy||Boolean(regRequest);
        submit.textContent=pending?tr('تکرار همان ثبت','Retry the same registration'):tr('ثبت پرونده','Create record');
        name.addEventListener('input',e=>{regName=e.target.value;});
        language.addEventListener('change',e=>{regLanguage=e.target.value;});
        name.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();e.stopPropagation();void register();}});
        submit.addEventListener('click',()=>void register());
        const msg={
          sending:tr('در حال ثبت پرونده…','Creating customer record…'),
          unknown:tr('نتیجه نامشخص است. فقط همان ثبت را تکرار کنید.','Outcome unknown. Retry the same registration only.'),
          denied:tr('اجازهٔ ثبت در این شعبه را ندارید.','You cannot register a customer in this branch.'),
          conflict:tr('درخواست قبلی با این اطلاعات یکسان نیست.','The previous request contains different details.'),
          invalid:tr('نام معتبر وارد کنید.','Enter a valid display name.'),
          done:tr('پرونده ثبت شد؛ این کار رضایت اختیاری ایجاد نمی‌کند.','Record created; this does not grant optional consent.')
        };
        registrationStatus=panel.querySelector('.registration-status');
        registrationStatus.textContent=msg[regIssue]||(pending?msg.unknown:'');
        root.append(panel);
        if(regIssue==='done'){
          const done=document.createElement('small');
          done.className='registration-done';
          done.textContent=msg.done;root.append(done);
        }
      }
      change?.(Boolean(selected&&record&&!busy&&!regRequest));
      if(focus)(regIssue&&regIssue!=='done'&&registrationStatus?.isConnected?registrationStatus:status).focus({preventScroll:true});
    }
    function mount(root, lang, newBranch, locked, change){
      if(branch!==newBranch)clear(newBranch);
      active={root,lang,locked,change};draw();
    }
    return {mount,clear,selected:()=>selected&&record&&!busy&&!regRequest?selected.client_id:null,history};
  }
  const booking=scope(), directory=scope();
  let page=null, branches=null, fetching=null, selectedBranch='';
  function mountDirectory(main,lang){
    const missing=main.querySelector('.unavailable');
    if(!missing)return;
    const t=(fa,en)=>lang==='fa'?fa:en;
    const root=document.createElement('section');
    root.className='card calendar-panel customer-directory';
    root.innerHTML='<h1>'+t('پرونده‌های مشتریان','Customer records')+'</h1><label>'+t('شعبهٔ مجاز','Authorized branch')+
      '<select></select></label><p class="customer-directory-status" role="status"></p><div class="customer-widget"></div>';
    missing.replaceWith(root);
    page={root,lang};
    if(!branches&&!fetching)void getBranches();
    directoryDraw();
  }
  async function getBranches(){
    const request=new AbortController();fetching=request;
    const timer=setTimeout(()=>request.abort(),12000);
    try{
      const r=await fetch(api+'booking-choices',{cache:'no-store',credentials:'same-origin',redirect:'error',signal:request.signal});
      if(!r.ok)throw Error();
      const out=await r.json();
      if(fetching===request && out.kind==='branches'&&Array.isArray(out.items)&&out.items.every(x=>typeof x==='string'))branches=out.items;
    }catch{ /* empty and unavailable are displayed separately */ }
    finally{clearTimeout(timer);if(fetching===request){fetching=null;directoryDraw();}}
  }
  function directoryDraw(){
    if(!page?.root.isConnected)return;
    const {root,lang}=page;
    const t=(fa,en)=>lang==='fa'?fa:en;
    const select=root.querySelector('select'), stat=root.querySelector('.customer-directory-status');
    select.replaceChildren(new Option(t('انتخاب شعبه','Choose branch'),''));
    for(const id of branches||[])select.add(new Option(id,id));
    select.value=selectedBranch;select.disabled=!branches?.length;
    stat.textContent=fetching?t('در حال خواندن شعبه‌ها…','Loading branches…'):
      branches===null?t('شعبه‌ها در دسترس نیستند.','Branches unavailable.'):
      !branches.length?t('شعبهٔ مجازی برای پرونده در دسترس نیست.','No authorized branch for customer records.'):'';
    const click=()=>{
      if(!page?.root.isConnected)return;
      directory.mount(root.querySelector('.customer-widget'),lang,selectedBranch,false);
    };
    const reload=root.querySelector('.customer-branch-reload');
    reload?.remove();
    if(!fetching&&branches===null){
      const retry=document.createElement('button');
      retry.className='customer-branch-reload';
      retry.type='button';retry.textContent=t('تلاش دوباره','Try again');
      retry.addEventListener('click',()=>{void getBranches();directoryDraw();});
      stat.after(retry);
    }
    select.onchange=()=>{selectedBranch=select.value;click();}; click();
  }
  function leaveDirectory(){
    const old=fetching;fetching=null;old?.abort();page=null;branches=null;selectedBranch='';directory.clear();
  }
  globalThis.ABC_CALENDAR_CUSTOMER=Object.freeze({booking,mountDirectory,leaveDirectory});
})();
