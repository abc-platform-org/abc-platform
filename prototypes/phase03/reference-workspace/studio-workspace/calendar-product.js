(() => {
  'use strict';
  const endpoint = '/v1/appointments';
  const uid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;
  const states = {
    CONFIRMED:['تأیید شده','Confirmed'], REQUESTED:['درخواست شده','Requested'],
    IN_SERVICE:['در حال انجام','In service'], COMPLETED:['تکمیل شده','Completed'],
    CANCELLED:['لغو شده','Cancelled'], BLOCKED:['مسدود','Blocked']
  };
  const messages = {
    unauthenticated:['نشست معتبر نیست. پس از ورود دوباره تلاش کنید.','A verified session is required. Sign in and try again.'],
    appointment_not_found:['نوبت پیدا نشد یا به آن دسترسی ندارید.','Appointment not found or unavailable to your account.'],
    appointment_slot_conflict:['این زمان با نوبت دیگری تداخل دارد. زمان دیگری انتخاب کنید.','This time overlaps another booking. Choose a different time.'],
    appointment_capacity_conflict:['ظرفیت شعبه در این بازه پر است.','The branch is at capacity in this interval.'],
    appointment_staff_unavailable:['متخصص در بازهٔ انتخابی برای این خدمت شیفت ندارد.','The specialist has no eligible shift for this service in that interval.'],
    appointment_duration_invalid:['طول بازه با مدت خدمت یکسان نیست.','The interval does not match the service duration.'],
    appointment_client_unavailable:['این شناسهٔ مشتری برای شعبه قابل استفاده نیست.','This customer reference is not available to the branch.'],
    appointment_service_unreleased:['این خدمت برای ثبت نوبت فعال نیست.','This service is not released for booking.'],
    appointment_version_conflict:['نوبت قبلاً تغییر کرده است. پیش از جابه‌جایی دوباره آن را باز کنید.','The appointment has changed. Look it up again before rescheduling.'],
    appointment_role_denied:['نقش شما اجازهٔ این کار را ندارد.','Your role does not permit this action.'],
    invalid:['شناسه‌ها و بازه را بررسی کنید؛ پایان باید پس از شروع باشد.','Check the references and interval. The end must be after the start.'],
    unavailable:['پاسخ قابل تأیید دریافت نشد. دوباره تلاش کنید.','No verifiable response was received. Try again.'],
    uncertain:['نتیجه هنوز معلوم نیست. برای جلوگیری از ثبت دوباره، فقط همین درخواست را تکرار کنید.','The outcome is unknown. Retry this exact request to avoid a duplicate.'],
    denied:['سرویس درخواست را نپذیرفت. شناسه‌ها و دسترسی را بررسی کنید.','The service rejected the request. Check the references and permissions.'],
    booked:['نوبت ثبت شد.','Appointment booked.'],
    found:['نوبت از سرویس خوانده شد.','Appointment retrieved.'],
    moved:['زمان نوبت تغییر کرد.','Appointment rescheduled.']
  };
  const timeLabels = [
    ['start','شروع','Start'], ['end','پایان','End']
  ];
  const stamp = (wall, offset) => {
    if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(wall) || !/^[+-](?:0\d|1[0-3]):[0-5]\d$|^[+-]14:00$/.test(offset)) throw Error('invalid');
    const value = wall + ':00' + offset;
    if (!Number.isFinite(Date.parse(value))) throw Error('invalid');
    return value;
  };
  const state = {record:null, message:null, pending:null, busy:false, drafts:{},manual:false};
  let active = null;
  const translate = (lang, fa, en) => lang === 'fa' ? fa : en;

  async function call(command) {
    const headers = {Accept:'application/json'};
    if (command.body) {
      headers['Content-Type'] = 'application/json';
      headers['Idempotency-Key'] = command.key;
      if (command.version !== undefined) headers['X-Expected-State-Version'] = String(command.version);
    }
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 12000);
    try {
      const res = await fetch(command.url, {
        method:command.body ? 'POST' : 'GET', headers, body:command.body,
        credentials:'same-origin', redirect:'error', cache:'no-store', signal:controller.signal
      });
      const value = await res.json();
      if (!res.ok) {
        if (res.status >= 500) throw Error('unavailable');
        return {error:Object.hasOwn(messages,value?.error) ? value.error : 'denied'};
      }
      if (!value || typeof value.appointment_id !== 'string' || !uid.test(value.appointment_id)
        || (command.id && value.appointment_id !== command.id)
        || !Number.isSafeInteger(value.record_version) || value.record_version < 0
        || !Object.hasOwn(states,value.state)
        || !['branch_id','service_id','timezone','start_at','end_at'].every(x => typeof value[x] === 'string' && value[x])
        || !Number.isFinite(Date.parse(value.start_at)) || !Number.isFinite(Date.parse(value.end_at))
        || Date.parse(value.start_at) >= Date.parse(value.end_at)) throw Error('unavailable');
      new Intl.DateTimeFormat('en',{timeZone:value.timezone});
      return {value};
    } finally { clearTimeout(timeout); }
  }

  function formValues(form) {
    return Object.fromEntries(new FormData(form).entries());
  }

  function commandFor(kind, fields) {
    if (kind==='guided') return {url:endpoint,body:JSON.stringify(fields),key:crypto.randomUUID()};
    if (kind === 'lookup') {
      const id = fields.appointment.trim().toLowerCase();
      if (!uid.test(id)) throw Error('invalid');
      return {url:endpoint+'/'+id,id};
    }
    const data = {start_at:stamp(fields.start,fields.offset.trim()),end_at:stamp(fields.end,fields.offset.trim())};
    if (Date.parse(data.end_at) <= Date.parse(data.start_at)) throw Error('invalid');
    if (kind === 'move') {
      if (!state.record) throw Error('invalid');
      const id = state.record.appointment_id;
      return {url:endpoint+'/'+id+'/reschedule',id,body:JSON.stringify(data),key:crypto.randomUUID(),version:state.record.record_version};
    }
    for (const key of ['branch_id','service_id','specialist_id','client_id']) {
      data[key] = fields[key].trim();
      if (!data[key] || data[key].length > 120) throw Error('invalid');
    }
    return {url:endpoint,body:JSON.stringify(data),key:crypto.randomUUID()};
  }

  async function submit(kind, fields, day) {
    if (state.busy || (state.pending && kind !== 'retry')) return;
    const isRetry = Boolean(state.pending);
    let task = state.pending;
    if (!task) {
      try { task = {kind,day,command:commandFor(kind,fields)}; }
      catch { state.message='invalid'; draw(); return; }
    }
    state.busy=true;
    state.message=null;
    if (task.kind === 'lookup') state.record=null;
    draw();
    try {
      let {value,error} = await call(task.readback || task.command);
      if (!error && task.kind !== 'lookup' && !task.readback) {
        // An idempotency receipt can represent an older version. Read the current
        // authorized record before presenting a move action or confirming the view.
        task.readback={url:endpoint+'/'+value.appointment_id,id:value.appointment_id};
        ({value,error} = await call(task.readback));
      }
      if (error && (task.readback || isRetry)) throw Error('unavailable');
      state.pending=null;
      if (error) {
        if (['unauthenticated','appointment_not_found','appointment_version_conflict'].includes(error)) state.record=null;
        if (error==='unauthenticated') globalThis.ABC_CALENDAR_AGENDA?.reset();
        if (task.kind==='guided') globalThis.ABC_CALENDAR_PICKER?.rejected(error);
        state.message=error;
      } else {
        state.record=value;
        if (task.kind==='guided'){
          globalThis.ABC_CALENDAR_PICKER?.booked();
          globalThis.ABC_CALENDAR_AGENDA?.show(value.branch_id,task.day);
        } else if (task.kind !== 'lookup') globalThis.ABC_CALENDAR_AGENDA?.changed(value);
        state.drafts.lookup={appointment:value.appointment_id};
        delete state.drafts[task.kind === 'lookup' ? 'move' : task.kind];
        state.message={create:'booked',guided:'booked',lookup:'found',move:'moved'}[task.kind];
      }
    } catch {
      if (task.command.body) state.record=null;
      state.pending=task.command.body ? task : null;
      state.message=state.pending ? 'uncertain' : 'unavailable';
    } finally { state.busy=false; draw({focus:true}); }
  }

  function draw({focus=false}={}) {
    if (!active?.root.isConnected) return;
    const {root,lang} = active;
    const t = (...s) => translate(lang,...s);
    const field = (name,label,type='text',max=120) =>
      '<label>'+label+'<input dir="ltr" name="'+name+'" type="'+type+'" maxlength="'+max+'" required autocomplete="off" spellcheck="false"></label>';
    const times = () => timeLabels.map(([name,fa,en]) => field(name,t(fa,en),'datetime-local')).join('') +
      field('offset',t('اختلاف با ساعت جهانی (مثلاً ‎+03:30)','UTC offset (e.g. +03:30)'),'text',6);
    const section = (kind,title,button,fields,klass='') => '<form class="card calendar-panel '+klass+'" data-calendar-form="'+kind+'"><h2>'+title+'</h2><fieldset '+(state.busy||state.pending?'disabled':'')+'>'+fields+'<button class="primary" type="submit">'+button+'</button></fieldset></form>';
    const create = section('create',t('ثبت نوبت','Book an appointment'),t('ثبت نوبت','Book appointment'),
      field('branch_id',t('شناسهٔ شعبه','Branch reference'))+field('service_id',t('شناسهٔ خدمت','Service reference'))+
      field('specialist_id',t('شناسهٔ متخصص','Specialist reference'))+field('client_id',t('شناسهٔ مشتری','Customer reference'))+times());
    const lookup = section('lookup',t('پیگیری نوبت','Find an appointment'),t('خواندن نوبت','Find appointment'),
      field('appointment',t('شناسهٔ نوبت','Appointment ID'),'text',36));
    root.innerHTML = '<header class="calendar-heading"><span class="mini">SALON OS / ABC</span><h1 tabindex="-1">'+t('تقویم سالن','Salon calendar')+
      '</h1><p>'+t('ثبت، پیگیری و جابه‌جایی نوبت از سرویس سالن با شناسه‌های مجاز.','Book, look up, and reschedule appointments using authorized references.')+
      '</p></header><section class="card calendar-panel calendar-agenda"><h2>'+t('نوبت‌های شعبه','Branch appointments')+
      '</h2><div class="calendar-agenda-body"></div></section><section class="card calendar-panel calendar-picker"><h2>'+
      t('رزرو از زمان‌های آزاد','Book from available times')+'</h2><div class="calendar-picker-body"></div></section>'+
      '<div class="calendar-grid"><details class="calendar-manual" '+(state.manual?'open':'')+'><summary>'+
      t('ثبت دستی برای نقش‌های مجاز','Manual entry for supported roles')+'</summary>'+create+'</details>'+lookup+'</div><div class="calendar-result"></div>'+
      (state.pending ? '<button class="primary calendar-retry" type="button" '+(state.busy?'disabled':'')+'>'+t('تلاش دوباره با همان درخواست','Retry the same request')+'</button>' : '');
    const status=document.createElement('p');
    status.className='calendar-status';
    status.setAttribute('role','status');
    status.tabIndex=-1;
    status.textContent=state.busy ? t('در حال دریافت پاسخ…','Waiting for the service…') :
      state.message ? t(...messages[state.message]) : t('نتیجه پس از پاسخ سرویس نمایش داده می‌شود.','The result appears after the service responds.');
    root.querySelector('.calendar-grid').before(status);
    if (state.record) {
      const r=state.record, area=root.querySelector('.calendar-result');
      area.innerHTML='<section class="card calendar-panel" aria-labelledby="calendar-record-title"><h2 id="calendar-record-title">'+
        t('جزئیات نوبت','Appointment details')+'</h2><dl></dl></section>'+
        (r.state==='CONFIRMED' ? section('move',t('زمان جدید','New appointment time'),t('تأیید جابه‌جایی','Confirm reschedule'),times()) : '');
      const fmt=new Intl.DateTimeFormat(lang==='fa'?'fa-IR':'en-GB',{
        dateStyle:'medium',timeStyle:'short',timeZone:r.timezone
      });
      const rows=[
        [t('شناسه','Reference'),r.appointment_id,'ltr'], [t('وضعیت','Status'),t(...states[r.state])],
        [t('شعبه','Branch'),r.branch_id,'ltr'], [t('خدمت','Service'),r.service_id,'ltr'],
        [t('شروع','Start'),fmt.format(new Date(r.start_at))], [t('پایان','End'),fmt.format(new Date(r.end_at))],
        [t('منطقهٔ زمانی','Time zone'),r.timezone,'ltr']
      ];
      for (const [label,value,dir] of rows) {
        const term=document.createElement('dt'), detail=document.createElement('dd'), piece=document.createElement('bdi');
        term.textContent=label; piece.textContent=value;
        if (dir) piece.dir=dir;
        detail.append(piece); area.querySelector('dl').append(term,detail);
      }
      globalThis.ABC_APPOINTMENT_CONSULTATION?.mount(area.querySelector('section'),r,lang,Boolean(state.busy||state.pending));
    }
    root.querySelector('.calendar-manual')?.addEventListener('toggle',e=>{state.manual=e.target.open;});
    for (const form of root.querySelectorAll('[data-calendar-form]')) {
      const kind=form.dataset.calendarForm;
      for (const [name,value] of Object.entries(state.drafts[kind]||{})) if (form.elements[name]) form.elements[name].value=value;
      form.addEventListener('input',()=>{state.drafts[kind]=formValues(form);});
      form.addEventListener('submit',event=>{event.preventDefault();event.stopPropagation();void submit(kind,formValues(form));});
    }
    root.querySelector('.calendar-retry')?.addEventListener('click',()=>void submit('retry'));
    globalThis.ABC_CALENDAR_AGENDA?.mount(root.querySelector('.calendar-agenda-body'),lang,
      appointment=>void submit('lookup',{appointment}),Boolean(state.busy||state.pending));
    globalThis.ABC_CALENDAR_PICKER?.mount(root.querySelector('.calendar-picker-body'),lang,
      (fields,day)=>void submit('guided',fields,day),Boolean(state.busy||state.pending));
    if (focus) status.focus();
  }

  function mount({page,lang,main}) {
    active=null;
    if(page==='clients'){
      globalThis.ABC_CALENDAR_AGENDA?.reset();globalThis.ABC_CALENDAR_PICKER?.reset();
      globalThis.ABC_CALENDAR_CUSTOMER.mountDirectory(main,lang);return;
    }
    globalThis.ABC_CALENDAR_CUSTOMER.leaveDirectory();
    if (page!=='calendar') {globalThis.ABC_CALENDAR_AGENDA?.reset();globalThis.ABC_CALENDAR_PICKER?.reset();return;}
    const root=document.createElement('section');
    root.className='calendar-product';
    main.querySelector('.unavailable').replaceWith(root);
    active={root,lang};
    draw();
  }
  globalThis.ABC_CALENDAR_PRODUCT=Object.freeze({mount});
})();
