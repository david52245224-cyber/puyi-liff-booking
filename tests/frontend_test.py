"""前端測試：假資料模式（本機）與「正式模式」（假的 LIFF SDK + 假的 Apps Script）。執行：/workspace/.pwvenv/bin/python tests/frontend_test.py"""
import json, sys, subprocess, time, os
from playwright.sync_api import sync_playwright

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = next(p for p in (os.path.join(_HERE, '..', 'src'), os.path.join(_HERE, '..')) if os.path.exists(os.path.join(p, 'index.html')))
srv = subprocess.Popen([sys.executable, '-m', 'http.server', '8778', '--bind', '0.0.0.0'], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)
fails = 0
def check(name, cond):
    global fails
    print(('  ✓ ' if cond else '  ✗ ') + name)
    if not cond: fails += 1

FAKE_LIFF = """
window.__sent = [];
window.liff = { init: async () => {}, isLoggedIn: () => true, login: () => {}, getProfile: async () => ({displayName:'Mia 小米', userId:'U123'}),
  getIDToken: () => 'ID-TOKEN-1', isInClient: () => true, getContext: () => ({ type: 'utou' }),
  sendMessages: async (m) => { window.__sent.push(m); }, closeWindow: () => { window.__closed = true; } };
"""
RUNTIME = "window.PUYI_RUNTIME = { LIFF_ID: '1234-abcd', GAS_URL: 'https://script.google.com/macros/s/TEST/exec' };"
now_iso = '2026-11-28T11:30:00+08:00'

# 模擬真實 LIFF SDK v2：isApiAvailable 只接受少數名稱，傳 'sendMessages' 會丟 INVALID_ARGUMENT
FAKE_LIFF_REAL = """
window.__sent = [];
window.liff = { init: async () => {}, isLoggedIn: () => true, login: () => {}, getProfile: async () => ({displayName:'Mia 小米', userId:'U123'}),
  getIDToken: () => 'ID-TOKEN-1', isInClient: () => true, getContext: () => ({ type: 'utou' }),
  isApiAvailable: (name) => { const e = new Error('Unexpected API name.'); e.code = 'INVALID_ARGUMENT'; if (name === 'sendMessages') throw e; return false; },
  sendMessages: async (m) => { window.__sent.push(m); }, closeWindow: () => { window.__closed = true; } };
"""

def run_live(p, book_reply, url='http://localhost:8778/index.html', liff_js=FAKE_LIFF):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    posts = []
    def gas(route, req):
        body = json.loads(req.post_data); posts.append(body)
        if body['action'] == 'slots':
            out = {"status": "ok", "booked": {"2026-11-28": ["12:00"], "2026-11-29": ["14:20"]}}
        else:
            out = book_reply(body)
        route.fulfill(status=200, content_type='application/json', headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(out))
    ctx.route("**/script.google.com/**", gas)
    ctx.route("**/static.line-scdn.net/**", lambda r: r.fulfill(status=200, content_type='application/javascript', body=liff_js))
    ctx.route("**/runtime-config.js", lambda r: r.fulfill(status=200, content_type='application/javascript', body=RUNTIME))
    return b, ctx, posts

