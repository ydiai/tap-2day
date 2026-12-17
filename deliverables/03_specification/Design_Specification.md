# Design Specification

## 固定介面（由程式帶入，LLM 不可改）
```
input  wire       clk
input  wire       rst_n     // 非同步低有效 reset
input  wire       start     // 1-cycle pulse：開始一次轉換
input  wire       cmp       // 比較器輸出：1 表示 Vin >= Vdac
output reg  [7:0] dac       // 送往電容式 DAC 的試探碼
output reg  [7:0] result    // 轉換結果，done=1 時有效
output reg        busy      // 轉換中為 1
output reg        done      // 1-cycle pulse，表示 result 有效
```

# Design Specification – SAR ADC 數位控制器 **sar_ctrl**  
*PDK: sky130A* *Clock period: 20 ns* *Verilog‑2001 (可合成)*  

---

## 1. 功能規格 (Functional Specification)

| 功能項目 | 說明 |
|---------|------|
| **啟動** | `start` 為 1‑cycle 脈衝，於 `busy = 0` 時接受，觸發一次 8‑bit SAR 轉換。 |
| **DAC 試探碼產生** | 轉換開始時 `dac ≤ 8'h80` (MSB = 1)。之後每個位元依序 **settle‑1**、**compare‑1** 兩個時脈週期完成：<br>1️⃣ settle：保持當前 `dac`，等待電容式 DAC 穩定。<br>2️⃣ compare：根據 `cmp` (1 → 保留該位元，0 → 清除該位元) 更新 `dac`，並將下一較低位元設為 1 以供下次試探。 |
| **結果輸出** | 第 8 個位元完成後，`result ← dac`，同時產生 `done` 為 1‑cycle 脈衝，`busy ← 0`。 |
| **理想行為** | 若輸入電壓對應的理想碼 `Vin_code` 為 0‥255，則 `result = Vin_code`（在理想比較器 `cmp` 無雜訊的前提下）。 |
| **時脈** | 所有同步邏輯均在正向 `clk` 上升緣觸發。 |

---

## 2. 時序規格 (Timing Specification)

| 時序項目 | 約束條件 | 備註 |
|----------|----------|------|
| **Clock period** | 20 ns | 依 sky130A 標準時脈 |
| **Start‑to‑Done latency** | ≤ 20 cycles (≤ 400 ns) | 包含 1‑cycle `start`、8×(settle+compare) = 16 cycles + 2 cycles收尾 |
| **settle cycle** | 1 cycle (20 ns) | `dac` 於此週期保持不變 |
| **compare cycle** | 1 cycle (20 ns) | `cmp` 必須在此週期有效，且在同一上升緣更新 `dac` |
| **busy** | `busy = 1` 從 `start` 之上升緣至 `done` 之下降緣 | `busy` 於 `done` 產生同一週期內拉低 |
| **done** | 1‑cycle 脈衝，位於第 20 個時脈週期的上升緣 | `result` 於同一週期內有效 |

> **時序圖（文字版）**  

```
clk:   ──┐┌─┐┌─┐┌─┐…┌─┐┌─┐┌─┐
start:      ──►───
busy:   ──►──────────────────────►───
settle: ──►─S─►─S─► … (8 次)
compare:──►─C─►─C─► … (8 次)
done:   ────────►─►
result: ────────►─► (與 done 同週期)
```

---

## 3. Reset 行為 (Reset Behaviour)

| 條件 | 行為 |
|------|------|
| **非同步低有效 reset (`rst_n = 0`)** | 立即將 `busy ← 0`、`done ← 0`、`dac ← 0`、`result ← 0`，並將內部狀態機回到 **IDLE**。若 reset 發生於轉換過程中，該次轉換被 **中止**，不產生 `done`。 |
| **同步 release (`rst_n` 從 0 → 1)** | 下一個正向 `clk` 仍保持 IDLE，等待 `start`。 |

---

## 4. 邊界條件與錯誤處理 (Boundary Conditions & Error Handling)

| 條件 | 預期行為 | 需求編號 |
|------|----------|----------|
| **Start 於 busy = 1 時** | 忽略 `start`，保持目前轉換不變；`busy`、`result`、`done` 不受影響。 | **REQ-001** |
| **Reset 於 busy = 1 時** | 立即中止轉換，`busy ← 0`、`done ← 0`、`result ← 0`，內部計數器清零。 | **REQ-002** |
| **Start 與 Reset 同時** (`rst_n = 0` 且 `start = 1`) | Reset 優先，行為同上。 | **REQ-003** |
| **cmp 未在 compare 週期提供有效值** | 若 `cmp` 在 compare 週期保持不變，控制器仍依當前值更新 `dac`（視為 0 或 1），不會產生鎖死；此為 **功能容錯**，但在驗證時必須檢查。 | **REQ-004** |
| **Vin_code = 0 或 255** | 仍須在 ≤20 cycles 完成，`result` 必須分別為 0x00、0xFF。 | **REQ-005** |
| **多次連續 start 脈衝** | 只接受第一個脈衝，後續脈衝在 busy 期間被抹除。 | **REQ-006** |

---

## 5. 可驗證性需求 (Verifiability Requirements)

| 編號 | 需求描述 | 驗證方式 |
|------|----------|----------|
| **REQ-001** | `start` 於 `busy=1` 時被忽略，`busy`、`done` 不變。 | 在 testbench 中於 busy 期間送出 `start`，觀察 5 個時脈內 `busy`、`done` 是否保持不變。 |
| **REQ-002** | Reset 在轉換中途能立即中止，`busy` 於同一上升緣回到 0，且不產生 `done`。 | 在第 5 個 compare 週期內斷言 `rst_n=0`，檢查 `busy`、`done`、`result` 於下個時脈的值。 |
| **REQ-003** | Reset 與 Start 同時出現時，Reset 優先。 | 同時驅動 `rst_n=0`、`start=1`，確認 `busy=0`、`result=0`。 |
| **REQ-004** | 若 `cmp` 在 compare 週期未變，控制器仍正常前進。 | 在特定 compare 週期將 `cmp` 固定為 0，觀察 `dac` 仍按預期清除該位元。 |
| **REQ-005** | 端點碼 0x00、0xFF 於 ≤20 cycles 完成且正確。 | 以 `cmp` 產生全 0 或全 1 的比較序列，驗證 `result` 與預期相符且 `done` 產生於第 20 個時脈。 |
| **REQ-006** | 連續 `start` 脈衝不會觸發多次轉換。 | 在 `busy=0` 時送出兩個相鄰的 `start`，確認只產生一次 `done`。 |
| **REQ-007** | **Start‑to‑Done latency ≤ 20 cycles**。 | 計算從 `start` 上升緣到 `done` 上升緣的時脈差，必須 ≤20。 |
| **REQ-008** | **所有同步訊號在正向 `clk` 上升緣更新**。 | 在 waveform 中檢查 `dac`、`result`、`busy`、`done` 的變化點。 |
| **REQ-009** | **非同步 reset 低電平即時生效**。 | 在任意時刻將 `rst_n` 拉低，觀察 `busy`、`done` 於同一時脈立即變為 0。 |

> **備註**：若在實際驗證中發現額外的時序邊緣或功耗限制，請於驗證報告中以 **待確認** 標示，並於後續設計迭代中補足。

---

## 6. 參考實作限制

| 限制項目 | 說明 |
|
