# Validation Report（無實體晶片 → 驗證計畫 + 前矽證據）

> **沒有晶片，所以沒有任何實測資料。** 下表「量測」欄全為 N/A；「前矽證據」來自本專案的實際模擬/報告。

| Test | 方法（上板） | 前矽證據 | 量測 |
|---|---|---|---|
| Reset / idle | 上電 + rst_n 序列，量 busy | 黃金 TB 中途 reset 測試 PASS=True | N/A |
| 256 碼掃描 | 以 DAC 掃描輸入 + 邏輯分析儀擷取 result | 黃金 TB codes_tested=257，mismatches=0 | N/A |
| 轉換延遲 | 量 start→done | 模擬 17 cycles（規格 ≤20） | N/A |
| 時脈頻率 | 掃 clock 至 fail 點（Shmoo） | STA WNS 見 Sign-off | N/A |
| 溫度/電壓 | -40~125C、VDD ±10% | 僅 STA 多 corner | N/A |
