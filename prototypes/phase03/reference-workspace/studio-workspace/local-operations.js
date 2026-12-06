'use strict';
(() => {
  const base='/__abc_local/v1';
  const moduleSteps={
    calendar:['book','complete'],studio:['studio','withdraw'],stock:['reserve','consume','receive'],
    pos:['invoice','reverse'],reports:['reconcile'],
  };
  const names={
    book:['ثبت نوبت ساختگی کوتاهی','Book fictional haircut'],
    studio:['ایجاد نشست و ظاهر با رضایت آزمایشی','Create a session and look with fixture consent'],
    reserve:['رزرو ۴ واحد مواد','Reserve 4 material units'],
    complete:['ثبت انجام خدمت توسط متخصص نمونه','Record completed service as fixture specialist'],
    consume:['ثبت مصرف ۴ واحد مواد','Record consumption of 4 material units'],
    receive:['ثبت دریافت محمولهٔ ساختگی','Record receipt of a fictional lot'],
    invoice:['صدور فاکتور آزمایشی','Post fixture invoice'],
    reverse:['ثبت برگشت آزمایشی توسط مدیر','Reverse fixture invoice as manager'],
    reconcile:['تطبیق صورت‌حساب ساختگی','Reconcile the synthetic statement'],
    withdraw:['پس‌گرفتن رضایت تصویری نمونه','Withdraw fixture visual consent'],
  };
  const title={
    home:['مسیر آزمایشی نوبت تا گزارش','Local booking-to-report journey'],
    calendar:['نوبت و انجام خدمت','Appointment and completion'],
    studio:['نشست و ظاهر متصل به نوبت','Appointment-linked session and look'],
    stock:['رزرو، مصرف و دریافت مواد','Reserve, consume and receive materials'],
    pos:['فاکتور و برگشت آزمایشی','Fixture invoice and reversal'],
    reports:['تطبیق مالی آزمایشی','Fixture reconciliation'],
  };

  function element(tag, value, attrs={}) {
    const el=document.createElement(tag);
    if(value!==undefined)el.textContent=value;
    for(const [key,v] of Object.entries(attrs))el.setAttribute(key,v);
    return el;
  }

  async function request(path, state) {
    const options={credentials:'same-origin',cache:'no-store'};
    if(state)Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(state)});
    const response=await fetch(base+path,options);
    if(!response.ok)throw new Error(response.status===409?'STALE_JOURNEY':'LOCAL_UNAVAILABLE');
    const data=await response.json();
    if(data.scope!=='SYNTHETIC_ONLY'||data.execution_authorized===true||
       data.external_effect===true||data.phase10_release_approved===true)throw new Error('LOCAL_UNAVAILABLE');
    return data;
  }

  function mount({page,lang,main,navigate}) {
    if(!main||!Object.hasOwn(title,page))return;
    const en=lang==='en';
    const tr=(fa,eng)=>en?eng:fa;
    const label=(key)=>names[key]?.[en?1:0]||'';
    const num=(value)=>value===null?'—':new Intl.NumberFormat(en?'en':'fa-IR').format(value);
    const panel=element('section',undefined,{class:'card pad local-operation-panel','data-local-page':page,
      'aria-labelledby':'abc-local-title'});
    panel.append(element('h2',title[page][en?1:0],{id:'abc-local-title'}),
      element('p',tr('دادهٔ ساختگی، فقط روی این رایانه؛ بدون پرداخت یا مجوز عرضه.',
        'Fictional data on this computer only. No payment or release authorization.'),{class:'mini'}));
    const status=element('p',tr('در حال خواندن وضعیت…','Loading journey…'),{role:'status','aria-live':'polite'});
    const content=element('div');
    panel.append(status,content);
    if(page==='home'){
      for(const box of main.querySelectorAll('.metrics, .home-grid, .salon-status'))box.hidden=true;
      main.insertBefore(panel,main.querySelector('.quick')||main.querySelector('footer'));
    }else if(page==='studio'){
      main.insertBefore(panel,main.querySelector('.workbench')||main.querySelector('footer'));
    }else{
      main.querySelector('.unavailable')?.replaceWith(panel);
    }

    const nextPage=(action)=>Object.keys(moduleSteps).find(key=>moduleSteps[key].includes(action));
    const refs=(state,keys)=>state.completed.filter(row=>keys.includes(row.step));
    const message=(error)=>error.message==='STALE_JOURNEY'?
      tr('وضعیت به‌روز شد؛ دوباره مرحله را بررسی کن.','Journey refreshed; check the current step.'):
      tr('ارتباط محلی در دسترس نیست. نتیجه‌ای ثبت‌شده نمایش داده نمی‌شود.',
         'The local connection is unavailable. No completion is shown.');

    function paint(state) {
      if(!panel.isConnected)return;
      if(state.schema!=='abc.phase10.local-acceptance.v1')throw new Error('LOCAL_UNAVAILABLE');
      const current=state.next_action;
      const statusText=current?tr('گام بعد: ','Next: ')+label(current):
        tr('مسیر ساختگی کامل شد؛ فاز ۱۰ رسماً بسته نشده است.',
           'Synthetic journey complete. Phase 10 is not formally accepted.');
      status.textContent=statusText;
      content.replaceChildren();

      if(page==='calendar'&&state.appointment){
        const time=new Intl.DateTimeFormat(en?'en-GB':'fa-IR',{timeZone:'Asia/Tehran',hour:'2-digit',
          minute:'2-digit',hourCycle:'h23'});
        const row=element('p',tr('نوبت کوتاهی، ساعت تهران: ','Haircut appointment, Tehran time: '));
        row.append(element('bdi',time.format(new Date(state.appointment.start_at)),{dir:'ltr'}));
        content.append(row);
      }
      if(page==='home'||page==='stock'){
        content.append(element('div',tr('موجودی: ','On hand: ')+num(state.stock.on_hand)+
          tr(' · رزرو: ',' · Reserved: ')+num(state.stock.reserved)+
          tr(' · قابل استفاده: ',' · Available: ')+num(state.stock.available),{id:'fixture-stock-values'}));
      }
      if(page==='pos'||page==='reports'){
        content.append(element('p',tr('تعداد فاکتور: ','Invoice count: ')+num(state.invoice.count),
          {id:'fixture-invoice-count'}));
        const amount=element('p',tr('خالص دفتر آزمایشی: ','Fixture journal net: '),{id:'fixture-invoice-net'});
        amount.append(element('bdi',num(state.invoice.journal_net_minor)+' XTS',{dir:'ltr'}));
        content.append(amount);
      }
      if(page==='reports'){
        const p=element('p',tr('خالص صورت‌حساب ساختگی: ','Reconciled fixture net: '),{id:'fixture-reconciled-net'});
        p.append(element('bdi',state.reconciliation.net_minor===null?'—':
          num(state.reconciliation.net_minor)+' XTS',{dir:'ltr'}));
        content.append(p,element('p',tr('تسویهٔ واقعی در دسترس نیست.','Real settlement unavailable.'),{class:'mini'}));
      }

      if(page==='studio'&&state.studio_ids.length){
        const group=element('section');
        group.append(element('h3',tr('جست‌وجوی شناسه‌های نشست و ظاهر','Search session and look IDs')));
        const buttons=element('div',undefined,{class:'toolrow'});
        const result=element('ul',undefined,{id:'fixture-search-results','aria-live':'polite'});
        for(const id of state.studio_ids){
          const kind=id.startsWith('fx-session-')?'session':'look';
          const search=element('button',kind==='session'?tr('جست‌وجوی نشست','Find session'):
            tr('جست‌وجوی ظاهر','Find look'),{type:'button','data-fixture-search':kind});
          search.addEventListener('click',async()=>{
            search.disabled=true;
            result.replaceChildren();
            try{
              const data=await request('/studio?prefix='+encodeURIComponent(id));
              if(data.results.length===0)result.append(element('li',tr('نتیجه‌ای در دسترس نیست.','No result available.')));
              else for(const row of data.results)result.append(element('li',row.id,{dir:'ltr'}));
            }catch(error){result.append(element('li',message(error)));}finally{search.disabled=false;}
          });
          buttons.append(search);
        }
        group.append(buttons,result);
        content.append(group);
      }

      const actions=element('div',undefined,{class:'toolrow'});
      if(current&&nextPage(current)===page){
        const go=element('button',label(current),{type:'button',class:'primary','data-fixture-action':current});
        go.addEventListener('click',async()=>{
          go.disabled=true;
          try{paint(await request('/actions',{action:current,revision:state.revision}));}
          catch(error){
            if(error.message==='STALE_JOURNEY'){
              try{paint(await request('/state'));status.textContent=message(error);}
              catch(refreshError){status.textContent=message(refreshError);}
            }else{
              status.textContent=message(error);
              if(go.isConnected)go.disabled=false;
            }
          }
        });
        actions.append(go);
      }else if(current){
        const target=nextPage(current);
        const jump=element('button',tr('رفتن به گام بعد','Open next step'),{
          type:'button','data-fixture-next':target});
        jump.addEventListener('click',()=>navigate(target));
        actions.append(jump);
      }
      const timeline=refs(state,page==='home'?Object.keys(names):moduleSteps[page]||[]);
      if(timeline.length){
        const details=element('details');
        details.append(element('summary',tr('شواهد ثبت‌شده','Recorded evidence')));
        const list=element('ul',undefined,{id:'fixture-receipts'});
        for(const row of timeline){
          const item=element('li',label(row.step)+' ');
          item.append(element('bdi',row.receipt_sha256,{dir:'ltr'}));
          list.append(item);
        }
        details.append(list);
        content.append(details);
      }
      content.append(actions);
    }

    request('/state').then(paint).catch((error)=>{status.textContent=message(error);});
  }
  globalThis.ABC_PHASE10_LOCAL=Object.freeze({mount});
})();
