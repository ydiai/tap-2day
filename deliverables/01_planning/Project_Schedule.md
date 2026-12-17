# Project Schedule

兩天時程（Day 1 = 2026-12-01，Day 2 = 2026-12-02；總長受 CI 時間與 LLM 額度限制）

| 階段 | 日期 | 工具 | 出場條件 |
|---|---|---|---|
| Planning/Architecture/Spec | 2026-12-01 | LLM 文件 | 文件產出 |
| RTL + Lint | 2026-12-01 | Verilator lint | lint 無 error；黃金 TB 0 mismatch |
| Verification | 2026-12-01 | Verilator coverage | 256 碼全過；覆蓋率報告產出 |
| Analog SPICE | 2026-12-01 | ngspice | 文件產出 |
| Synthesis | 2026-12-01 | Yosys | Yosys 無 error |
| DFT | 2026-12-02 | faultsim | 文件產出 |
| Physical Design | 2026-12-02 | OpenLane | OpenLane 完成並產出 GDSII |
| Sign-off | 2026-12-02 | STA/DRC/LVS/IR | setup/hold ≥ 0、DRC=0、LVS=0 |
| Tape-out | 2026-12-02 | GDSII + checklist | checklist 全 PASS/N-A |
| Silicon（模型） | 2026-12-02 | 驗證計畫 + 良率模型 | 文件產出 |

- Token 額度：Day 1 ≤ 110,000、Day 2 ≤ 50,000（Groq 免費層 TPD 200k，組織共用）
- 關鍵路徑：Physical Design（OpenLane 安裝 + 執行）；Day 1 失敗不會阻擋 Day 2（有參考 RTL fallback）
