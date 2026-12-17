# Test Plan

# 8‑bit SAR ADC 數位控制器 **Test Plan**  
*模組：`sar_ctrl`*  
*PDK：sky130A*  
*時脈週期：20 ns*  

---

## 1. 驗證目標 (Verification Objectives)

| # | 目標說明 | 依據 REQ |
|---|----------|----------|
| V1 | **功能正確性**：在任意 `vin_code` (0‒255) 時，`result` 必須等於 `vin_code`，且 `done` 為 1‑cycle 脈衝。 | REQ‑F01 |
| V2 | **時序限制**：從 `start` 觸發到 `done` 產生的週期數 ≤ 20 clk。 | REQ‑T01 |
| V3 | **重置行為**：非同步低有效 `rst_n` 在轉換過程中任意時刻被斷言，必須立即使 `busy=0、done=0、dac=0、result=0`，並回到 idle。 | REQ‑R01 |
| V4 | **忙碌指示**：`busy` 在 `start` 後保持 1，直至 `done` 產生的同一週期結束。 | REQ‑F02 |
| V5 | **可合成性**：所有 RTL 必須符合 Verilog‑2001 合成子集，無 `initial`、`#delay`、`$display` 等系統任務。 | REQ‑C01 |
| V6 | **功耗/資源**：在 sky130A 標準單元庫下，綜合後的閘數 ≤ 250，時脈頻率 ≥ 50 MHz。 | REQ‑P01（待確認） |

---

## 2. 測試項目表 (Test Matrix)

| Test ID | 對應 REQ | 測試方法 | 通過準則 |
|---------|----------|----------|----------|
| **T001** | V1、V2 | **全 256 碼掃描**：使用黃金 testbench 產生 `vin_code = 0‒255`，每個碼持續 2 clk（settle + compare），觀測 `result`、`done`、`busy`。 | 1. `result == vin_code` 於 `done` 週期。<br>2. `done` 產生週期 ≤ 20。 |
| **T002** | V3 | **中途 Reset**：在每次轉換的第 3、6、9、12、15 週期隨機斷言 `rst_n=0`，再釋放。檢查所有輸出回到 0，且 `busy` 立即清除。 | `busy==0 && done==0 && dac==8'h00 && result==8'h00` 於 reset 斷言週期。 |
| **T003** | V4 | **連續轉換**：在 `done` 產生後的下一個週期立即送出 `start`，持續 100 次。觀測 `busy` 與 `done` 的相位關係。 | `busy` 在 `start` 週期變 1，於 `done` 週期變 0；兩個訊號不會同時為 1。 |
| **T004** | V5 | **合成檢查**：使用 Synopsys DC (或 open‑source Yosys) 進行 RTL 合成，產生 netlist。檢查報告中無 `initial`、`#`、`$` 系統任務。 | 合成成功且報告列出「No illegal constructs」。 |
| **T005** | V6 | **資源/時脈分析**：在 sky130A 標準單元庫下執行 STA，取得閘數、最大時脈頻率。 | 閘數 ≤ 250，時脈裕度 ≥ 10 %（即 ≥ 55 MHz）。 |
| **T006** | V1、V2 | **隨機噪聲測試**：在 `cmp` 訊號加入 0.5 LSB 隨機抖動 (模擬 `Vin` 雜訊)。確認結果仍符合 `result == vin_code`（容許 1 LSB 誤差）。 | `|result - vin_code| ≤ 1`，且 `done` 仍 ≤ 20 clk。 |
| **T007** | V3 | **異步 Reset 低脈衝**：將 `rst_n` 只保持 1 clk 低電平，驗證控制器仍能正確恢復 idle。 | 同 T002 的回復條件成立。 |

> **備註**：測試均使用 **golden testbench**（已驗證的 256‑code 掃描、連續轉換與中途 reset）作為 stimulus，僅在 T006、T007 中加入額外隨機或短脈衝。

---

## 3. 覆蓋率目標 (Coverage Goals)

| 類別 | 目標值 | 取得方式 | 目前狀態 |
|------|--------|----------|----------|
| **Line Coverage** | ≥ 98 % | `coverage` 指令於 ModelSim/ QuestaSim | 待測試 (T001‑T007) |
| **Toggle Coverage** | ≥ 95 % (所有 reg/wire) | 觀測 `clk、rst_n、start、cmp、dac、result、busy、done` 的 0↔1 轉換次數 | 待確認 |
| **FSM State Coverage** | 100 % (idle, settle, compare, finish) | 在 T001‑T003 中強制觸發每個狀態；使用 `assert` 監測 FSM 內部 state 信號（若有） | 待確認 |
| **Branch Coverage** | ≥ 90 % | 針對 `if (rst_n==0)`、`if (start)`、`if (cmp)` 三條分支做隨機化測試 | 待確認 |

> 若 RTL 未暴露 FSM state，將在 testbench 中加入 `bind` 監測內部暫存器，以滿足 FSM 覆蓋需求。

---

## 4. 回歸策略 (Regression Strategy)

| 階段 | 內容 | 工具 | 執行頻率 |
|------|------|------|----------|
| **單元回歸** | 合成、STA、Lint、基本功能 (T001) | Yosys + OpenSTA + Verilator | 每次 commit |
| **系統回歸** | 完整測試集 T001‑T007，產生 coverage 報告 | QuestaSim (或 ModelSim) + `coverage` | 每日夜間 CI |
| **性能回歸** | T005 的資源/時脈分析，與門檻比較 | Synopsys DC + PrimeTime | 每週一次 |
| **回歸門檻** | 任一測試失敗或 coverage 下降 2 % 以上即阻止合併 | Jenkins / GitLab CI | - |
| **報告** | 產出 HTML coverage、合成報告、失敗測試摘要 | `gcovr`‑style 輸出、`cocotb` 日誌 | 每次回歸完成自動寄送 |

---

## 5. 已知缺口 (Known Gaps)

| 缺口編號 | 說明 | 影響範圍 | 待解決方案 |
|----------|------|----------|------------|
| **G001** | `cmp` 的時序裕度未在 RTL 層面驗證（setup/hold）。 | 可能導致實體板上失敗。 | 在後續的 **板級驗證** 中加入 `clk‑cmp` 時序檢查。 |
| **G002** | `sar_ctrl` 內部 FSM 未顯式輸出，導致 FSM coverage 只能透過內部暫存器觀測。 | 影響 coverage 完整性。 | 在 RTL 加入 `state` 訊號 (僅在 synthesis 時以 `(* keep *)` 隱藏)。 |
| **G003**

## 黃金 Testbench（人工撰寫，非 LLM）
- 全 256 個 vin 碼逐一轉換並比對 result
- 連續轉換（back-to-back）
- 轉換中途 reset 後 busy 必須清除，並可再轉換
- 最大延遲量測（≤20 cycles）
