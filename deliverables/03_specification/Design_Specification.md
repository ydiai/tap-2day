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

# Design Specification – SAR ADC 數位控制器 `sar_ctrl`  
**PDK:** sky130A **時脈:** 20 ns (50 MHz) **語言:** Verilog‑2001 (可合成子集)  

---

## 1. 功能規格 (Functional Specification)

| 編號 | 功能說明 | 相關訊號 |
|------|----------|----------|
| **FUNC‑001** | 接收 1‑cycle `start` 脈衝，開始一次 8‑bit SAR 轉換。 | `start`、`busy` |
| **FUNC‑002** | 轉換期間 `busy` 置 1，完成後回 0。 | `busy` |
| **FUNC‑003** | 轉換完成時產生 1‑cycle `done` 脈衝，並將最終 DAC 代碼送至 `result`。 | `done`、`result` |
| **FUNC‑004** | 依照二元搜尋演算法：<br>① `start` 後第一個週期將 `dac ≤ 8'h80`；<br>② 每個位元 (MSB → LSB) 先等待 1 個 settle 週期，然後在下一週期根據 `cmp` 決定保留或清除該位元；<br>③ 完成 8 個位元後 `result = final dac`。 | `dac`、`cmp` |
| **FUNC‑005** | 若輸入 Vin 為理想 0‒255 數值，`result` 必須等於 Vin 的二進位碼。 | `result`、`cmp` |

> **備註**：`cmp = 1` 表示 `Vin ≥ Vdac`，此時保留當前位元；`cmp = 0` 表示清除當前位元。

---

## 2. 時序規格 (Timing Specification)

| 編號 | 時序條件 | 具體要求 |
|------|----------|----------|
| **TIM‑001** | `clk` 周期 | 20 ns (固定) |
| **TIM‑002** | `start` 脈衝寬度 | 必須為 1 個 `clk` 週期 |
| **TIM‑003** | `dac` 更新時序 | 第 1 週期: `dac = 8'h80`；之後每個位元的 **settle** 週期與 **decision** 週期交替，總共 2 × 8 = 16 週期 |
| **TIM‑004** | `busy` 拉高時機 | `busy` 在 `start` 上升沿的同一週期拉高，持續至 `done` 產生的週期結束 |
| **TIM‑005** | `done` 脈衝寬度 | 1 個 `clk` 週期，於第 17 週期（即第 16 個 decision 週期之後）產生 |
| **TIM‑006** | **最大轉換延遲** | `start` → `done` ≤ 20 個 `clk` 週期 (≤ 400 ns)。實際延遲固定為 17 週期，符合此上限。 |
| **TIM‑007** | `reset` 作用時機 | 非同步低有效 `rst_n` 於任意時刻被拉低時，立即將所有暫存器清零，`busy`、`done` 皆回 0，`dac`、`result` 皆回 0，並進入 idle 狀態。 |

### 時序圖（文字版）

```
clk ──┐┌─┐┌─┐┌─┐┌─┐┌─┐┌─┐┌─┐┌─┐┌─┐┌─┐...
      ││ ││ ││ ││ ││ ││ ││ ││ ││ ││
start ──┘ └───────┐
busy  ────────┐───────┐
dac   80 → bit7 → bit6 → … → bit0 → final
cmp   ←←←←←←←←←←←←←←←←←←←←←←←←←←←←←←←←
done  ──────────────────────┐
reset (async low) ────────┘
```

---

## 3. Reset 行為 (Reset Behaviour)

| 編號 | 條件 | 行為說明 |
|------|------|----------|
| **RST‑001** | `rst_n = 0`（非同步） | 立即將 `dac ≤ 8'b0`、`result ≤ 8'b0`、`busy ≤ 0`、`done ≤ 0`，並清除內部位元指標與計數器。 |
| **RST‑002** | `rst_n` 於 **idle** 狀態拉低 | 同 RST‑001，保持 idle。 |
| **RST‑003** | `rst_n` 於 **轉換進行中** 拉低 | 中止當前 SAR 迴圈，所有暫存器回到 RST‑001 的初始值，`busy` 立即回 0，`done` 不產生。 |
| **RST‑004** | `rst_n` 於 **done 脈衝產生週期** 拉低 | `done` 仍在本週期結束前保持 1，之後立即回 0，`busy` 同樣回 0，`result` 保持最後一次有效值（可在測試中驗證）。 |

---

## 4. 邊界條件與錯誤處理 (Boundary Conditions & Error Handling)

| 編號 | 條件 | 處理方式 |
|------|------|----------|
| **ERR‑001** | `start` 在 `busy = 1` 時被觸發 | 忽略此 `start`（不改變現有狀態），`busy`、`done` 保持原有行為。 |
| **ERR‑002** | `start` 與 `rst_n` 同時為低（同一週期） | `rst_n` 的非同步優先權最高，先執行 RST‑001，`start` 被視為無效。 |
| **ERR‑003** | `cmp` 在 **settle** 週期變化（即未穩定） | 設計假設 `cmp` 在 decision 週期前已穩定；若在 settle 週期變化，控制器仍以上一週期的值作決策，屬於 **功能容許範圍**，不產生錯誤訊號。 |
| **ERR‑004** | `clk` 抖動或頻率不符合 20 ns | 超出規格範圍，屬於外部時鐘錯誤，控制器不保證正確性。 |
| **ERR‑005** | `rst_n` 在 `done` 脈衝產生同一週期拉低 | 依 RST‑004 處理，`done` 仍在本週期內有效一次，之後回 0。 |

---

## 5. 可驗證性需求 (Verification Requirements)

每一條需求皆以 **REQ‑xxx** 編號，方便對應 Test Plan。

| 編號 | 需求描述 | 驗證方式 | 參考需求 |
|------|----------|----------|----------|
| **REQ‑001** | `start` 產生後 `busy` 必在同一週期拉高，且在 `done` 產生後回 0。 | 功能模擬 (waveform check) | FUNC‑001、FUNC‑002、TIM‑004 |
| **REQ‑002** | `dac` 必於第 1 週期設定為 `8'h80`，之後每 2 週期更新一次位元。 | 時序檢查、位元對照表 | FUNC‑004、TIM‑003 |
| **REQ‑003** | `done` 必為 1‑cycle 脈衝，且出現在第 17 週期 (≤20)。 | 週期計數 + 脈衝寬度檢查 | TIM‑005、TIM‑006 |
| **REQ‑004** | `result` 必等於最終 `dac`，且在 `done` 週期前保持不變。 | 觀察 `result` 與 `dac` 於 `done` 前後的相等性 | FUNC‑003、FUNC‑005 |
| **REQ‑005** | 在任意週期拉低 `rst_n`，控制器立即回到 idle，`busy`、`done` 皆為 0。 | 非
