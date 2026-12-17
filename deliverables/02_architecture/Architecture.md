# Architecture — 8-bit SAR ADC 數位控制器（SAR logic）

# 8‑bit SAR ADC 數位控制器（`sar_ctrl`） Architecture Document  
*PDK: SkyWater 130 nm (sky130A) – 1.2 V*  
*時脈週期: 20 ns (50 MHz)*  

---  

## 1. 系統框圖  

```mermaid
graph LR
    subgraph ADC_TOP
        SW[取樣開關] -->|Vin| CMP[比較器]
        DAC[電容式 DAC] -->|Vdac| CMP
        CMP -->|cmp| SAR[SAR Logic (sar_ctrl)]
        SAR -->|dac| DAC
        SAR -->|result, busy, done| USER[使用者介面]
    end
```

* **取樣開關**：外部開關或開關陣列，於 `start` 週期前將 `Vin` 連接至比較器正輸入。  
* **比較器**：模擬比較器，輸出 `cmp = 1` 表示 `Vin ≥ Vdac`。  
* **電容式 DAC**：8‑bit 二進位加權電容陣列，由 `sar_ctrl` 產生的 `dac[7:0]` 控制。  
* **SAR Logic**：本文件的核心，負責 FSM、位元搜尋、`dac`、`result`、`busy`、`done` 的產生。  

---  

## 2. SAR FSM  

### 2.1 狀態圖（ASCII）  

```
+------+   start   +--------+  settle  +----------+  settle  +----------+
| IDLE | --------> | SETUP  | -------> | BIT[7]   | -------> | BIT[6]   | ...
+------+           +--------+          +----------+          +----------+
   ^                                            |                 |
   |                                            v                 v
   |                                      +----------+      +----------+
   |                                      | DONE     | <----| BIT[0]   |
   |                                      +----------+      +----------+
   |                                            ^                 |
   +--------------------------------------------+-----------------+
                     rst_n (async low)   (any state) 
```

* **IDLE**：`busy=0, done=0`，等待 `start`。  
* **SETUP**：一次週期內將 `dac ≤ 8'h80`（MSB 置 1），`busy=1`。  
* **BIT[n]**（n = 7 … 0）：  
  1. **SETTLE**：保持當前 `dac`，等待電容平衡（1 cycle）。  
  2. **EVAL**：在下一個週期根據 `cmp` 決定保留或清除該位元，更新 `dac`。  
* **DONE**：`result ← dac`，`done` 產生 1‑cycle 脈衝，`busy←0`，回到 **IDLE**。  

### 2.2 狀態轉移表  

| 現在狀態 | 輸入條件                     | 下一狀態 | 輸出動作                                   |
|----------|----------------------------|----------|--------------------------------------------|
| IDLE     | `rst_n=0`                  | IDLE     | `busy=0, done=0, dac=0, result=0`          |
| IDLE     | `start=1`                 | SETUP    | `busy=1, dac=8'h80`                         |
| SETUP    | 任意                       | BIT[7]   | 進入第 1 個 settle 週期                     |
| BIT[n]   | `settle` 完成 (1 cycle)    | BIT[n]‑EVAL | 讀取 `cmp`，根據下式更新 `dac`：<br>`if (cmp) keep MSB else clear MSB` |
| BIT[n]‑EVAL | 完成 (1 cycle)          | (n>0)? BIT[n‑1] : DONE | `dac` 已更新，進入下一位元或 DONE |
| DONE     | 任意                       | IDLE     | `result←dac, done←1 (1 cycle), busy←0`      |

* `BIT[n]‑EVAL` 為「評估」週期，`BIT[n]` 為「保持/穩定」週期。  

---  

## 3. 資料路徑與 Critical Path  

| 元件               | 功能說明                                 | 估計延遲 (typ) |
|--------------------|------------------------------------------|----------------|
| `sar_ctrl` FSM     | 狀態編碼、位元計數器                     | 120 ps (2 FF) |
| `dac` 更新邏輯     | `if (cmp) dac[n]=1 else dac[n]=0`        | 180 ps (3 門) |
| `result` latch     | 於 DONE 時捕獲 `dac`                     | 100 ps (1 FF) |
| **Critical Path**  | `cmp` → `dac` 更新邏輯 → `dac` 寄存器 → `result` latch | **≈ 300 ps** |

在 20 ns 時脈下，300 ps 佔 1.5 % 的週期，遠低於時脈裕度，符合 20 cycle (≤ 400 ns) 的轉換延遲限制。  

---  

## 4. 時脈 / Reset 策略  

| 項目               | 描述                                                                 |
|--------------------|----------------------------------------------------------------------|
| 時脈來源           | 外部 50 MHz 正邊緣觸發時脈 `clk`。                                   |
| 非同步 Reset      | `rst_n` 為低有效非同步 Reset，所有 FF 直接異步清除至 0。            |
| 同步 Reset 釋放    | 於 `rst_n` 由 0 → 1 時，FSM 立即回到 **IDLE**，`busy`、`done`、`dac`、`result` 均為 0。 |
| 轉換中斷          | 任意時刻若 `rst_n` 變低，FSM 立即跳至 **IDLE**，中止當前搜尋。        |
| 時脈門控 (optional) | 為降低功耗，可在 **IDLE** 時將 `clk_en` 置 0，使用時鐘門控單元 (sky130_fd_sc_hd__dlclkp)。此項目為 **待確認**。 |

---  

## 5. 功耗與面積考量  

### 5.1 動態功耗估算  

| 參數                         | 數值 (假設)                         |
|------------------------------|------------------------------------|
| Vdd                          | 1.2 V                              |
| 時脈頻率                     | 50 MHz                             |
| 平均切換活動 (α)             | 0.2 (FSM + DAC 更新)              |
| 等效電容 (C)                 | 30 fF / FF (約 150 FF) → 4.5 pF   |
| 動態功耗 P_dyn = α·C·V²·f   | 0.2·4.5 pF·(1.2 V)²·50 MHz ≈ **6.5 µW** |

* 靜態功耗：依據 sky130A 標準單元的漏電流，預估 ≈ **1 µW**（待確認）。  

### 5.2 面積估算  

| 元件               | 單元數量 (估) | 單元面積 (µm²) | 總面積 (µm²) |
|--------------------|--------------|----------------|--------------|
| FSM 狀態暫存器 (FF) | 8            | 30             | 240          |
| 位元計數器 (4‑bit)  | 4            | 30             | 120          |
| DAC 控制暫存器 (8‑bit) | 8            | 30             | 240          |
| 组合邏輯 (≈ 30 閘)   | 30           | 25             | 750          |
| **總計**            | —            | —              | **≈ 1 350 µm²** |

實際布局會因 routing 與 I/O 
