// API 層。
//  - 有填 runtime-config.js 的 LIFF_ID + GAS_URL → 連真實後端（正式版）
//  - 沒填 → 只允許在本機（localhost）或網址加 ?mock=1 看假資料（不會建立任何真實預約）
(function () {
  const M = window.MOCK, R = window.PUYI_RUNTIME || {};
  const qs = new URLSearchParams(location.search);
  const LIVE_READY = !!(R.LIFF_ID && R.GAS_URL);
  const isLocal = ['localhost', '127.0.0.1', ''].includes(location.hostname);
  const USE_MOCK = !LIVE_READY || qs.get('mock') === '1';
  const MOCK_ALLOWED = isLocal || qs.get('mock') === '1';

  const pad = n => String(n).padStart(2, '0');
  const ymd = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const now = () => (USE_MOCK ? new Date(qs.get('now') || M.defaultNow) : new Date());
  const delay = ms => new Promise(r => setTimeout(r, ms));
  const digits = s => String(s || '').replace(/\D/g, '');
  // 電話：全形轉半形，去掉空白、橫線等，只留數字與開頭的 +；規則：可選 +，數字 8～15 碼
  const cleanPhone = s => {
    const t = String(s || '').replace(/[０-９]/g, c => String.fromCharCode(c.charCodeAt(0) - 0xFEE0)).replace(/＋/g, '+').replace(/[^\d+]/g, '');
    return (t.charAt(0) === '+' ? '+' : '') + t.replace(/\+/g, '');
  };
  const phoneValid = s => /^\+?\d{8,15}$/.test(cleanPhone(s));
  const loadScript = src => new Promise((ok, no) => { const s = document.createElement('script'); s.src = src; s.onload = ok; s.onerror = () => no(new Error('load ' + src)); document.head.appendChild(s); });

  async function init() {
    if (USE_MOCK) {
      if (!MOCK_ALLOWED) { const e = new Error('not-configured'); e.code = 'not-configured'; throw e; }
      return { profile: M.profile, canSend: true, mock: true };
    }
    const step = async (name, fn) => {
      try { return await fn(); }
      catch (e) { const err = new Error('[' + name + '] ' + (e.message || String(e))); err.code = e.code; throw err; }
    };
    await step('loadScript', () => loadScript('https://static.line-scdn.net/liff/edge/2/sdk.js'));
    await step('liff.init', () => liff.init({ liffId: R.LIFF_ID }));
    if (!liff.isLoggedIn()) { liff.login({ redirectUri: location.href }); return new Promise(() => {}); }
    const profile = await step('liff.getProfile', () => liff.getProfile());
    // sendMessages 不在 liff.isApiAvailable 支援的名稱裡（傳入會丟 INVALID_ARGUMENT）。
    // 依官方文件：在 LINE 內開啟，且 context type 為 utou / room / group / square_chat 即可。
    const canSend = (function () {
      try {
        if (!liff.isInClient()) return false;
        const type = (liff.getContext && liff.getContext() || {}).type;
        return type === 'utou' || type === 'room' || type === 'group' || type === 'square_chat';
      } catch (e) { return false; }
    })();
    return { profile, canSend, mock: false };
  }
  async function sendChat(text) {
    if (USE_MOCK) { window.__lastChatMessage = text; return true; }
    try { await liff.sendMessages([{ type: 'text', text }]); return true; } catch (e) { return false; }
  }
  function closeWindow() { if (!USE_MOCK && liff.isInClient()) liff.closeWindow(); else return false; }

  async function post(action, body) {
    // text/plain 是「簡單請求」，不會觸發 CORS preflight（Apps Script 不處理 OPTIONS）
    const res = await fetch(R.GAS_URL, {
      method: 'POST', redirect: 'follow',
      headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify(Object.assign({ action, idToken: liff.getIDToken() }, body))
    });
    return res.json();
  }

  // 每個營業日的已訂時段：{ 'YYYY-MM-DD': ['12:00', ...] }
  async function getBooked() {
    if (USE_MOCK) { await delay(120); return JSON.parse(JSON.stringify(M.booked)); }
    const r = await post('slots', {});
    if (r.status !== 'ok') throw new Error(r.message || 'slots failed');
    return r.booked;
  }

  // 送出預約。回傳 {status:'ok'|'conflict'|'taken'|'error', ...}。老客人 # 由後端依電話判斷。
  async function book(p) {
    if (USE_MOCK) {
      await delay(500);
      const ph = digits(p.phone);
      if (M.futureBooking[ph]) return { status: 'conflict', existing: M.futureBooking[ph].own === false ? null : M.futureBooking[ph] };
      const name = String(p.name || '').trim() || p.lineName || '貴賓';
      return { status: 'ok', name, email: p.email || '' };
    }
    return post('book', p);
  }
  window.Api = { init, sendChat, closeWindow, getBooked, book, now, ymd, pad, digits, cleanPhone, phoneValid, isMock: USE_MOCK };
})();
