# Architecture — 8-bit SAR ADC 數位控制器（SAR logic）

# 8‑bit SAR ADC 數位控制器（`sar_ctrl`） Architecture Document  
*PDK: sky130A* *時脈週期: 20 ns (50 MHz)*  

---

## 1. 系統框圖  

```
+-------------------+      +-------------------+      +-------------------+
|   Sample Switch   |<---->|   Capacitive DAC  |<---->|   Comparator (cmp)|
|   (外部)          |      |   (8‑bit)         |      |   (Vin ≥ Vdac)    |
+-------------------+      +-------------------+      +-------------------+
          ^                         ^                         ^
          |                         |                         |
          |                         |                         |
          |                         |                         |
          |                         |                         |
+---------------------------------------------------------------+
|                     SAR 控制器 (sar_ctrl)                    |
|  clk, rst_n, start, cmp  →  FSM  →  控制 DAC、result、busy…   |
+---------------------------------------------------------------+
```

* 訊號流：`start` 觸發 FSM，先把 `dac = 8'h80`，之後依序以 **binary‑search** 方式更新 `dac`，最終將 `dac` 內容寫入 `result`，同時產生 `done`。  

---

## 2. SAR FSM  

### 2.1 狀態圖（Mermaid）

```mermaid
stateDiagram-v2
    [*] --> IDLE : rst_n=0 / start=0
    IDLE --> SET_MSB : start=1
    SET_MSB --> SETTLE : 
    SETTLE --> SAMPLE : settle_done
    SAMPLE --> UPDATE : cmp
    UPDATE --> NEXT_BIT : bit>0
    NEXT_BIT --> SETTLE : 
    UPDATE --> DONE : bit==0
    DONE --> IDLE : done
    IDLE --> IDLE : rst_n=0
    SET_MSB --> IDLE : rst_n=0
    SETTLE --> IDLE : rst_n=0
    SAMPLE --> IDLE : rst_n=0
    UPDATE --> IDLE : rst_n=0
    NEXT_BIT --> IDLE : rst_n=0
    DONE --> IDLE : rst_n=0
```

### 2.2 狀態轉移表  

| 當前狀態 | 輸入條件                              | 下一狀態   | 輸出/動作                                          |
|----------|--------------------------------------|-----------|---------------------------------------------------|
| IDLE     | `rst_n=0`                            | IDLE      | `busy=0, done=0`                                   |
| IDLE     | `start=1` & `rst_n=1`                | SET_MSB   | `busy=1, dac=8'h80, bit_cnt=7`                     |
| SET_MSB  | –                                    | SETTLE    | `settle_cnt←0`                                    |
| SETTLE   | `settle_cnt < 1`                     | SETTLE    | `settle_cnt←settle_cnt+1`                         |
| SETTLE   | `settle_cnt == 1`                    | SAMPLE    | –                                                 |
| SAMPLE   | –                                    | UPDATE    | 讀取 `cmp`                                         |
| UPDATE   | `cmp=1` → keep bit<br>`cmp=0` → clear | NEXT_BIT  | `dac[bit_cnt] ← cmp`                               |
| NEXT_BIT | `bit_cnt>0`                          | SETTLE    | `bit_cnt←bit_cnt-1`                               |
| NEXT_BIT | `bit_cnt==0`                         | DONE      | `result←dac`                                      |
| DONE     | –                                    | IDLE      | `done←1 (1‑cycle) , busy←0`                        |

> **備註**：`settle_cnt` 為 1‑cycle 延遲，確保 DAC 與比較器穩定。  

---

## 3. 資料路徑與 Critical Path 預期  

| 元件                | 資料寬度 | 典型延遲 (sky130A) | 備註 |
|--------------------|----------|-------------------|------|
| Register (dac)     | 8 bit    | 0.8 ns            | 觸發於 `clk` 上升緣 |
| Capacitive DAC     | 8 bit    | 1.2 ns            | 充放電 RC 時間，已在 `settle_cnt` 補償 |
| Comparator         | 1 bit    | 1.5 ns            | 典型 50 MHz 內完成 |
| FSM 控制邏輯       | -        | 0.6 ns            | 主要為位元計數與條件判斷 |
| **Critical Path**  | –        | **≈ 4.1 ns**      | Register → DAC → Comparator → Register |

*總體時脈週期 20 ns*，遠大於最壞路徑，符合 20‑cycle (≤20 ns) 完成轉換的規格。  

---

## 4. 時脈 / Reset 策略  

| 項目 | 描述 |
|------|------|
| **時脈** | 單一全域時脈 `clk`，上升緣觸發所有同步暫存器。 |
| **非同步 Reset** | `rst_n` 為低有效非同步 reset，對所有暫存器直接清零 (`busy=0, done=0, dac=0, result=0, bit_cnt=0`)。 |
| **同步釋放** | 內部 FSM 只在 `rst_n` 變為高電位且 `clk` 上升緣時才重新進入 `IDLE`，避免毛刺。 |
| **中斷轉換** | 任意時刻 `rst_n` 變低，FSM 立即跳至 `IDLE`，`busy` 立即清除，保證可安全中止。 |

---

## 5. 功耗與面積考量  

| 項目 | 估算方式 | 估算值 (典型) | 備註 |
|------|----------|--------------|------|
| **靜態功耗** | `I_leakage` × `Vdd` (sky130A, 0.8 V) | **≈ 0.3 µW** | 以 10 µA 整體漏電為上限 |
| **動態功耗** | `α·C·Vdd²·f`，α≈0.5，C≈30 fF (8‑bit DAC+reg) | **≈ 0.6 mW** | 50 MHz 時 |
| **總功耗** | 靜態 + 動態 | **≈ 0.6 mW** | 待確認（實測） |
| **晶片面積** | 標準單元估算：≈ 120 µm² (寄存器+FSM) + 80 µm² (DAC) | **≈ 200 µm²** | 待確認（版圖） |

> 若功耗或面積需更嚴格，後續可採用 **clock‑gate** 於 `IDLE` 時關閉 DAC 驅動，或使用 **multi‑Vt** 單元降低漏電。  

---

## 6. 可測試性（DFT）考量  

| DFT 手法 | 實作方式 | 目的 |
|----------|----------|------|
| **Scan Chain** | 所有暫存器 (`dac`, `result`, `bit_cnt`, FSM state) 以 **scan‑enable** (`se`) 串接，使用 **scan‑in/scan‑out** 端口。 | 允許全片段靜態測試與故障定位。 |
| **Built‑In Self‑Test (BIST)** | 內建 `test_mode`，可產生固定 `start` 週期與偽造 `cmp` 序列，驗證 FSM 走訪完整 8 位元流程。 | 快速功能驗證，降低 ATE 時間。 |
| **Boundary Scan (JTAG)** | 依 IEEE 1149.1 介面，將 `clk`, `rst_n`, `start`, `cmp` 包裝為 TAP 端口。 | 針對外部介面做板級測試。 |
| **Clock‑Gating 控制** | `clk_en` 信號於 `IDLE` 時關閉內部時脈，並在 `scan` 時保持開啟。 | 減少測試期間的功耗
