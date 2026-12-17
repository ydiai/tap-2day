# Architecture — 8-bit SAR ADC 數位控制器（SAR logic）

# 8‑bit SAR ADC 數位控制器（`sar_ctrl`） Architecture Document  
*Target PDK: **sky130A** – 1.8 V*  
*Clock period: **20 ns** (50 MHz)*  

---

## 1. 系統框圖  

```mermaid
graph LR
    subgraph TOP[8‑bit SAR ADC]
        CLK[clk] --> SAR[SAR Logic (sar_ctrl)]
        RST[rst_n] --> SAR
        START[start] --> SAR
        CMP[cmp] --> SAR
        SAR -->|dac[7:0]| DAC[Capacitive DAC]
        SAR -->|busy,done,result| CPU[User Logic]
        DAC -->|Vdac| CMP
        SAM[Sampling Switch] -->|Vin| CMP
    end
```

*說明*  

| 模組 | 功能 |
|------|------|
| **SAR Logic** (`sar_ctrl`) | 產生逐位元的試探碼 `dac`，管理 FSM、`busy/done` 旗標 |
| **Comparator** | 1‑bit 速度比較器，輸出 `cmp`（Vin ≥ Vdac → 1） |
| **Capacitive DAC** | 8‑bit 電容陣列，接受 `dac` 並產生對應電壓 `Vdac` |
| **Sampling Switch** | 取樣開關，將外部模擬輸入 `Vin` 連接至比較器 |

---

## 2. SAR FSM  

### 2.1 狀態圖（Mermaid）

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> SETTLE : start
    SETTLE --> SAMPLE : 1 cycle
    SAMPLE --> BIT7 : cmp
    BIT7 --> SETTLE7 : 1 cycle
    SETTLE7 --> BIT6 : cmp
    BIT6 --> SETTLE6 : 1 cycle
    SETTLE6 --> BIT5 : cmp
    BIT5 --> SETTLE5 : 1 cycle
    SETTLE5 --> BIT4 : cmp
    BIT4 --> SETTLE4 : 1 cycle
    SETTLE4 --> BIT3 : cmp
    BIT3 --> SETTLE3 : 1 cycle
    SETTLE3 --> BIT2 : cmp
    BIT2 --> SETTLE2 : 1 cycle
    SETTLE2 --> BIT1 : cmp
    BIT1 --> SETTLE1 : 1 cycle
    SETTLE1 --> BIT0 : cmp
    BIT0 --> DONE : 1 cycle
    DONE --> IDLE : done pulse
    IDLE --> IDLE : rst_n==0
    SETTLE --> IDLE : rst_n==0
    SAMPLE --> IDLE : rst_n==0
    BIT* --> IDLE : rst_n==0
```

### 2.2 狀態轉移表  

| 現在狀態 | `rst_n` | `start` | `cmp` | 下一狀態 | 輸出 (busy,done,dac) |
|----------|--------|--------|------|----------|----------------------|
| IDLE     | 0      | X      | X    | IDLE     | busy=0,done=0,dac=0 |
| IDLE     | 1      | 1      | X    | SETTLE   | busy=1,dac=8'h80 |
| SETTLE   | 0      | X      | X    | IDLE     | busy=0 |
| SETTLE   | 1      | X      | X    | SAMPLE   | (保持 dac) |
| SAMPLE   | 0      | X      | X    | IDLE     | busy=0 |
| SAMPLE   | 1      | X      | 1    | BIT7     | dac[7]=1 |
| SAMPLE   | 1      | X      | 0    | BIT7     | dac[7]=0 |
| BIT7‑BIT0 (i) | 0 | X | X | IDLE | busy=0 |
| BITi     | 1      | X      | 1    | SETTLE(i‑1) | dac[i]=1 |
| BITi     | 1      | X      | 0    | SETTLE(i‑1) | dac[i]=0 |
| SETTLE(i‑1) | 1    | X      | X    | BIT(i‑1) | (保持 dac) |
| BIT0 → DONE | 1   | X      | X    | DONE     | result=dac,done=1 |
| DONE     | 1      | X      | X    | IDLE     | busy=0,done=0 |

> **註**：`i` 為 7→0，`SETTLE(i‑1)` 為每個位元的「穩定」週期。

---

## 3. 資料路徑與 Critical Path  

| 元件 | 目的 | 典型延遲 (sky130) |
|------|------|-------------------|
| `sar_ctrl` 內部 combinational (bit‑decision & shift) | 產生下一個 `dac` 位元 | **≈ 1.2 ns** (由 2‑input MUX + OR) |
| `dac` 寄存器 (8‑bit flip‑flop) | 更新試探碼 | **≈ 0.8 ns** (DFF) |
| Comparator (外部) | 產生 `cmp` | **≈ 3.5 ns** (預估) |
| Capacitive DAC settle (RC) | Vdac 穩定 | **≈ 4 ns** (C≈2 pF, R≈1 kΩ) |

**Critical Path**：`sar_ctrl` combinational → `dac` DFF → Comparator → `sar_ctrl` next cycle  
≈ **1.2 ns + 0.8 ns + 3.5 ns = 5.5 ns**  
加上時脈上升/下降緩衝，最壞情況仍 < **20 ns**，符合規格。  

> 若實測 RC 時間較長，將 `settle` 週期延長至 2 個時鐘（仍在 20‑cycle 限制內）。

---

## 4. 時脈 / Reset 策略  

| 項目 | 方式 |
|------|------|
| **Clock** | 同步時脈 `clk`，週期 20 ns，使用 sky130 的 `CLKBUF` 產生全域時脈 |
| **Reset** | 非同步低有效 `rst_n`，在任何狀態皆能立即將 FSM 回到 `IDLE`，同時將 `dac`、`result`、`busy`、`done` 清零。同步釋放：在 `rst_n` 由 0→1 後，下一個上升沿才允許 FSM 進入 `SETTLE`。 |
| **Clock Gating** | 為降低功耗，`busy=0` 時將 `sar_ctrl` 時脈門控 (sky130 `CLKGATE`)。 |

---

## 5. 功耗與面積考量  

| 項目 | 估算方式 | 預估值 |
|------|----------|--------|
| **動態功耗** | \(P = \alpha C V^{2} f\) <br>α≈0.5（每位元切換一次）<br> C≈30 fF（8‑bit DFF + MUX）<br> V=1.8 V<br> f=50 MHz | **≈ 0.8 mW** |
| **靜態功耗** | 標準單元漏電流 ≈ 10 nA/單元 × 200 單元 ≈ 2 µA → 3.6 µW | **≈ 0.01 mW** |
| **總功耗** | 動態 + 靜態 | **≈ 0.81 mW** |
| **面積** | 估計 200 標準單元（DFF、MUX、counter、FSM）<br>sky130 標準單元平均 10 µm² | **≈ 2 kµm²** |
| **備註** | 若加入掃描鎖存器或 BIST，面積會額外增加 10‑15 % | 待確認 |

---

## 6. 可測試性（DFT）  

| DFT 手法 | 目的 | 
