(() => {
  'use strict';
  const uuid=/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/;
  const copy={
    fa:{title:'مشاورهٔ حضوری',start:'آماده‌کردن مشاوره برای همین نوبت',
      scope:'فقط متخصص همین نوبت می‌تواند مشاوره را آماده کند.',
      pending:'در حال بررسی نوبت…',linked:'مشاوره به همین نوبت متصل شد.',
      held:'این کار رضایت ثبت نمی‌کند و عکس‌برداری یا پردازش هوش مصنوعی را فعال نمی‌کند.',
      denied:'نوبت برای حساب شما قابل اتصال نیست.',retry:'پاسخ قطعی نرسید. برای بررسی، همان درخواست را دوباره بزنید.'},
    en:{title:'In-salon consultation',start:'Prepare consultation for this appointment',
      scope:'Only the specialist assigned to this appointment can prepare it.',
      pending:'Checking the appointment…',linked:'Consultation linked to this appointment.',
      held:'This does not record consent or enable photography or AI processing.',
      denied:'This appointment cannot be linked by your account.',retry:'No confirmed response. Retry the same request to check.'}
  };
  function mount(root,appointment,lang,disabled) {
    const id=appointment.appointment_id;
    if (!uuid.test(id) || !['CONFIRMED','IN_SERVICE'].includes(appointment.state)) return;
    const t=copy[lang]||copy.en;
    const title=document.createElement('h3'), detail=document.createElement('p'),
          status=document.createElement('p'), button=document.createElement('button');
    title.textContent=t.title;
    detail.textContent=t.scope;
    status.setAttribute('role','status');
    button.className='primary';
    button.type='button'; button.textContent=t.start; button.disabled=disabled;
    root.append(title,detail,button,status);
    button.addEventListener('click',async () => {
      if (button.disabled) return;
      button.disabled=true;
      status.textContent=t.pending;
      const controller=new AbortController();
      const timer=setTimeout(()=>controller.abort(),12000);
      try {
        const r=await fetch('/v1/consultations',{
          method:'POST',credentials:'same-origin',redirect:'error',cache:'no-store',
          headers:{Accept:'application/json','Content-Type':'application/json','Idempotency-Key':'salon.appointment.'+id},
          body:JSON.stringify({appointment_id:id,branch_id:appointment.branch_id,scope:'IN_SALON_SHARED_SCREEN'}),
          signal:controller.signal
        });
        if (!r.ok) {
          status.textContent=[401,403].includes(r.status)?t.denied:t.retry;
          return;
        }
        const obj=await r.json();
        if (!obj || !uuid.test(obj.session_id) || obj.appointment_id!==id ||
            obj.branch_id!==appointment.branch_id || obj.tenant_id!==appointment.tenant_id ||
            obj.client_id!==appointment.client_id || obj.service_id!==appointment.service_id ||
            obj.specialist_id!==appointment.specialist_id || obj.scope!=='IN_SALON_SHARED_SCREEN') throw Error();
        status.textContent=t.linked+' '+t.held;
        if (document.querySelector('meta[name="abc-consent-lab"]') && !root.querySelector('.consent-lab-reference')) {
          const group=document.createElement('p'), code=document.createElement('bdi'), link=document.createElement('a');
          group.className='consent-lab-reference';
          code.dir='ltr'; code.textContent=obj.session_id;
          link.href='/workspace/consent-lab.html';
          link.textContent=lang==='fa'?'آزمایش رضایت (با شناسهٔ مشاوره)':'Consent lab (use this consultation reference)';
          group.append(link,document.createElement('br'),code); root.append(group);
        }
      } catch { status.textContent=t.retry; }
      finally { clearTimeout(timer); button.disabled=disabled; }
    });
  }
  globalThis.ABC_APPOINTMENT_CONSULTATION=Object.freeze({mount});
})();
