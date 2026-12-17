# ic-tapeout-2day — 兩天內 RTL → GDSII，每階段留工程文件並寄 email

題目：8-bit SAR ADC 的**數位控制器**（`sar_ctrl`），開源 sky130A。固定介面與行為在 `config/design.yaml` 的 `contract`。

| Day | 階段（文件） | 主要工具 |
|---|---|---|
| 1 | Planning（PRD、Schedule）／Architecture／Specification／RTL（+Lint）／Verification（Test Plan、Coverage）／Analog（Schematic、SPICE）／Synthesis | LLM（Groq）、Verilator、iverilog、ngspice、Yosys |
| 2 | DFT／Physical Design（Floorplan、P&R）／Sign-off（STA、DRC、LVS、IR/EM）／Tape-out（GDSII、Checklist）／Silicon（Validation、Yield） | 自製 faultsim、OpenLane 2（OpenROAD/Magic/Netgen）、模型 |

每天寄一封信：本文是各階段狀態表，附件是當天文件 zip（Day 2 含 GDSII）。文件也 commit 在 `deliverables/`，索引 `deliverables/INDEX.md`。

## 誠實邊界
- **LLM 寫的**：PRD、Architecture、Spec、Test Plan、RTL、SPICE 網表。**工具跑的、程式判定的**：lint、模擬、覆蓋率、合成、P&R、Sign-off。LLM 的文字宣稱不算 PASS。
- **RTL 驗證用人工寫的黃金 testbench**（256 碼＋連續轉換＋中途 reset），不是 LLM 寫的。LLM RTL 最多修 3 輪；仍不過就改用參考 RTL（`fallback_to_reference_rtl`），所有文件與信件會標 ⚠️ 並降為 PARTIAL。
- **DFT 是近似**：隨機圖樣 stuck-at 故障模擬（全掃描假設），沒有真正 scan 插入與 deterministic ATPG。
- **Silicon 沒有實測**：Validation 是計畫（量測欄 N/A）；Yield 是 Murphy 模型，D0 為假設值。
- **Sign-off 判定只看 OpenLane `final/metrics.json`**；缺 key → UNKNOWN（不算 PASS）。OpenLane 無 EM sign-off，標 N/A。
- 這是展示流程，**不是任何晶圓廠的正式 tape-out**（無 seal ring、IO pad、foundry 完整 DRC deck）。
- 缺 OpenLane 時 Day 2 會把 9–11 標為 SKIPPED，**絕不產生假的 layout**。

## Token / API 預算（Groq 免費層：8K TPM、200K TPD，組織共用）
`config/design.yaml` → `budget`：Day 1 ≤ 110k、Day 2 ≤ 50k；超過就略過該 LLM 文件（標明原因），不會繼續燒。每次呼叫間隔 `IC_MIN_INTERVAL`（預設 20s）。
**這兩天請暫停其他用同一個 Groq 組織的排程**（如 mtk-team-agents、每日電路 agent），否則會中途 429。

## 使用
```bash
pip install -r requirements.txt && sudo apt-get install -y yosys verilator iverilog ngspice g++ make
python -m pytest -q                       # 不需 API key
python -m icflow day1 --mock              # 全流程自我測試（LLM 內容為 mock，工具是真的）
GROQ_API_KEY=... python -m icflow day1
pip install openlane && python -m icflow day2   # Day 2 需要 docker 或本機 OpenROAD 等工具
python -m icflow mail --day 1 --dry-run
```
GitHub Actions（`tapeout-2day.yml`）：`auto` 模式第一次跑 Day 1、**隔天**跑 Day 2、之後不動作（`state/progress.json`；要重來就刪它）。手動觸發可選 `day1/day2`、`mock`、`same_day`。
Secrets：`GROQ_API_KEY`、`SMTP_HOST`、`SMTP_PORT`、`SMTP_USER`、`SMTP_PASS`、`MAIL_TO`（可選 `MAIL_FROM`）。Gmail 用應用程式密碼。Workflow permissions 要 Read and write。

## 第一次真跑時請檢查（我在沙盒無法測 OpenLane）
1. Day 2 的 `09_physical_design/openlane_log_tail.txt`：`openlane --dockerized` 是否成功拉 image、PDK 是否經 ciel 取得。
2. `09_physical_design/metrics.json` 的實際 key 名稱是否被 `day2.checks()` 的 regex 命中；沒命中的項目會顯示 UNKNOWN，把 key 名貼給我即可調整。
3. 若 runner 磁碟不足（約 14GB 可用），workflow 已先清除預裝套件。
4. 設計很小，P&R 失敗的話優先調 `openlane_run.prepare()` 的 `FP_CORE_UTIL` 或 `clock_period_ns`。
