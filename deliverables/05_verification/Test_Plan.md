# Test Plan

# 8‑bit SAR ADC 數位控制器（`sar_ctrl`）驗證 Test Plan  
*文件編寫者：資深工程師*  
*日期：2026‑12‑17*  
*PDK：sky130A*  
*時脈週期：20 ns*  

---

## 1️⃣ 驗證目標 (Verification Objectives)

| 目標編號 | 目標說明 |
|----------|----------|
| **V‑001** | 依規格完成 **二元搜尋** 轉換流程：`start` 後 8 個 bit 依序搜尋，最終 `result` 必須等於理想輸入碼 `Vin_code (0‥255)`。 |
| **V‑002** | **功能時序**：`busy` 在轉換期間保持 `1`，`done` 於第 8 個 bit 完成後產生 1‑cycle 脈衝，且 **轉換延遲 ≤ 20 個時鐘週期**。 |
| **V‑003** | **非同步低有效 Reset**：`rst_n` 在任意時刻被拉低時，必須立即將 `busy=0、done=0、dac=0、result=0`，並回到 idle 狀態。 |
| **V‑004** | **可合成性**：所有 RTL 必須符合 Verilog‑2001 合成子集（無 `initial`、`#delay`、`$display` 等系統任務）。 |
| **V‑005** | **介面相容**：`clk`、`rst_n`、`start`、`cmp` 之同步/非同步行為符合規範，且輸出 `dac`、`result` 於正確時序更新。 |

---

## 2️⃣ 測試項目表 (Test ID – REQ – 方法 – 通過準則)

| Test ID | 對應 REQ | 測試方法 | 通過準則 |
|---------|----------|----------|----------|
| **T001** | V‑001、V‑002 | **全 256 碼掃描**：使用黃金 testbench 產生 `Vin_code = 0‥255`，每個碼送入 comparator (`cmp`) 產生相對應的 1/0。觀測 `result` 是否與 `Vin_code` 完全相等。 | `result == Vin_code` for all 256 codes **且** `done` 產生 1‑cycle 脈衝。 |
| **T002** | V‑002 | **轉換延遲測量**：在 `start` 之後計數時鐘週期至 `done` 上升沿。 | 最大計數 ≤ 20 cycles；最小計數 = 9 cycles（1 settle + 1 compare per bit）。 |
| **T003** | V‑003 | **中途 Reset**：在轉換第 4 個 bit 時拉低 `rst_n`，觀測所有輸出回到 0，`busy` 立即變 0，且後續 `start` 能重新啟動。 | `busy=0、done=0、dac=0、result=0` 於 `rst_n` 下降同時成立；重新 `start` 後流程正常。 |
| **T004** | V‑001 | **連續轉換**：在 `done` 產生後立即送出下一個 `start`（不插入額外 idle），驗證 `sar_ctrl` 能正確切換至新一次搜尋。 | 每一次 `result` 正確、`busy` 只在兩次 `start` 之間保持 1，無重疊。 |
| **T005** | V‑004 | **合成檢查**：使用 Synopsys Design Compiler (或待確認工具) 進行 RTL 合成，檢查無非法語法或不可合成元件。 | 合成成功、報告中無 `initial`、`#`、`$` 系統任務警告。 |
| **T006** | V‑005 | **介面時序**：使用 `assert` 檢查 `clk` 正邊沿時 `dac`、`result` 只在允許的 cycle 更新；`cmp` 只在 `clk` 正邊沿被取樣。 | 所有 `assert` 在整個模擬期間未觸發。 |
| **T007** | V‑001 | **隨機碼測試**：使用隨機產生的 10,000 個 `Vin_code`（seed 固定），驗證結果正確性與延遲上限。 | 與 `Vin_code` 完全相符且延遲 ≤ 20 cycles。 |

> **備註**：所有測試均使用已提供的黃金 testbench，並以 SystemVerilog `assert`、`covergroup` 方式加入驗證檢查。

---

## 3️⃣ 覆蓋率目標 (Coverage Goals)

| 覆蓋類型 | 目標值 | 測量工具 (待確認) |
|----------|--------|-------------------|
| **Line Coverage** | ≥ 95 % | QuestaSim/ModelSim (或其他支援 coverage 的模擬器) |
| **Toggle Coverage** | ≥ 90 % | 同上 |
| **FSM State Coverage** | 100 % (Idle, Init, Search, Done) | 同上 |
| **Expression / Conditional Coverage** | ≥ 85 % | 同上 |
| **Functional Coverage** (由 `covergroup` 定義的 256 碼、reset 時點、連續 start) | 100 % | 同上 |

> 若工具支援，將在 nightly regression 中自動產出 coverage 報告，未達目標的項目須在缺陷追蹤系統中建立 **Coverage Gap**。

---

## 4️⃣ 回歸策略 (Regression Strategy)

| 階段 | 觸發條件 | 執行內容 | 結果驗證 |
|------|----------|----------|----------|
| **每日夜間回歸** | 每日 23:00 (CI server) | 完整模擬所有 Test ID (T001‑T007)；產生 waveform、coverage、assert log。 | 若任一測試失敗或 coverage 下降 > 2 %，即標記為 **FAIL**，發送 email 給驗證團隊。 |
| **Pull‑Request (PR) 回歸** | PR 建立或更新 | 只跑受影響的測試（根據 `git diff` 判斷）以及所有 functional coverage項目。 | 同上，且必須在 PR 合併前通過。 |
| **里程碑回歸** | 版本 Release 前 | 完整回歸 + 針對 **Corner Cases**（極端 clock jitter、供電波動）之額外測試腳本（待確認）。 | 全部測試 100 % 通過，coverage 達標。 |
| **手動回歸** | 需求變更或缺陷修正 | 針對相關 Test ID 重新執行，並更新 coverage 報告。 | 確認缺陷已消除且未引入新錯誤。 |

---

## 5️⃣ 已知缺口 (Known Gaps)

| 缺口編號 | 描述 | 影響範圍 | 待解決方案 |
|----------|------|----------|------------|
| **G001** | **模擬中未考慮 analog comparator 延遲**：`cmp` 在實際電路上會有 1‑2 ns 延遲，可能影響 settle cycle 判

## 黃金 Testbench（人工撰寫，非 LLM）
- 全 256 個 vin 碼逐一轉換並比對 result
- 連續轉換（back-to-back）
- 轉換中途 reset 後 busy 必須清除，並可再轉換
- 最大延遲量測（≤20 cycles）
