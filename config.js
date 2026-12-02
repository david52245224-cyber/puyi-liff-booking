// 預約規則設定（老闆已確認；後端 apps-script/liff.gs 的 LIFF_RULES 必須和這裡一致，後端才是最後把關）
window.BOOKING_CONFIG = {
  shopName: '樸藝小倉庫',
  openWeekdays: [0, 1, 5, 6],        // 日一五六（0=日, 1=一, 5=五, 6=六）。來源：日曆事件說明「營業日:五六日一」
  advanceDays: 7,                    // 開放 7 天內預約，可當日預約（含今天共 7 天）
  slotMinutes: 10,                   // 每筆預約 10 分鐘
  dayStart: '12:00',                 // 12:00~18:00（老闆 2026-11-28 確認）
  dayEnd: '18:00',                   // 最後一個可預約的開始時間（含）
  perSlotCapacity: 1,                // 每個 10 分鐘 1 組
  sameDayLeadMinutes: 30,            // 當日預約至少提前 30 分鐘（後端同樣檢查）
  peopleMin: 1,
  peopleMax: 99,                     // 不設上限（老闆決定）；99 只是擋亂填的技術上限，後端同樣檢查
  peopleFreeUpTo: 3,                 // 每 1～3 人為一組
  minSpend: 500,                     // 一組低消；本次低消 = Math.ceil(人數 / 3) × 500（後端 liffMinSpend 同一公式）
  address: '高雄市楠梓區宏毅三路四巷34號（白色鐵皮屋）',
  mapUrl: 'https://reurl.cc/M37Z6v',
  transit: '捷運 R19 楠梓科技園區 4 號出口，步行約 3 分鐘',
  parking: '旁邊公園好停車（請勿停鄰居出入口）'
};