try:
    with sync_playwright() as p:
        # ---- 1. 正式模式：完整送出流程 ----
        # 前端「現在」用真實時間，所以日期用頁面上第一個可選日期
        b, ctx, posts = run_live(p, lambda body: {"status": "ok", "name": body['name'], "email": body['email']})
        pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto('http://localhost:8778/index.html'); pg.wait_for_timeout(1500)
        check('slots 請求帶 ID token', posts and posts[0]['action'] == 'slots' and posts[0]['idToken'] == 'ID-TOKEN-1')
        check('名字預設帶入 LINE 名稱', pg.input_value('#name') == 'Mia 小米')
        check('送出鈕一開始是停用（沒勾低消）', pg.is_disabled('#btn-submit'))
        for _ in range(11): pg.click('#p-plus')
        check('人數可以超過 6（13 位）', pg.inner_text('#p-val') == '13 位')
        for _ in range(100): pg.click('#p-plus') if not pg.is_disabled('#p-plus') else None
        check('人數技術上限 99（和後端一致）', pg.inner_text('#p-val') == '99 位')
        for _ in range(86): pg.click('#p-minus')
        check('退回 13 位', pg.inner_text('#p-val') == '13 位')
        pg.click('#dates .date >> nth=1')
        pg.click('#slots .slot >> nth=0')
        pg.fill('#phone', '0933 456 789'); pg.fill('#name', '王小明'); pg.fill('#email', 'a@b.com')
        check('只填欄位、沒勾低消 → 還是不能送', pg.is_disabled('#btn-submit'))
        pg.check('#agree')
        check('勾了才能送', not pg.is_disabled('#btn-submit'))
        pg.click('#btn-submit'); pg.wait_for_timeout(800)
        book = [x for x in posts if x['action'] == 'book'][0]
        check('book 請求內容正確', book['phone'] == '0933456789' and book['people'] == 13 and book['name'] == '王小明' and book['email'] == 'a@b.com' and book['agreeMinSpend'] is True and book['idToken'] == 'ID-TOKEN-1' and len(book['reqId']) > 8)
        check('book 請求沒有舊的分流欄位', 'mode' not in book)
        sent = pg.evaluate('window.__sent')
        check('用客人名義在對話傳「我已預約…」文字訊息', len(sent) == 1 and sent[0][0]['type'] == 'text' and sent[0][0]['text'].startswith('我已預約 ') and '13 位'.replace(' ', ' ') and '電話 0933456789' in sent[0][0]['text'] and 'Email a@b.com' in sent[0][0]['text'])
        check('正常成功：精簡畫面（打勾＋預約成功＋說明，不展開摘要）', pg.is_visible('#s-success') and '預約成功' in pg.inner_text('#s-success') and pg.inner_text('#ok-lead') == '已幫您保留時段，預約資訊與店址已傳送至 LINE 對話中。' and not pg.is_visible('#ok-fallback') and '高雄市楠梓區' not in pg.inner_text('#s-success'))
        pg.click('#btn-close'); check('按完成會關閉 LIFF 視窗', pg.evaluate('window.__closed === true'))
        check('沒有 JS 錯誤', not errs); b.close()

        # ---- 2. 正式模式：後端回 conflict(本人細節 / 非本人 null)、taken、error ----
        b, ctx, posts = run_live(p, lambda body: {"status": "conflict", "existing": {"date": "2026-11-30", "time": "14:30", "people": 2}})
        pg = ctx.new_page(); pg.goto('http://localhost:8778/index.html'); pg.wait_for_timeout(1200)
        pg.click('#dates .date >> nth=1'); pg.click('#slots .slot >> nth=0'); pg.fill('#phone', '0933456789'); pg.check('#agree'); pg.click('#btn-submit'); pg.wait_for_timeout(800)
        t = pg.inner_text('#s-conflict')
        check('已有預約頁：本人可看到原預約細節', '已有預約' in t and '14:30' in t)
        sent = pg.evaluate('window.__sent'); check('已有預約時在對話留「我想預約…」', len(sent) == 1 and sent[0][0]['text'].startswith('我想預約'))
        b.close()
        b, ctx, posts = run_live(p, lambda body: {"status": "conflict", "existing": None})
        pg = ctx.new_page(); pg.goto('http://localhost:8778/index.html'); pg.wait_for_timeout(1200)
        pg.click('#dates .date >> nth=1'); pg.click('#slots .slot >> nth=0'); pg.fill('#phone', '0933456789'); pg.check('#agree'); pg.click('#btn-submit'); pg.wait_for_timeout(800)
        t = pg.inner_text('#s-conflict')
        check('非本人建立：只顯示「已有預約」，不洩漏日期時間', '已有預約' in t and '14:30' not in t and '0933 456 789' in t)
        b.close()
        b, ctx, posts = run_live(p, lambda body: {"status": "taken"})
        pg = ctx.new_page(); pg.goto('http://localhost:8778/index.html'); pg.wait_for_timeout(1200)
        pg.click('#dates .date >> nth=1'); pg.click('#slots .slot >> nth=0'); pg.fill('#phone', '0933456789'); pg.check('#agree'); pg.click('#btn-submit'); pg.wait_for_timeout(800)
        check('時段被搶走：留在表單、提示重選、重新抓時段', pg.is_visible('#s-form') and '剛被預約走' in pg.inner_text('#toast') and sum(1 for x in posts if x['action'] == 'slots') == 2)
        b.close()
        b, ctx, posts = run_live(p, lambda body: {"status": "error", "message": "bad token"})
        pg = ctx.new_page(); pg.goto('http://localhost:8778/index.html'); pg.wait_for_timeout(1200)
        pg.click('#dates .date >> nth=1'); pg.click('#slots .slot >> nth=0'); pg.fill('#phone', '0933456789'); pg.check('#agree'); pg.click('#btn-submit'); pg.wait_for_timeout(800)
        check('token 逾時：提示重新開啟，不顯示成功', '重新開啟' in pg.inner_text('#toast') and not pg.is_visible('#s-success'))
        r1 = posts[-1]['reqId']; pg.click('#btn-submit'); pg.wait_for_timeout(800)
        check('失敗後重送沿用同一個 reqId（後端才能防重複）', posts[-1]['reqId'] == r1)
        b.close()

        # ---- 3. 沒設定 + 非本機網址 → 顯示「尚未啟用」，絕不顯示假資料 ----
        # 正式 runtime-config 已填 LIFF_ID／GAS_URL，這裡攔截成空值，只驗證尚未啟用邏輯
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 390, "height": 844})
        ctx.route("**/runtime-config.js", lambda r: r.fulfill(status=200, content_type="application/javascript", body="window.PUYI_RUNTIME = { LIFF_ID: '', GAS_URL: '' };"))
        pg = ctx.new_page()
        pg.goto('http://127.0.0.2:8778/index.html'); pg.wait_for_timeout(1000)
        check('未設定且不是本機 → 顯示尚未啟用', pg.is_visible('#s-error') and '尚未啟用' in pg.inner_text('#s-error') and not pg.is_visible('#s-form'))
        b.close()

        # ---- 4. 假資料預覽仍可用（正式設定已填，需加 ?mock=1）----
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_context(viewport={"width": 390, "height": 844}).new_page()
        pg.goto('http://localhost:8778/index.html?mock=1&screen=conflict'); pg.wait_for_timeout(1500)
        check('本機假資料預覽：已有預約頁', pg.is_visible('#s-conflict'))
        b.close()

        # ---- 5. 回歸：真實 LIFF SDK 對 isApiAvailable('sendMessages') 會丟 INVALID_ARGUMENT ----
        b, ctx, posts = run_live(p, lambda body: {"status": "ok"}, liff_js=FAKE_LIFF_REAL)
        pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto('http://localhost:8778/index.html'); pg.wait_for_timeout(1500)
        check('真實 SDK 丟 Unexpected API name 時仍能初始化並進入表單', pg.is_visible('#s-form') and not pg.is_visible('#s-error') and '暫時無法開啟' not in pg.inner_text('body'))
        check('回歸案例沒有 JS 錯誤', not errs)
        check('對話內開啟時不會誤顯示「請從選單開啟」橫幅', not pg.is_visible('#banner') or '選單開啟' not in (pg.inner_text('#banner') if pg.is_visible('#banner') else ''))
        b.close()

        # ---- 6. 老闆五項調整：低消連動、海外電話、過濾空白橫線、確認推播文字、取消/改期、按鈕對比 ----
        b, ctx, posts = run_live(p, lambda body: {"status": "ok", "name": body['name'], "email": body['email'], "confirmPushed": True})
        pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto('http://localhost:8778/index.html'); pg.wait_for_timeout(1500)
        check('電話欄位 inputmode=tel、autocomplete=tel', pg.get_attribute('#phone', 'inputmode') == 'tel' and pg.get_attribute('#phone', 'autocomplete') == 'tel')
        check('預設 2 位：勾選框「我了解本次低消為 $500」', pg.inner_text('#agree-text') == '我了解本次低消為 $500')
        form = pg.inner_text('#s-form')
        check('主頁說明改為於 LINE 傳送預約資訊與店址', '送出後立即確認，並於 LINE 傳送預約資訊與店址。' in form and '並在畫面顯示店址' not in form)
        check('方案 A 頁首：置中 logo 與副標「高雄楠梓 ・ 實體選物預約」', pg.inner_text('header.brand p') == '高雄楠梓　・　實體選物預約' and '預約到店選物' not in pg.inner_text('header.brand') and pg.locator('header.brand img.logo').count() == 1)
        rules = pg.inner_text('.rules')
        check('頂部低消第一行與括號說明分行', '每 1～3 位一組，每組消費 $500 起' in rules and '（累積消費滿 $5,000 的 VIP 免低消）' in rules)
        check('括號說明在低消主句的下一行', pg.locator('.rules .rule .sub').inner_text() == '（累積消費滿 $5,000 的 VIP 免低消）')
        check('「原則上不開放 0～12 歲孩童入內」在頁面頂部規則區', '原則上不開放 0～12 歲孩童入內' in rules)
        check('人數欄位下方不再放低消或孩童小字', pg.locator('#s-form .field:has(#p-val) .hint').count() == 0)
        check('勾選框沒有第二行規則說明', pg.locator('#agree ~ div small, .check small').count() == 0)
        check('表單畫面只在頂部與勾選框兩處提到低消／消費門檻', form.count('低消') == 2 and form.count('消費') == 2)
        bg = pg.eval_on_selector('#btn-submit', 'e => [getComputedStyle(e).backgroundColor, getComputedStyle(e).color]')
        check('未啟用送出鈕：暖灰 #A89F95 底＋白字', bg == ['rgb(168, 159, 149)', 'rgb(255, 255, 255)'])
        pg.click('#p-plus'); pg.click('#p-plus')
        check('4 位 → 勾選框即時變「我了解本次低消為 $1,000」', pg.inner_text('#agree-text') == '我了解本次低消為 $1,000')
        for _ in range(3): pg.click('#p-plus')
        check('7 位 → 勾選框即時變「我了解本次低消為 $1,500」', pg.inner_text('#agree-text') == '我了解本次低消為 $1,500')
        for _ in range(3): pg.click('#p-minus')
        pg.click('#dates .date >> nth=1'); pg.click('#slots .slot >> nth=0')
        pg.fill('#phone', ''); pg.type('#phone', '0912-345 678')
        check('輸入時自動去掉空白與橫線', pg.input_value('#phone') == '0912345678')
        pg.fill('#phone', ''); pg.type('#phone', '+852 9123-4567')
        check('+852 海外電話保留 + 號、去掉空白橫線', pg.input_value('#phone') == '+85291234567')
        pg.check('#agree')
        check('+852 海外電話可以送出（按鈕啟用）', not pg.is_disabled('#btn-submit'))
        bg2 = pg.eval_on_selector('#btn-submit', 'e => getComputedStyle(e).backgroundColor')
        check('啟用後變品牌深色', bg2 == 'rgb(61, 53, 46)')
        pg.click('#btn-submit'); pg.wait_for_timeout(800)
        bk = [x for x in posts if x['action'] == 'book'][-1]
        check('book 送出的電話是 +85291234567、人數 4', bk['phone'] == '+85291234567' and bk['people'] == 4)
        sent = pg.evaluate('window.__sent')
        check('仍保留客人名義的「我已預約…」文字訊息（含電話）', len(sent) == 1 and sent[0][0]['text'].startswith('我已預約') and '+85291234567' in sent[0][0]['text'])
        okt = pg.inner_text('#s-success')
        check('confirmPushed 或已傳到對話 → 精簡成功頁，不展開低消與店址', '預約成功' in okt and not pg.is_visible('#ok-fallback') and '2 組 $1,000' not in okt and '高雄市楠梓區' not in okt)
        check('成功頁說明改為已傳送至 LINE 對話', pg.inner_text('#ok-lead') == '已幫您保留時段，預約資訊與店址已傳送至 LINE 對話中。' and '官方帳號' not in okt)
        check('成功頁沒有「需要取消或改期」按鈕', pg.locator('#btn-cancel').count() == 0 and '需要取消或改期' not in pg.inner_text('#s-success'))
        check('第 6 組沒有 JS 錯誤', not errs)
        b.close()

        # ---- 7. confirmPushed 沒有 → 成功頁不顯示官方帳號已傳 ----
        NOSEND = FAKE_LIFF.replace("isInClient: () => true", "isInClient: () => false").replace(
            "sendMessages: async (m) => { window.__sent.push(m); }", "sendMessages: async (m) => { throw new Error('not in client'); }")   # 外部瀏覽器：真實 SDK 會拒絕
        b, ctx, posts = run_live(p, lambda body: {"status": "ok", "name": body['name'], "email": ""}, liff_js=NOSEND)
        pg = ctx.new_page(); pg.goto('http://localhost:8778/index.html'); pg.wait_for_timeout(1500)
        pg.click('#dates .date >> nth=1'); pg.click('#slots .slot >> nth=0'); pg.fill('#phone', '0933456789'); pg.check('#agree'); pg.click('#btn-submit'); pg.wait_for_timeout(800)
        check('對話與官方帳號都沒送到 → 顯示截圖 fallback 與店址摘要', pg.is_visible('#s-success') and pg.is_visible('#ok-fallback') and pg.inner_text('#ok-lead') == '無法自動傳到 LINE 對話，請把下方預約資訊截圖傳給我們。' and '高雄市楠梓區宏毅三路四巷34號' in pg.inner_text('#ok-fallback') and '開啟 Google 地圖導航' in pg.inner_text('#ok-fallback') and '官方帳號' not in pg.inner_text('#ok-lead'))
        check('成功頁沒有取消/改期按鈕（外部瀏覽器情境）', pg.locator('#btn-cancel').count() == 0)
        b.close()

        # ---- 7b. sendMessages 失敗但官方帳號已推播 → 仍用精簡成功頁 ----
        b, ctx, posts = run_live(p, lambda body: {"status": "ok", "name": body['name'], "email": "", "confirmPushed": True}, liff_js=NOSEND)
        pg = ctx.new_page(); pg.goto('http://localhost:8778/index.html'); pg.wait_for_timeout(1500)
        pg.click('#dates .date >> nth=1'); pg.click('#slots .slot >> nth=0'); pg.fill('#phone', '0933456789'); pg.check('#agree'); pg.click('#btn-submit'); pg.wait_for_timeout(800)
        check('官方帳號已傳確認 → 即使對話傳訊失敗也走精簡頁', pg.is_visible('#s-success') and not pg.is_visible('#ok-fallback') and pg.inner_text('#ok-lead') == '已幫您保留時段，預約資訊與店址已傳送至 LINE 對話中。')
        b.close()

        # ---- 8. 電話驗證：太短、亂碼不能送 ----
        b, ctx, posts = run_live(p, lambda body: {"status": "ok"})
        pg = ctx.new_page(); pg.goto('http://localhost:8778/index.html'); pg.wait_for_timeout(1500)
        pg.click('#dates .date >> nth=1'); pg.click('#slots .slot >> nth=0'); pg.check('#agree')
        res = []
        for v in ['1234567', '+', '1234567890123456']:
            pg.fill('#phone', v); res.append(pg.is_disabled('#btn-submit'))
        pg.fill('#phone', '12345678'); res.append(not pg.is_disabled('#btn-submit'))
        check('電話：7 碼、只有 +、16 碼不能送；8 碼可以', all(res))
        b.close()
finally:
    srv.terminate()
print('失敗 %d 項' % fails)
sys.exit(1 if fails else 0)
