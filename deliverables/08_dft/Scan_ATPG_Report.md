# Scan / ATPG Report（近似：隨機圖樣 stuck-at 故障模擬）

> **範圍聲明**：全掃描假設，flop 的 Q 當偽輸入、D/EN 當偽輸出；**沒有真正的 scan 插入、沒有 deterministic ATPG**（開源流程無成熟 ATPG）。數字代表「隨機圖樣可測試性趨勢」，不等於商用 ATPG 的 test coverage。

- 故障總數（stuck-at-0/1，排除 clk/reset）：174；偵測：174；**覆蓋率 100.0%**
- flip-flop：23 → 建議 1 條 scan chain，長度 23
- 圖樣數趨於平緩約 64；估計 scan 測試週期 ≈ 1583（(P+1)(L+1)+L）

## 覆蓋率曲線
| 隨機圖樣數 | 覆蓋率 |
|---|---|
| 16 | 91.95% |
| 64 | 100.0% |
| 256 | 100.0% |
| 1024 | 100.0% |
| 2048 | 100.0% |

## 未偵測故障（0）
（無）

## 建議的 scan 插入方式（待 sky130 scan flop 對映）
- 以 `sky130_fd_sc_hd__sdfxtp` 類 scan flop 取代，SE/SI 串成單一 chain；OpenLane 目前流程未內建此步驟。
