# Tape-out Checklist（由程式依報告填寫）

| 項目 | 狀態 |
|---|---|
| GDSII 檔案存在且非空 | ❌ FAIL |
| RTL 黃金 TB 0 mismatch | ✅ PASS |
| RTL 為 LLM 撰寫版本（非 fallback） |  N/A（使用參考 RTL） |

> **這是開源 sky130 的展示流程，不是任何晶圓廠的正式 tape-out**：未做 foundry DRC deck 完整簽核、沒有 seal ring/IO pad/MPW 整合、沒有保證金/NDA。
