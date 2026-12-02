(function () {
  const C = window.BOOKING_CONFIG, A = window.Api;
  const $ = id => document.getElementById(id);
  const WD = ['日', '一', '二', '三', '四', '五', '六'];
  const st = { date: null, time: null, people: 2, booked: {}, lineName: '', canSend: true, busy: false, reqId: '' };
  const newReqId = () => (window.crypto && crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2));

  const show = id => { document.querySelectorAll('.screen').forEach(s => s.classList.toggle('on', s.id === id)); window.scrollTo(0, 0); };
  const toast = msg => { const t = $('toast'); t.textContent = msg; t.classList.add('on'); setTimeout(() => t.classList.remove('on'), 2600); };
  const fmtDate = ds => { const d = new Date(ds + 'T00:00:00'); return `${d.getMonth() + 1}/${d.getDate()}（${WD[d.getDay()]}）`; };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const displayName = () => $('name').value.trim() || st.lineName || '貴賓';
  // 低消：每 1～3 人一組，一組 $500（後端 liffMinSpend 同一公式）
  const spendFor = n => { const groups = Math.ceil(n / C.peopleFreeUpTo); return { groups, amount: groups * C.minSpend }; };
  const money = n => n.toLocaleString('en-US');

  function openDates() {
    const out = [], base = new Date(A.now()); base.setHours(0, 0, 0, 0);
    for (let i = 0; i < C.advanceDays; i++) {
      const d = new Date(base.getTime() + i * 86400000);
      if (C.openWeekdays.includes(d.getDay())) out.push({ ds: A.ymd(d), d, today: i === 0 });
    }
    return out;
  }
  const toMin = t => +t.slice(0, 2) * 60 + +t.slice(3);
  const fromMin = m => `${A.pad(Math.floor(m / 60))}:${A.pad(m % 60)}`;

  function slotsFor(ds) {
    const list = [], booked = st.booked[ds] || [], nowD = A.now();
    const isToday = ds === A.ymd(nowD), nowMin = nowD.getHours() * 60 + nowD.getMinutes() + C.sameDayLeadMinutes;
    for (let m = toMin(C.dayStart); m <= toMin(C.dayEnd); m += C.slotMinutes) {
      const t = fromMin(m);
      const taken = booked.filter(x => x === t).length >= C.perSlotCapacity;
      if (isToday && m < nowMin) continue;
      list.push({ t, taken });
    }
    return list;
  }

  function renderDates() {
    const box = $('dates'); box.innerHTML = '';
    openDates().forEach(({ ds, d, today }) => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'chip date' + (st.date === ds ? ' sel' : '');
      b.innerHTML = `<b>${d.getMonth() + 1}/${d.getDate()}</b><span>週${WD[d.getDay()]}${today ? '・今天' : ''}</span>`;
      b.onclick = () => { st.date = ds; st.time = null; renderDates(); renderSlots(); validate(); };
      box.appendChild(b);
    });
  }
  function renderSlots() {
    const box = $('slots'); box.innerHTML = '';
    if (!st.date) { box.innerHTML = '<div class="empty">請先選日期</div>'; return; }
    const list = slotsFor(st.date);
    if (!list.some(s => !s.taken)) { box.innerHTML = '<div class="empty">這天已經約滿，請選其他日期</div>'; return; }
    const groups = {};
    list.filter(s => !s.taken).forEach(s => (groups[s.t.slice(0, 2)] = groups[s.t.slice(0, 2)] || []).push(s));
    Object.keys(groups).forEach(h => {
      const g = document.createElement('div'); g.className = 'hourgroup';
      g.innerHTML = `<div class="h">${h}:00</div><div class="slots"></div>`;
      groups[h].forEach(s => {
        const b = document.createElement('button'); b.type = 'button';
        b.className = 'chip slot' + (st.time === s.t ? ' sel' : ''); b.textContent = s.t; b.disabled = s.taken;
        b.onclick = () => { st.time = s.t; renderSlots(); validate(); };
        g.querySelector('.slots').appendChild(b);
      });
      box.appendChild(g);
    });
  }
  function renderPeople() {
    $('p-val').textContent = st.people + ' 位';
    const sp = spendFor(st.people);
    $('p-spend').textContent = `${st.people} 位：${sp.groups} 組，低消 $${money(sp.amount)}`;
    $('agree-text').textContent = `我已了解，${st.people} 位到店低消 ${money(sp.amount)} 元`;
    $('p-minus').disabled = st.people <= C.peopleMin; $('p-plus').disabled = st.people >= C.peopleMax;
  }

  const phoneOk = () => A.phoneValid($('phone').value);
  const emailOk = () => !$('email').value.trim() || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test($('email').value.trim());
  function validate() {
    $('btn-submit').disabled = !(st.date && st.time && phoneOk() && emailOk() && $('agree').checked) || st.busy;
  }

  function resetForm() {
    st.date = null; st.time = null; st.people = 2;
    $('phone').value = ''; $('email').value = ''; $('name').value = st.lineName; $('agree').checked = false;
    renderDates(); renderSlots(); renderPeople(); validate();
  }

  function summaryHtml(rows) {
    return rows.map(r => r[0] === 'big' ? `<div class="big">${esc(r[1])}</div>` : `<div class="row"><span>${r[0]}</span><span>${esc(r[1])}</span></div>`).join('');
  }
  const phoneDisp = () => A.cleanPhone($('phone').value).replace(/^(09\d{2})(\d{3})(\d{3})$/, '$1 $2 $3');

  async function submit() {
    if (st.busy) return;
    st.busy = true; validate(); $('btn-submit').textContent = '確認中…';
    if (!st.reqId) st.reqId = newReqId();   // 同一次送出（網路重試、連按）用同一個編號，後端不會重複建立
    const phone = A.cleanPhone($('phone').value), email = $('email').value.trim(), name = displayName();
    let res;
    try {
      res = await A.book({ reqId: st.reqId, date: st.date, time: st.time, people: st.people, phone, email, name, lineName: st.lineName, agreeMinSpend: true });
    } catch (e) { res = { status: 'error' }; }
    st.busy = false; $('btn-submit').textContent = '送出預約'; validate();

    const when = `${fmtDate(st.date)} ${st.time}`;
    if (res.status !== 'error') st.reqId = '';   // 有了確定結果，下次送出換新編號
    if (res.status === 'ok') {
      const em = res.email || email;
      const shownName = res.name || name;
      const msg = `我已預約 ${fmtDate(st.date)}${st.time}，${st.people} 位，電話 ${phone}${em ? '，Email ' + em : ''}`;
      const sent = await A.sendChat(msg);
      $('ok-lead').textContent = (sent ? '已幫您保留時段，並已在 LINE 對話中傳送預約資訊。' : '已幫您保留時段。（無法自動傳到 LINE 對話，請把預約資訊截圖傳給我們。）') +
        (res.confirmPushed ? '官方帳號也已傳送完整確認訊息。' : '');
      const sp = spendFor(st.people);
      $('ok-summary').innerHTML = summaryHtml([['big', when], ['人數', st.people + ' 位'], ['低消', `${sp.groups} 組 $${money(sp.amount)}`], ['預約人', shownName], ['電話', phoneDisp()]].concat(em ? [['Email', em]] : []));
      $('ok-spend').textContent = `每 1～3 人為一組，一組低消 $500；本次 ${st.people} 位低消 $${money(sp.amount)}`;
      const d = new Date(st.date + 'T00:00:00');
      st.last = `${d.getMonth() + 1}/${d.getDate()} (${WD[d.getDay()]}) ${st.time}，${st.people} 位，電話 ${phone}`;
      $('cancel-tip').style.display = 'none';
      $('ok-addr').innerHTML = `${esc(C.address)}<br>${esc(C.transit)}<br>${esc(C.parking)}<br><a href="${C.mapUrl}" target="_blank" rel="noopener">開啟 Google 地圖導航</a>`;
      show('s-success');
    } else if (res.status === 'conflict') {
      const e = res.existing;   // 只有本人建立的預約才會帶細節；否則 null，只顯示電話
      A.sendChat(`我想預約 ${fmtDate(st.date)}${st.time}，${st.people} 位，電話 ${phone}（系統顯示這支電話已有預約，請協助確認）`);
      $('cf-summary').innerHTML = summaryHtml(e
        ? [['big', '已有預約'], ['日期時間', `${fmtDate(e.date)} ${e.time}`], ['人數', e.people + ' 位'], ['電話', phoneDisp()]]
        : [['big', '已有預約'], ['電話', phoneDisp()]]);
      show('s-conflict');
    } else if (res.status === 'taken') {
      toast('這個時段剛被預約走了，請選別的時段'); st.time = null; st.booked = await A.getBooked(); renderSlots(); validate();
    } else if (/token/.test(res.message || '')) {
      toast('登入逾時，請關閉後從 LINE 選單重新開啟');
    } else if (res.message === 'too many requests') {
      toast('送出太頻繁，請稍後再試');
    } else if (res.message === 'slot not allowed') {
      toast('這個時段已經不開放，請重新選擇'); st.time = null; renderDates(); renderSlots(); validate();
    } else { toast('送出失敗，請稍後再試或直接私訊我們'); }
  }

  async function main() {
    $('p-minus').onclick = () => { st.people = Math.max(C.peopleMin, st.people - 1); renderPeople(); };
    $('p-plus').onclick = () => { st.people = Math.min(C.peopleMax, st.people + 1); renderPeople(); };
    $('phone').addEventListener('input', () => { $('err-phone').classList.remove('on'); validate(); });
    $('phone').addEventListener('blur', () => { $('err-phone').classList.toggle('on', !!$('phone').value && !phoneOk()); });
    $('email').addEventListener('input', validate);
    $('email').addEventListener('blur', () => $('err-email').classList.toggle('on', !emailOk()));
    $('agree').addEventListener('change', validate);
    $('btn-submit').onclick = submit;
    const close = () => { if (A.closeWindow() === false) { resetForm(); show('s-form'); } };
    $('btn-close').onclick = close; $('btn-close2').onclick = close;
    $('phone').addEventListener('input', () => {        // 自動去掉空白、橫線（保留開頭 + 與數字）
      const v = $('phone').value, c = A.cleanPhone(v);
      if (v !== c) $('phone').value = c;
    });
    $('btn-cancel').onclick = async () => {
      const msg = `您好，我需要取消或改期剛才的預約（${st.last}），再請協助處理，謝謝！`;
      const sent = st.canSend && await A.sendChat(msg);
      if (sent && A.closeWindow() !== false) return;
      $('cancel-tip').textContent = sent ? '已在 LINE 對話傳送取消／改期需求，我們會盡快回覆。' : `無法自動傳送，請直接在 LINE 私訊我們：「${msg}」`;
      $('cancel-tip').style.display = 'block';
    };

    let info;
    try { info = await A.init(); } catch (e) {
      $('er-title').textContent = e.code === 'not-configured' ? '預約系統尚未啟用' : '暫時無法開啟預約頁';
      const tip = e.code === 'not-configured' ? '請稍後再試，或直接在 LINE 私訊我們。' : '請關閉後從 LINE 選單重新開啟，或直接在 LINE 私訊我們。';
      $('er-text').style.whiteSpace = 'pre-wrap';
      $('er-text').textContent = tip + '\n\n[' + (e.code || 'err') + '] ' + (e.message || String(e));
      show('s-error'); return;
    }
    st.lineName = info.profile.displayName; st.canSend = info.canSend;
    if (!$('name').value) $('name').value = st.lineName;
    if (!info.canSend) { $('banner').textContent = '請從 LINE 官方帳號的選單開啟本頁，預約資訊才能自動傳到對話。'; $('banner').classList.add('on'); }
    try { st.booked = await A.getBooked(); } catch (e) {
      $('er-title').textContent = '暫時無法載入時段'; $('er-text').textContent = '請稍後再試，或直接在 LINE 私訊我們。'; show('s-error'); return;
    }
    renderDates(); renderSlots(); renderPeople(); validate(); show('s-form');

    const sc = new URLSearchParams(location.search).get('screen');
    if (A.isMock && sc) preview(sc);
  }

  function preview(sc) {
    const days = openDates();
    if (sc === 'form') return;
    if (sc === 'filled' || sc === 'success' || sc === 'conflict') {
      st.date = days[1].ds; st.time = '14:20'; st.people = 2;
      $('name').value = st.lineName;
      $('phone').value = sc === 'conflict' ? '0911 111 111' : '0933 456 789';
      $('email').value = sc === 'conflict' ? '' : 'mia@example.com';
      $('agree').checked = true;
      renderDates(); renderSlots(); renderPeople(); validate();
    }
    if (sc === 'success' || sc === 'conflict') submit();
  }
  main();
})();
