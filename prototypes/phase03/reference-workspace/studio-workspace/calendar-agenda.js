(() => {
  'use strict';
  const path='/_calendar/v1/agenda';
  const ref=/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;
  const labels={
    CONFIRMED:['تأیید شده','Confirmed'], REQUESTED:['درخواست شده','Requested'],
    IN_SERVICE:['در حال انجام','In service'], COMPLETED:['تکمیل شده','Completed'],
    CANCELLED:['لغو شده','Cancelled'], BLOCKED:['مسدود','Blocked']
  };
  let mountPoint=null, query=null, result=null, issue=null, running=null;
  const draft={branch:'',day:''};
  const signs={
    busy:['در حال خواندن نوبت‌ها…','Loading appointments…'],
    empty:['برای این روز نوبتی در محدودهٔ دسترسی شما نیست.','No appointments within your access for this day.'],
    denied:['فهرست این شعبه در دسترس شما نیست.','You do not have access to this branch agenda.'],
    auth:['برای دیدن نوبت‌ها، ورود معتبر لازم است.','Sign in to see appointments.'],
    invalid:['شناسهٔ شعبه یا تاریخ معتبر نیست.','Enter a valid branch reference and date.'],
    failed:['فهرست دریافت نشد. دوباره تلاش کنید.','The agenda could not be loaded. Try again.'],
    ready:['نوبت‌های قابل مشاهده از سرویس خوانده شدند.','Visible appointments loaded from the service.'],
    initial:['شعبه و روز را انتخاب کنید. زمان‌ها به وقت شعبه نمایش داده می‌شوند.','Select a branch and day. Times use the branch time zone.']
  };
  async function load(params,after=null) {
    if (running) running.abort();
    const request=new AbortController();
    running=request; query=params; result=null; issue=null;
    draw();
    const q=new URLSearchParams(params);
    if(after) q.set('after',after);
    const timer=setTimeout(()=>request.abort(),12000);
    try {
      const res=await fetch(path+'?'+q,{cache:'no-store',credentials:'same-origin',redirect:'error',
        headers:{Accept:'application/json'},signal:request.signal});
      if (running!==request) return;
      if(!res.ok){ issue=({400:'invalid',401:'auth',403:'denied'})[res.status]||'failed'; return; }
      const payload=await res.json();
      if (running!==request) return;
      if (!payload || payload.branch_id!==params.branch || payload.day!==params.day
        || typeof payload.timezone!=='string' || !Array.isArray(payload.items) || payload.items.length>40
        || !(payload.next===null || typeof payload.next==='string' && payload.next.length===64)) throw Error();
      new Intl.DateTimeFormat('en',{timeZone:payload.timezone});
      for(const row of payload.items) {
        if(!row || typeof row.appointment_id!=='string' || !ref.test(row.appointment_id)
          || typeof row.service_id!=='string' || !row.service_id || !Object.hasOwn(labels,row.state)
          || !Number.isFinite(Date.parse(row.start_at)) || !Number.isFinite(Date.parse(row.end_at))
          || Date.parse(row.start_at)>=Date.parse(row.end_at)) throw Error();
      }
      result=payload;
    } catch { if(running===request) issue='failed'; }
    finally {
      clearTimeout(timer);
      if(running===request){running=null;draw(true);}
    }
  }
  function draw(focus=false) {
    if(!mountPoint?.root.isConnected) return;
    const {root,lang,open,locked}=mountPoint;
    const tr=(fa,en)=>lang==='fa'?fa:en;
    root.innerHTML='<form class="calendar-agenda-filters"><label>'+tr('شناسهٔ شعبه','Branch reference')+
      '<input dir="ltr" name="branch" maxlength="128" required autocomplete="off"></label><label>'+
      tr('روز نوبت‌ها','Appointment date')+'<input dir="ltr" name="day" type="date" min="2000-01-01" max="2099-12-31" required></label>'+
      '<button class="primary" type="submit">'+tr('نمایش نوبت‌ها','Show appointments')+'</button></form><p role="status" tabindex="-1" class="calendar-agenda-status"></p>';
    const form=root.querySelector('form');
    form.elements.branch.value=draft.branch;
    form.elements.day.value=draft.day;
    form.addEventListener('input',()=>{draft.branch=form.elements.branch.value;draft.day=form.elements.day.value;});
    form.addEventListener('submit',e=>{
      e.preventDefault(); e.stopPropagation();
      void load({branch:form.elements.branch.value.trim(),day:form.elements.day.value});
    });
    const status=root.querySelector('[role="status"]');
    status.textContent=tr(...signs[running?'busy':issue||(result?(result.items.length?'ready':'empty'):'initial')]);
    if (result?.items.length) {
      const t=new Intl.DateTimeFormat(lang==='fa'?'fa-IR':'en-GB',{
        dateStyle:'short',timeStyle:'short',timeZone:result.timezone
      });
      const timezone=document.createElement('p');
      const zone=document.createElement('bdi');
      zone.dir='ltr';zone.textContent=result.timezone;
      timezone.className='mini';
      timezone.append(tr('منطقهٔ زمانی شعبه: ','Branch time zone: '),zone);
      root.append(timezone);
      const list=document.createElement('ul');
      list.className='calendar-agenda-rows';
      for (const row of result.items) {
        const item=document.createElement('li'), detail=document.createElement('div'),
          service=document.createElement('bdi'), interval=document.createElement('small'),
          state=document.createElement('small'), button=document.createElement('button');
        service.textContent=row.service_id;
        interval.textContent=t.format(new Date(row.start_at))+' → '+t.format(new Date(row.end_at));
        state.textContent=tr(...labels[row.state]);
        detail.append(service,interval,state);
        button.type='button';button.disabled=locked;button.textContent=tr('بازکردن نوبت','Open appointment');
        button.setAttribute('aria-label',button.textContent+' · '+row.service_id+' · '+interval.textContent);
        button.addEventListener('click',()=>open(row.appointment_id));
        item.append(detail,button);list.append(item);
      }
      root.append(list);
      if(result.next){
        const next=document.createElement('button');
        next.type='button';next.className='calendar-agenda-next';
        next.textContent=tr('صفحهٔ بعد','Next page');
        next.addEventListener('click',()=>void load(query,result.next));
        root.append(next);
      }
    }
    if(focus) status.focus({preventScroll:true});
  }
  function mount(root,lang,open,locked){mountPoint={root,lang,open,locked};draw();}
  function reset(){
    const request=running;
    running=null;request?.abort();mountPoint=null;query=null;result=null;issue=null;draft.branch='';draft.day='';
  }
  function show(branch,day){
    draft.branch=branch;draft.day=day;
    if(day)void load({branch,day});
  }
  function changed(record){
    if (!draft.branch) draft.branch=record.branch_id;
    if (query?.branch===record.branch_id) void load(query);
  }
  globalThis.ABC_CALENDAR_AGENDA=Object.freeze({mount,reset,changed,show});
})();
