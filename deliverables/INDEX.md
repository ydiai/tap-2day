# 交付文件索引

| # | 階段 | 狀態 | 工具/來源 | 結果 | 文件 |
|---|---|---|---|---|---|
| 1 | Planning（PRD、Project Schedule） | ✅ PASS | LLM | PRD（LLM）+ 兩天時程（程式） | PRD.md、Project_Schedule.md |
| 2 | Architecture（Architecture Document） | ✅ PASS | LLM | 架構文件（LLM 撰寫） | Architecture.md |
| 3 | Specification（Design Specification） | ✅ PASS | LLM | 設計規格（LLM 撰寫；介面表由程式帶入） | Design_Specification.md |
| 4 | RTL（RTL Source、Lint Report） | 🟡 PARTIAL | Verilator+iverilog | ⚠️ LLM RTL 未通過，已改用參考 RTL；lint warnings=0，黃金 TB 0 mismatch，延遲 17 cycles | sar_ctrl.v、Lint_Report.md |
| 5 | Verification（Test Plan、Coverage Report） | ✅ PASS | Verilator | 黃金 TB 全過；覆蓋率 94.0% | Test_Plan.md、Coverage_Report.md、sar_ctrl.annotated.v |
| 6 | Analog（Schematic、SPICE Report） | 🟡 PARTIAL | ngspice | 部分量測未達標/未取得；見報告 | cdac_schematic_netlist.sp、Schematic.md、SPICE_Report.md |
| 7 | Synthesis（Synthesis Report） | ✅ PASS | Yosys | cells=85，flops=23（通用閘庫） | Synthesis_Report.md、netlist_generic.v |
| 8 | DFT（Scan / ATPG Report） | 🟡 PARTIAL | faultsim（自製） | 隨機圖樣 stuck-at 覆蓋 100.0%（174 故障）；無真 ATPG/scan 插入 | Scan_ATPG_Report.md |
| 9 | Physical Design（Floorplan、P&R Report） | ❌ FAIL | OpenLane | OpenLane 未產生 metrics（rc=1）；見 openlane_log_tail.txt | openlane_log_tail.txt |
| 10 | Sign-off（STA、DRC、LVS、IR/EM Report） | ⏭️ SKIPPED | — | 沒有 OpenLane run |  |
| 11 | Tape-out（GDSII、Tape-out Checklist） | ⏭️ SKIPPED | — | 沒有 GDSII | Tape-out_Checklist.md |
| 12 | Silicon（Validation Report、Yield Report） | 📝 PLAN | — | 驗證計畫已產出；無 GDS，良率模型略過 | Validation_Report.md、Yield_Report.md |

> ✅ 工具實際執行且由程式判定　🟡 部分/近似　🧮 模型（非實測）　📝 計畫　⏭️ 略過（缺工具）
