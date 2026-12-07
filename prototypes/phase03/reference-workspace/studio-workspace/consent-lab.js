(() => {
  'use strict';
  const purposes=['CAPTURE','AI_PROCESSING'];
  if(document.querySelector('meta[name="abc-private-preview"]')) purposes.push('PREVIEW_STORAGE');
  const endpoint='/_calendar/v1/synthetic-consent/';
  const uuid=/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;
  const text={
    fa:{title:'رضایت مشاورهٔ حضوری',notice:'فقط آزمایش با دادهٔ ساختگی. هیچ عکس، اطلاعات واقعی یا پردازش هوش مصنوعی در این صفحه ثبت یا اجرا نمی‌شود.',
      session:'شناسهٔ مشاورهٔ آزمایشی',open:'خواندن وضعیت مجوزها',back:'بازگشت به تقویم',
      CAPTURE:'عکس‌برداری',AI_PROCESSING:'پردازش هوش مصنوعی',PREVIEW_STORAGE:'نگهداری پیش‌نمایش',
      CAPTURE_DETAIL:'این انتخاب فقط برای ثبت تصویر در همان مشاوره است و مجوز پردازش تصویر نیست.',
      AI_PROCESSING_DETAIL:'این انتخاب فقط برای پردازش در همان مشاوره است و مجوز ثبت تصویر نیست.',
      PREVIEW_STORAGE_DETAIL:'فقط برای نگهداری خصوصیِ پیش‌نمایش ساختگیِ همین مشاوره؛ اجازهٔ انتشار یا پردازش نیست.',
      MISSING:'ثبت نشده',PENDING_VERIFICATION:'در انتظار بررسی مستقل',ACTIVE:'شاهد معتبر آزمایشی',
      REJECTED:'رد شده',WITHDRAWN:'لغو شده',EXPIRED:'منقضی شده',
      choice:'این انتخاب آزمایشی را تأیید می‌کنم.',ack:'ثبت انتخاب',approve:'تأیید شاهد',reject:'رد شاهد',withdraw:'لغو همین مجوز',check:'بررسی اعتبار',
      denied:'این مجوز معتبر نیست یا حساب شما دسترسی ندارد.',conflict:'شاهد تغییر کرده است یا هنوز باز است. وضعیت را دوباره بخوانید.',
      transport:'پاسخ قطعی دریافت نشد. دوباره بررسی کنید.',checked:'شاهد معتبر آزمایشی است؛ اجرای هیچ اقدامی مجاز نیست.',busy:'در حال بررسی…',read:'وضعیت خوانده شد.'},
    en:{title:'In-salon consent',notice:'Synthetic testing only. No photography, real customer data or AI processing is accepted or performed here.',
      session:'Test consultation reference',open:'Read consent status',back:'Back to calendar',CAPTURE:'Photo capture',AI_PROCESSING:'AI processing',PREVIEW_STORAGE:'Preview storage',
      CAPTURE_DETAIL:'This choice is only for capture in the same consultation. It does not authorize AI processing.',
      AI_PROCESSING_DETAIL:'This choice is only for processing in the same consultation. It does not authorize capture.',
      PREVIEW_STORAGE_DETAIL:'Private storage for this synthetic consultation preview only. Not permission to publish or process.',
      MISSING:'Not recorded',PENDING_VERIFICATION:'Awaiting independent review',ACTIVE:'Verified synthetic evidence',REJECTED:'Rejected',WITHDRAWN:'Withdrawn',EXPIRED:'Expired',
      choice:'I acknowledge this test choice.',ack:'Record choice',approve:'Approve evidence',reject:'Reject evidence',withdraw:'Withdraw this purpose',
      check:'Check authority',denied:'Evidence is not valid or this account is out of scope.',conflict:'The evidence changed or is already open. Read the latest status.',
      transport:'No confirmed response. Try checking again.',checked:'Synthetic evidence verified; execution remains disabled.',busy:'Checking…',read:'Status retrieved.'}
  };
  const form=document.querySelector('#open'),field=document.querySelector('#session'), cards=document.querySelector('#purposes');
  const message=document.querySelector('#status'), locale=document.querySelector('#locale');
  let lang='fa', sid='', status='', busy=false, receipt=new Map(), commands=new Map();
  const show=(tag,s)=>Object.assign(document.createElement(tag),{textContent:s});
  const tr=key=>text[lang][key]||key;
  function render() {
    document.documentElement.lang=lang; document.documentElement.dir=lang==='fa'?'rtl':'ltr';
    for(const node of document.querySelectorAll('[data-copy]')) node.textContent=tr(node.dataset.copy);
    cards.setAttribute('aria-label',lang==='fa'?'هدف‌های مجوز':'Consent purposes');
    locale.textContent=lang==='fa'?'English':'فارسی';locale.lang=lang==='fa'?'en':'fa';
    message.textContent=status?tr(status):'';
    field.disabled=busy; form.querySelector('button').disabled=busy; locale.disabled=busy;
    cards.replaceChildren();
    for(const purpose of purposes) {
      const row=receipt.get(purpose);
      if(!row) continue;
      const card=show('article',''); card.dataset.purpose=purpose;
      card.append(show('h2',tr(purpose)),show('p',tr(purpose+'_DETAIL')));
      const state=show('p',tr(row.status));state.className='details';state.dataset.status=row.status;
      card.append(state);
      if (row.disclosure_version) {
        const version=show('bdi',row.disclosure_version);
        version.dir='ltr'; card.append(version);
      }
      const buttons=show('div','');buttons.className='actions';
      const button=(key,disabled=false)=>{
        const b=show('button',tr(key));b.type='button';b.disabled=busy||disabled;
        b.addEventListener('click',()=>void act(key,purpose,row));
        if (['ack','approve','check'].includes(key)) b.className='action-primary';
        buttons.append(b);return b;
      };
      if(row.actor_mode==='CLIENT' && ['MISSING','REJECTED','WITHDRAWN','EXPIRED'].includes(row.status)){
        const label=show('label','');label.className='choice';
        const item=document.createElement('input');item.type='checkbox';item.disabled=busy;
        label.append(item,show('span',tr('choice')));card.append(label);
        const b=button('ack',true);
        item.addEventListener('change',()=>{b.disabled=busy||!item.checked;});
      }
      if(row.actor_mode==='CLIENT' && ['PENDING_VERIFICATION','ACTIVE'].includes(row.status))button('withdraw');
      if(row.actor_mode==='REVIEWER' && row.status==='PENDING_VERIFICATION') {button('approve');button('reject');}
      if(row.actor_mode==='SPECIALIST')button('check');
      card.append(buttons);cards.append(card);
    }
    const actorMode=receipt.get('CAPTURE')?.actor_mode;
    window.dispatchEvent(new CustomEvent('abc:consent-context',{detail:{sessionId:sid,actorMode}}));
  }
  async function post(path, data) {
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
    try {
      const response=await fetch(path,{method:'POST',credentials:'same-origin',redirect:'error',cache:'no-store',
        headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(data),signal:controller.signal});
      if(!response.ok) throw Error(response.status===409?'conflict':response.status>=500?'transport':'denied');
      const row=await response.json();
      if(row?.purpose!==data.purpose || row.execution_authorized!==false) throw Error('transport');
      return row;
    } finally {clearTimeout(timer);}
  }
  function read(action,purpose,extras={}) {return post(endpoint+action,{session_id:sid,purpose,...extras});}
  async function run(task) {
    if(busy) return;
    busy=true;status='busy';render();
    try {status=await task();}
    catch(e){status=['denied','conflict'].includes(e.message)?e.message:'transport';}
    finally{busy=false;render();}
  }
  async function refresh(){
    const rows=await Promise.all(purposes.map(p=>read('status',p)));
    receipt=new Map(rows.map(r=>[r.purpose,r]));
    for (const row of rows) if (row.evidence_id===commands.get(row.purpose)) commands.delete(row.purpose);
    return 'read';
  }
  function act(action,purpose,row){
    return run(async()=>{
      if(action==='check'){
        try {
          const answer=await post('/_calendar/v1/consent-check',{session_id:sid,purpose});
          if(answer.evidence_verified!==true) throw Error('denied');
          receipt.set(purpose,await read('status',purpose));
          if(receipt.get(purpose).status!=='ACTIVE') throw Error('denied');
          return 'checked';
        } catch (error) {
          try {receipt.set(purpose,await read('status',purpose));}
          catch {receipt.delete(purpose);}
          throw error;
        }
      }
      const extras={evidence_id:row.evidence_id};
      if(action==='ack'){
        if (!commands.has(purpose)) commands.set(purpose,crypto.randomUUID());
        extras.evidence_id=commands.get(purpose);extras.disclosure_version='synthetic-consent.1';
      }
      const outcome=await read(action,purpose,extras);
      if(outcome.synthetic_only!==true) throw Error('transport');
      receipt.set(purpose,outcome);commands.delete(purpose);
      return outcome.status;
    });
  }
  form.addEventListener('submit',event=>{
    event.preventDefault();
    if(busy || !uuid.test(field.value)) return;
    if(sid!==field.value) {sid=field.value;commands.clear();}
    receipt.clear(); void run(refresh);
  });
  field.addEventListener('input',()=>{if(sid!==field.value){receipt.clear();status='';render();}});
  locale.addEventListener('click',()=>{lang=lang==='fa'?'en':'fa';render();});
  render();
})();
