# Test Plan

# 8‑bit SAR ADC 數位控制器（`sar_ctrl`）Test Plan  
*設計平台：sky130A PDK，時脈 20 ns，Verilog‑2001 可合成子集*  

---

## 1. 驗證目標 (Verification Objectives)

| 目標編號 | 目標說明 |
|----------|----------|
| **VO‑001** | 功能正確性：對任意 0‒255 的理想輸入 `vin_code`，在 `start` 之後 `result` 必須等於 `vin_code`。 |
| **VO‑002** | 時序限制：從 `start` 觸發到 `done` 產生的週期數 ≤ 20 clk。 |
| **VO‑003** | 介面協定：`busy` 於轉換期間保持 1，`done` 為 1‑cycle 脈衝；`dac` 於每一位的試探階段正確更新。 |
| **VO‑004** | Reset 行為：非同步低有效 `rst_n` 在任意時刻（包括 settle、compare、或即將產生 `done`）都能立即中止轉換，回到 idle，`busy=0`、`done=0`、`result` 保持上一次有效值。 |
| **VO‑005** | 合成相容性：設計僅使用 Verilog‑2001 可合成語法，無 `initial`、`#delay`、`$display` 等系統任務。 |
| **VO‑006** | 代碼覆蓋率：達成規定的 line / toggle / FSM 覆蓋率目標（見 §4）。 |

---

## 2. 測試項目表  

| Test ID | 對應 REQ | 測試方法 | 通過準則 |
|---------|----------|----------|----------|
| **T001** | VO‑001 | **全 256 碼掃描**：使用黃金 testbench 產生 0‒255 的 `vin_code`，每個碼持續 2 clk（1 週期 settle + 1 週期 compare）<br>觀察 `result`、`done`、`busy`。 | `result` 必須等於輸入碼；`done` 必須在第 16‑20 clk 內產生 1‑cycle 脈衝；`busy` 在 `start` 後至 `done` 前全為 1。 |
| **T002** | VO‑002 | 同 T001，額外記錄 `start` → `done` 的週期數。 | 所有 256 次轉換的週期數 ≤ 20 clk。 |
| **T003** | VO‑003 | **介面協定檢查**：在黃金 testbench 中加入檢查點：<br>1. `dac` 第 1 位必為 `8'h80`；<br>2. 每位變化後必有 1 clk settle；<br>3. `busy` 在 `start` 後立即變 1，於 `done` 後變 0。 | 所有檢查點皆滿足，若任一違背即判 FAIL。 |
| **T004** | VO‑004 | **中途 Reset**：在連續轉換測試中，於第 5、10、15 clk 隨機斷開 `rst_n`（低脈衝 1 clk），觀察模組回到 idle。 | 斷 reset 後 `busy=0`、`done=0`，且後續再次 `start` 能正常完成（同 T001）。 |
| **T005** | VO‑005 | **合成相容性檢查**：使用 Synopsys Design Compiler 進行 RTL 合成，檢查報告中無 “illegal construct”。 | 合成成功且報告不顯示任何非法語法。 |
| **T006** | VO‑006 | **覆蓋率收集**：在 Mentor QuestaSim (或 VCS) 中執行 T001‑T004，產生 coverage 報告。 | line ≥ 95 %， toggle ≥ 90 %， FSM (idle, settle, compare, done) = 100 %。 |

> **備註**：測試均使用 **golden testbench**（已驗證的 256 碼掃描、連續轉換與中途 reset）作為 stimulus，僅在此基礎上加入斷言與覆蓋率收集。

---

## 3. 覆蓋率目標 (Coverage Goals)

| 覆蓋類型 | 目標值 | 目前狀態 | 取得方式 |
|----------|--------|----------|----------|
| **Line Coverage** | ≥ 95 % | 待確認（首次執行後更新） | 於 T001‑T004 完整跑完後產生 `*.ucdb`，使用 `coverage report` 產出統計。 |
| **Toggle Coverage** | ≥ 90 % | 待確認 | 同上，確保每條訊號在 0/1 皆被切換。 |
| **FSM State Coverage** | 100 % (idle, settle, compare, done) | 待確認 | 在 `sar_ctrl` 中加入 `enum` 狀態變數，使用 `covergroup` 追蹤每個狀態。 |
| **Branch / Condition Coverage** | ≥ 85 % | 待確認 | 針對 `if (cmp)`、`if (rst_n)` 等分支收集。 |

> 若任何項目未達標，將在 **回歸策略** 中加入針對性 stimulus 以提升覆蓋。

---

## 4. 回歸策略 (Regression Strategy)

1. **CI/CD 流程**  
   - 每次 Git commit 後觸發 Jenkins pipeline。  
   - Pipeline 步驟：  
     1. `vcs -full64 -debug_pp +incdir+./src -f filelist.f`（或 QuestaSim）  
     2. 執行 `run_test.pl -suite full_scan`（包含 T001‑T004）  
     3. 產生 coverage 報告 `coverage.xml`，自動上傳至 SonarQube。  
     4. 若 coverage 未達標，pipeline 失敗並寄送 email 給驗證團隊。

2. **每日夜間回歸**  
   - 完整回歸套件（T001‑T006）於夜間 02:00 執行，產出 PDF 報告存於 artefact server。  
   - 失敗測項自動標記為 *regression block*，需在下個工作日解決。

3. **變更觸發回歸**  
   - 若 `sar_ctrl` 檔案 (`sar_ctrl.v`) 或相關 `define` 變更，僅執行 **功能回歸**（T001‑T004）。  
   - 若 `tb`、`makefile`、或 `constraints` 變更，則執行 **全套回歸**（含 T005、T006）。

4. **回歸結果追蹤**  
   - 使用 JIRA 標籤 `SAR_CTRL_REGRE

## 黃金 Testbench（人工撰寫，非 LLM）
- 全 256 個 vin 碼逐一轉換並比對 result
- 連續轉換（back-to-back）
- 轉換中途 reset 後 busy 必須清除，並可再轉換
- 最大延遲量測（≤20 cycles）
