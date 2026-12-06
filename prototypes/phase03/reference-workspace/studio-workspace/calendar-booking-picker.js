(() => {
  'use strict';
  const endpoint='/_calendar/v1/booking-choices';
  let state,mountPoint;
  const blank=()=>({branch:'',service:'',day:'',staff:'',slot:'',branches:null,services:null,slots:null,
    busy:false,error:null,request:null,attempted:false});
  state=blank();
  const copy={
    initial:['از فهرست شعبه، خدمت و زمان انتخاب کنید.','Choose a branch, service and time.'],
    loading:['در حال بررسی گزینه‌های مجاز…','Checking available options…'],
    denied:['این گزینه برای حساب شما قابل استفاده نیست.','This option is not available to your account.'],
    failure:['گزینه‌ها دریافت نشدند. دوباره تلاش کنید.','Options could not be loaded. Try again.'],
    branches:['شعبه‌ای برای ثبت از این مسیر در دسترس نیست.','No branch is available for this booking flow.'],
    services:['خدمت فعالی برای این شعبه پیدا نشد.','No active service for this branch.'],
    slots:['برای این خدمت و روز، زمان آزاد پیدا نشد.','No available times for this service and day.'],
    stale:['این زمان دیگر آزاد نیست. فهرست را تازه کردم؛ زمان دیگری انتخاب کنید.','That time is no longer available. Choose another from the refreshed options.']
  };
  function reset(){
    state.request?.abort();
    globalThis.ABC_CALENDAR_CUSTOMER.booking.clear();
    state=blank();mountPoint=null;
  }
  function params(){
    if(!state.branch) return {};
    if(!state.services || !state.service || !state.day) return {branch:state.branch};
    return {branch:state.branch,service:state.service,day:state.day};
  }
  async function load(q,stale=false){
    state.request?.abort();
    const request=new AbortController(), kind=q.day?'slots':q.branch?'services':'branches';
    state.request=request;state.busy=true;state.error=null;state.attempted=true;
    if(kind==='slots'){state.slots=null;state.staff='';state.slot='';}
    render();
    const timer=setTimeout(()=>request.abort(),12000);
    try {
      const r=await fetch(endpoint+'?'+new URLSearchParams(q),{
        credentials:'same-origin',cache:'no-store',redirect:'error',headers:{Accept:'application/json'},signal:request.signal
      });
      if(state.request!==request)return;
      if(!r.ok){state.error=r.status===401||r.status===403?'denied':'failure';return;}
      const out=await r.json();
      if(state.request!==request)return;
      const id=v=>typeof v==='string' && v.length>0 && v.length<=128;
      if(out.kind!==kind||!Array.isArray(out.items)||out.items.length>(kind==='slots'?5000:256)||
          (q.branch && out.branch_id!==q.branch) ||
          (q.day && (out.day!==q.day || out.service_id!==q.service))) throw Error();
      if(kind==='branches' && out.items.some(v=>!id(v)))throw Error();
      if(kind==='services' && out.items.some(v=>!id(v?.service_id)||!Number.isInteger(v.minutes)))throw Error();
      if(kind==='slots'){
        new Intl.DateTimeFormat('en',{timeZone:out.timezone});
        if(out.items.some(v=>!id(v?.specialist_id)||!Number.isFinite(Date.parse(v.start_at))||
           !Number.isFinite(Date.parse(v.end_at))||Date.parse(v.end_at)<=Date.parse(v.start_at)))throw Error();
        state.zone=out.timezone;
      }
      state[kind]=out.items;
      if(stale&&out.items.length)state.error='stale';
    } catch {if(state.request===request)state.error='failure';}
    finally{
      clearTimeout(timer);
      if(state.request===request){state.request=null;state.busy=false;render();}
    }
  }
  function render(focusName){
    if(!mountPoint?.root.isConnected)return;
    const {root,lang,book,locked}=mountPoint;
    const t=(fa,en)=>lang==='fa'?fa:en;
    const active=root.contains(document.activeElement)?document.activeElement.name:null;
    root.innerHTML='<form><fieldset><label>'+t('شعبه','Branch')+'<select name="branch" required></select></label>'+
     '<label>'+t('خدمت','Service')+'<select name="service" required></select></label>'+
     '<label>'+t('روز نوبت','Appointment date')+'<input name="day" type="date" dir="ltr" min="2000-01-01" max="2099-12-31" required></label>'+
     '<label>'+t('متخصص','Specialist')+'<select name="staff" required></select></label>'+
     '<label>'+t('زمان آزاد','Available time')+'<select name="slot" required></select></label>'+
     '<section class="customer-widget"></section>'+
     '<button class="primary" type="submit">'+t('تأیید و ثبت نوبت','Confirm and book')+
     '</button></fieldset></form><p class="calendar-picker-status" role="status"></p>';
    const f=root.querySelector('form');
    f.querySelector('fieldset').disabled=locked;
    function select(name,placeholder,items,value){
      const el=f.elements[name];
      el.add(new Option(placeholder,''));
      for(const [caption,key] of items)el.add(new Option(caption,key));
      el.value=value;el.disabled=!items.length;return el;
    }
    select('branch',t('انتخاب شعبه','Choose branch'),(state.branches||[]).map(x=>[x,x]),state.branch);
    select('service',t('انتخاب خدمت','Choose service'),(state.services||[]).map(x=>[
      x.service_id+' · '+x.minutes+' '+t('دقیقه','min'),x.service_id]),state.service);
    const staff=[...new Set((state.slots||[]).map(x=>x.specialist_id))];
    select('staff',t('انتخاب متخصص','Choose specialist'),staff.map(x=>[x,x]),state.staff);
    const slots=(state.slots||[]).filter(x=>x.specialist_id===state.staff);
    const time=state.zone&&new Intl.DateTimeFormat(lang==='fa'?'fa-IR':'en-GB',{
      hour:'2-digit',minute:'2-digit',timeZoneName:'shortOffset',timeZone:state.zone
    });
    select('slot',t('انتخاب زمان','Choose time'),slots.map(x=>[time.format(new Date(x.start_at)),x.start_at]),state.slot);
    f.elements.day.value=state.day;f.elements.day.disabled=!state.service;
    const customer=globalThis.ABC_CALENDAR_CUSTOMER.booking;
    const button=f.querySelector('button[type="submit"]');
    function syncButton(){button.disabled=locked||state.busy||!state.slot||!customer.selected();}
    customer.mount(f.querySelector('.customer-widget'),lang,state.branch,locked,syncButton);
    syncButton();
    f.addEventListener('change',e=>{
      const {name,value}=e.target;
      if(!['branch','service','day','staff','slot'].includes(name))return;
      state[name]=value;
      if(name==='branch'){
        state.service='';state.day='';state.services=null;state.slots=null;state.staff='';state.slot='';
        if(value){void load({branch:value});return;}
      }
      if(name==='service'||name==='day'){
        state.slots=null;state.staff='';state.slot='';
        if(state.service&&state.day){void load(params());return;}
      }
      if(name==='branch'||name==='service'||name==='day'){
        state.request?.abort();state.request=null;state.busy=false;state.error=null;
      }
      if(name==='staff')state.slot='';
      render(name);
    });
    f.addEventListener('submit',e=>{
      e.preventDefault();e.stopPropagation();
      const picked=slots.find(x=>x.start_at===state.slot);
      const client=customer.selected();
      if(locked||state.busy||!picked||!client)return;
      book({branch_id:state.branch,service_id:state.service,specialist_id:picked.specialist_id,
         client_id:client,start_at:picked.start_at,end_at:picked.end_at},state.day);
    });
    const status=state.busy?'loading':state.error||(!state.branches?.length&&state.branches?'branches':
      state.services&&!state.services.length?'services':state.slots&&!state.slots.length?'slots':'initial');
    root.querySelector('.calendar-picker-status').textContent=t(...copy[status]);
    if(state.error==='failure' || state.error==='denied'){
      const retry=document.createElement('button');
      retry.type='button';retry.textContent=t('دریافت دوباره','Reload options');retry.disabled=locked;
      retry.addEventListener('click',()=>void load(params()));
      root.append(retry);
    }
    if(focusName||active)f.elements[focusName||active]?.focus({preventScroll:true});
  }
  function mount(root,lang,book,locked){
    mountPoint={root,lang,book,locked};
    if(!state.attempted)void load({});else render();
  }
  function rejected(code){
    if (!mountPoint?.root.isConnected)return;
    if(code==='appointment_service_unreleased'){
      state.service='';state.services=null;state.slots=null;state.staff='';state.slot='';
      void load({branch:state.branch});
    } else if(['appointment_slot_conflict','appointment_capacity_conflict','appointment_staff_unavailable'].includes(code)){
      void load(params(),true);
    }else if(code==='appointment_client_unavailable'){globalThis.ABC_CALENDAR_CUSTOMER.booking.history();}
    else if(code==='unauthenticated'){reset();}
  }
  function booked(){
    if (!mountPoint?.root.isConnected)return;
    globalThis.ABC_CALENDAR_CUSTOMER.booking.history();
    void load(params());
  }
  globalThis.ABC_CALENDAR_PICKER=Object.freeze({mount,reset,rejected,booked});
})();
