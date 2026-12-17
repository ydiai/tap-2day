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

# Design Specification – 8‑bit SAR ADC 數位控制器 **(module `sar_ctrl`)**  
**PDK**: sky130A **Clock**: 20 ns (50 MHz) **語言**: Verilog‑2001 (合成子集)  

---

## 1. 功能規格 (Functional Specification)

| 編號 | 功能說明 | 輸入 | 輸出 | 其他條件 |
|------|----------|------|------|----------|
| **FUNC‑001** | 於 `start` 1‑cycle 脈衝觸發一次 8‑bit SAR 轉換 | `clk`, `rst_n`, `start` (1‑cycle) | `busy`=1, `dac` 先設 `8'h80` | `start` 必須在 `busy=0` 時有效，否則視為錯誤 (見 ERR‑001) |
| **FUNC‑002** | 二元搜尋 (MSB→LSB) 逐位決定 DAC 試探碼 | `cmp` (比較器結果) | 每位決定後更新 `dac` | 每位操作前必須有 **1 個 settle cycle** |
| **FUNC‑003** | 完成 8 位搜尋後，將最終 `dac` 內容送至 `result`，產生 `done` 脈衝 | – | `result` = 最終 `dac`、`done`=1 (1‑cycle) | `busy` 於 `done` 同時回到 0 |
| **FUNC‑004** | 在 `rst_n = 0` 時，立即將所有暫存器清零，回到 idle 狀態 | `rst_n` (非同步低有效) | `dac`=`0`, `result`=`0`, `busy`=`0`, `done`=`0` | 任何進行中的轉換必被中止 (見 RESET‑001) |
| **FUNC‑005** | 若 `Vin` 為理想 0‒255 之整數電壓碼 (`vin_code`)，則 `result` 必須等於 `vin_code` | `cmp` 依 `Vin` 與 `Vdac` 變化 | `result` = `vin_code` | 只在理想模型下驗證，實際電路需考慮雜訊與非理想性 (待確認) |

---

## 2. 時序規格 (Timing Specification)

| 編號 | 時序描述 | 時間/週期 | 限制條件 |
|------|----------|-----------|----------|
| **TIM‑001** | `start` 脈衝到 `busy` 變為 1 | ≤ 1 clk (同步) | `busy` 在 `start` 之後的同一個正緣立刻置 1 |
| **TIM‑002** | 每位搜尋的 **settle cycle** 時間 | 1 clk | `dac` 變更後必須保持 1 clk 讓電容式 DAC 穩定 |
| **TIM‑003** | 每位的 **decision cycle** (根據 `cmp` 更新 `dac`) | 1 clk | `cmp` 必須在 settle cycle 結束後的正緣提供有效值 |
| **TIM‑004** | 完成 8 位搜尋後 `done` 脈衝寬度 | 1 clk | `done` 於第 8 位 decision 後的下一個正緣拉高，持續 1 clk |
| **TIM‑005** | **最大轉換延遲**：`start` → `done` ≤ 20 clk | ≤ 20 clk | 包含 1 clk `busy` 置位 + 8 × (settle + decision) + 1 clk `done` = 1 + 8×2 + 1 = **18 clk**，滿足 ≤20 的規範 |
| **TIM‑006** | `rst_n` 低電平到所有暫存器清零的延遲 | ≤ 1 clk (非同步) | 只要 `rst_n` 下降沿被偵測，即刻清除所有寄存器 |

> **備註**：若未來加入時脈抖動或多相時鐘，`settle` 時間可能需要重新評估，屆時以 **待確認** 標示。

---

## 3. Reset 行為 (Reset Behaviour)

| 編號 | 行為說明 | 觸發條件 | 結果 |
|------|----------|----------|------|
| **RESET‑001** | 中途中止轉換 | `rst_n` 由高變低，且 `busy=1` | 立即將 `dac`, `result` 皆清 0，`busy`=0，`done`=0，回到 idle |
| **RESET‑002** | 正常復位 | `rst_n` 低電平持續任意時間 | 同上，且在 `rst_n` 重新拉高後，控制器保持 idle，等待下一次 `start` |
| **RESET‑003** | 解除復位後的同步化 | `rst_n` 從低拉高 | 所有暫存器在下一個正緣同步釋放，確保不產生毛刺 |

---

## 4. 邊界條件與錯誤處理 (Boundary Conditions & Error Handling)

| 編號 | 條件 | 處理方式 | 產生的訊號 |
|------|------|----------|------------|
| **ERR‑001** | `start` 在 `busy=1` 時被觸發 | 忽略此 `start`，保持當前轉換流程不變 | 無額外訊號；若需要偵測，可在驗證階段觀察 `busy` 與 `start` 同時為 1 的情形 |
| **ERR‑002** | `start` 脈衝寬度 > 1 clk (例如持續高) | 只在第一個正緣視為有效，之後的高電平被視為噪聲 | 同上 |
| **ERR‑003** | `cmp` 在 settle cycle內變化 (即在 `dac` 尚未穩定時) | 只在 decision cycle的正緣取樣 `cmp`，因此變化不會影響結果 | 無 |
| **ERR‑004** | `rst_n` 在 `done` 脈衝產生同時下降 | 依照 **RESET‑001** 處理，`done` 會被清除，`busy`=0，結果不保留 | `done` 可能被抑制，驗證時需檢查 `done` 與 `rst_n` 同時低的情況 |
| **ERR‑005** | `Vin` 超出 0‒255 範圍（理想模型外） | 仍執行二元搜尋，最終 `result` 為 8‑bit 飽和值 (0 或 255) | 依實際硬體特性決定，暫標為 **待確認** |

---

## 5. 可驗證性需求 (Verification Requirements)

每一條需求皆以 **REQ‑xxx** 編號，方便在 Test Plan 中對應。

| 編號 | 需求描述 | 驗證方式 | 相關功能/時序 |
|------|----------|----------|---------------|
| **REQ‑001** | `start` 只能在 `busy=0` 時接受，若在 `busy=1` 時出現則被忽略 | 產生 `start` 同時 `busy=1` 的隨機測試向量，觀察 `busy`、`dac`、`result` 是否保持不變 | FUNC‑001、ERR‑001 |
| **REQ‑002** | 轉換延遲不超過 20 個時鐘週期 | 計算 `done` 與 `start` 之間的週期數，使用 assertion `assert (done_cycle - start_cycle <= 20)` | TIM‑005 |
| **REQ‑003** | 每位搜尋必須有 1 clk settle + 1 clk decision | 觀測 `dac` 變化與 `cmp` 取樣時序，使用 waveform 檢查 `dac` 持續 1 clk 後才根據 `cmp` 更新 | TIM‑002、TIM‑003 |
| **REQ‑004** | `rst_n` 低電平時所有暫存器立即清零，且 `busy`=0 | 在任意時刻拉低 `rst_n`，使用 assertion `assert (busy == 0 && dac == 8'b0 && result == 8'b0)` | RESET‑001、RESET‑002 |
| **REQ‑005** | `done` 為 1‑cycle 脈衝，且在 `busy` 下降同時產生 | 觀測 `done` 與 `busy` 的波形，確認 `done` 只在 `busy` 從 1→0 的那個週期為 1 | FUNC‑003、TIM‑004 |
| **REQ‑006** | 理想輸入 `vin_code` (0‒255) 時，`result` 必須等於 `vin_code` | 以模型產生 256 種 `Vin` 對應的 `cmp` 序列，
