"use strict";

(() => {
  const panel = document.querySelector("#answer-review");
  const list = document.querySelector("#answer-review-cases");
  const form = document.querySelector("#answer-review-form");
  const answer = document.querySelector("#review-answer-id");
  const value = document.querySelector("#review-new-value");
  const report = document.querySelector("#report-answer-conflict");
  const retry = document.querySelector("#retry-review");
  const status = document.querySelector("#answer-review-status");
  const slot = "abc-studio-answer-review-intent";
  const label = {YES:"بله",NO:"خیر",UNKNOWN:"نامشخص",UNSURE:"مطمئن نیستم",
    SUBTLE:"ملایم",BOLD:"چشمگیر",LOW:"کم",FLEXIBLE:"انعطاف‌پذیر",
    KEEP_PREVIOUS:"حفظ پاسخ قبلی",USE_SUBMITTED:"پذیرش پاسخ جدید"};
  let session = null, review = null, busy = false, pending = null;

  function renderValues() {
    const selected = review?.reviewable.find(item => item.answer_id === answer.value);
    value.replaceChildren(new Option("انتخاب پاسخ متفاوت", ""),
      ...(selected?.alternatives ?? []).map(v => new Option(label[v] ?? v,v)));
  }

  function render() {
    panel.hidden = !session || !review || (!review.reviewable.length && !review.cases.length);
    if (panel.hidden) return;
    form.hidden = review.reviewable.length === 0 || Boolean(pending);
    report.disabled = busy;
    retry.hidden = !pending;
    retry.disabled = busy;
    answer.replaceChildren(new Option("انتخاب پاسخ", ""),
      ...review.reviewable.map(a => new Option(a.text + " · " + (label[a.value] ?? a.value), a.answer_id)));
    renderValues();
    list.replaceChildren(...review.cases.map(c => {
      const item = document.createElement("li");
      const outcome = c.resolution_id
        ? "تصمیم متخصص: " + (label[c.choice] ?? c.choice)
        : (c.allowed_choices.length ? "منتظر تصمیم متخصص" : "متوقف؛ نیازمند بازبینی تخصصی خارج از نمونه");
      const prompt = document.createElement("bdi");
      prompt.lang = "en";
      prompt.textContent = c.question_text;
      item.append(prompt, " · پاسخ قبلی: " + (label[c.previous_value] ?? c.previous_value) +
        " · پاسخ جدید: " + (label[c.submitted_value] ?? c.submitted_value) + " · " + outcome + " ");
      for (const choice of c.allowed_choices) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = label[choice];
        button.disabled = busy || Boolean(pending);
        button.addEventListener("click", () => void submit("resolve-conflict", {conflict_id:c.conflict_id,choice}));
        item.append(button);
      }
      return item;
    }));
  }

  async function submit(operation, body) {
    if (!session || busy) return;
    const active = session;
    const op = pending ?? {sessionId:active.session_id,version:active.state_version,
                            key:crypto.randomUUID(),operation,body};
    busy = true;
    try {
      sessionStorage.setItem(slot, JSON.stringify(op));
      pending = op;
      render();
      const response = await fetch(`/_studio/consultations/${active.session_id}/${op.operation}`,{
        method:"POST",cache:"no-store",signal:AbortSignal.timeout(10000),
        headers:{"X-ABC-Studio-Preview":"1","Content-Type":"application/json",
                 "Idempotency-Key":op.key,"X-Expected-State-Version":String(op.version)},
        body:JSON.stringify(op.body)
      });
      if (active !== session) return;
      if (response.ok || (response.status >= 400 && response.status < 500)) {
        pending = null;
        sessionStorage.removeItem(slot);
      }
      status.textContent = response.ok ? "بازبینی ثبت شد."
        : pending ? "تأیید بازبینی دریافت نشد. دوباره تلاش کنید."
        : "بازبینی مجاز نبود. وضعیت جلسه را دوباره بررسی کنید.";
      if (response.ok || !pending) document.dispatchEvent(new CustomEvent("studio:review-written",{detail:active}));
    } catch (_) {
      if (active === session) status.textContent = "تأیید بازبینی دریافت نشد. دوباره تلاش کنید.";
    } finally {
      busy = false;
      if (active === session) render();
    }
  }

  answer.addEventListener("change",renderValues);
  form.addEventListener("submit",event=>{
    event.preventDefault();
    if (answer.value && value.value) void submit("answer-conflict",{answer_id:answer.value,submitted_value:value.value});
  });
  retry.addEventListener("click",()=>{if (pending) void submit(pending.operation,pending.body);});
  document.addEventListener("studio:session",()=>{
    session = null;
    review = null;
    pending = null;
    status.textContent = "";
    render();
  });
  document.addEventListener("studio:answer-review",({detail})=>{
    session = detail.session;
    review = detail.review;
    try {
      const saved=JSON.parse(sessionStorage.getItem(slot) ?? "null");
      pending=saved?.sessionId===session.session_id && saved.version===session.state_version ? saved : null;
    } catch (_) {
      pending = null;
    }
    render();
  });
})();
