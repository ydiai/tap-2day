"""Day 2：DFT → Physical Design → Sign-off → Tape-out → Silicon（驗證計畫 + 良率模型）。"""
from __future__ import annotations

import math
import re
import shutil
from pathlib import Path

from . import faultsim, openlane_run as ol
from .common import DELIV, STATUS_ICON, WORK, Stage, cfg, guard, have, rw_json, wjson


# ------------------------------------------------------------------- 8 DFT
def dft(c) -> Stage:
    s = Stage(8, "dft", "DFT（Scan / ATPG Report）", 2)
    nl = WORK / "netlist.json"
    if not nl.exists():
        return s.finish("SKIPPED", "沒有 Day 1 的閘級 netlist（先跑 Day 1）", "—")
    r = faultsim.analyze(nl, c["design"]["name"])
    s.write("Scan_ATPG_Report.md", "# Scan / ATPG Report（近似：隨機圖樣 stuck-at 故障模擬）\n\n"
            "> **範圍聲明**：全掃描假設，flop 的 Q 當偽輸入、D/EN 當偽輸出；**沒有真正的 scan 插入、沒有 deterministic ATPG**"
            "（開源流程無成熟 ATPG）。數字代表「隨機圖樣可測試性趨勢」，不等於商用 ATPG 的 test coverage。\n\n"
            f"- 故障總數（stuck-at-0/1，排除 clk/reset）：{r['faults']}；偵測：{r['detected']}；**覆蓋率 {r['coverage_pct']}%**\n"
            f"- flip-flop：{r['flops']} → 建議 1 條 scan chain，長度 {r['flops']}\n"
            f"- 圖樣數趨於平緩約 {r['patterns_for_plateau']}；估計 scan 測試週期 ≈ {r['scan_test_cycles_est']}（(P+1)(L+1)+L）\n\n"
            "## 覆蓋率曲線\n| 隨機圖樣數 | 覆蓋率 |\n|---|---|\n" + "\n".join(f"| {k} | {p}% |" for k, p in r["curve"]) +
            f"\n\n## 未偵測故障（{r['undetected_count']}）\n" + ("\n".join(f"- {n} sa{v}" for n, v in r["undetected"]) or "（無）") +
            "\n\n## 建議的 scan 插入方式（待 sky130 scan flop 對映）\n- 以 `sky130_fd_sc_hd__sdfxtp` 類 scan flop 取代，SE/SI 串成單一 chain；OpenLane 目前流程未內建此步驟。")
    s.metrics = {k: r[k] for k in ("faults", "detected", "coverage_pct", "flops", "scan_test_cycles_est")}
    return s.finish("PARTIAL", f"隨機圖樣 stuck-at 覆蓋 {r['coverage_pct']}%（{r['faults']} 故障）；無真 ATPG/scan 插入", "faultsim（自製）")


# --------------------------------------------------------- 9 physical design
INTEREST = r"(instance__count|die__area|core__area|utilization|wirelength|timing__(setup|hold)__ws|power__total|drc|lvs|antenna|ir__|xor|slew|cap|fanout)"


def physical(c, mock: bool) -> tuple[Stage, Path | None]:
    s = Stage(9, "physical_design", "Physical Design（Floorplan、P&R Report）", 2)
    rtl = WORK / "rtl" / "sar_ctrl.v"
    cmd = "" if mock else ol.available()
    if not cmd:
        s.write("README.md", "# Physical Design 略過\n\n找不到 OpenLane 2（需 `pip install openlane` 且有 docker，或已安裝 OpenROAD/Yosys/Magic/Netgen）。\n"
                "在 GitHub Actions 上會自動安裝；本機請見 README。")
        return s.finish("SKIPPED", "沒有 OpenLane（mock 或工具缺失）；不產生任何假的 layout 結果", "—"), None
    d = ol.prepare(rtl, c)
    res = ol.run(d, cmd)
    rd = ol.run_dir(d)
    s.write("openlane_log_tail.txt", res["log"][-6000:])
    if rd is None or not ol.flat_metrics(rd):
        return s.finish("FAIL", f"OpenLane 未產生 metrics（rc={res['rc']}）；見 openlane_log_tail.txt", "OpenLane"), rd
    m = ol.flat_metrics(rd)
    wjson(DELIV / "09_physical_design" / "metrics.json", m)
    s.docs.append("metrics.json")
    fp = ol.find_reports(rd, "floorplan")
    pnr = ol.find_reports(rd, "placement", "global-routing", "detailed-routing", "cts", "resizer", limit=10)
    for i, p in enumerate(fp):
        shutil.copy(p, s.dir / f"floorplan_{i}_{p.name}"); s.docs.append(f"floorplan_{i}_{p.name}")
    for i, p in enumerate(pnr):
        shutil.copy(p, s.dir / f"pnr_{i}_{p.name}"); s.docs.append(f"pnr_{i}_{p.name}")
    rows = "\n".join(f"| `{k}` | {v} |" for k, v in sorted(ol.keys(m, INTEREST).items()))
    s.write("Floorplan_PnR_Report.md", "# Floorplan / P&R Report（OpenLane 2 Classic flow，sky130A）\n\n"
            f"- 設計：{c['design']['name']}，clock {c['design']['clock_period_ns']} ns，FP_CORE_UTIL=35\n- run：`runs/{ol.RUN_TAG}`\n\n"
            f"## 關鍵 metrics（節錄自 final/metrics.json；完整檔已附）\n| key | value |\n|---|---|\n{rows}\n\n"
            "## 附帶的原始報告\n" + "\n".join(f"- `{n}`" for n in s.docs if n.startswith(("floorplan_", "pnr_"))))
    s.metrics = {"has_metrics": True}
    return s.finish("PASS", f"OpenLane 完成；instance={m.get('design__instance__count', '?')}", "OpenLane 2"), rd


# ------------------------------------------------------------------ 10 signoff
def checks(m: dict, vdd: float) -> list[dict]:
    """全部由 metrics 數字判定；key 不存在 → UNKNOWN，不是 PASS。"""
    rows = []

    def worst(pattern, fn=min):
        ks = ol.keys(m, pattern)
        return (fn(ks.values()), len(ks)) if ks else (None, 0)

    for name, pat in (("setup WNS ≥ 0 (ns)", r"^timing__setup__ws"), ("hold WNS ≥ 0 (ns)", r"^timing__hold__ws")):
        v, n = worst(pat)
        rows.append({"item": name, "value": v, "detail": f"{n} 個 corner", "status": "UNKNOWN" if v is None else ("PASS" if v >= 0 else "FAIL")})
    for name, pat in (("DRC (Magic) = 0", r"^magic__drc_error__count"), ("DRC (KLayout) = 0", r"^klayout__drc_error__count"),
                      ("Route DRC = 0", r"^route__drc_errors$")):
        v, n = worst(pat, max)
        rows.append({"item": name, "value": v, "detail": "", "status": "N/A" if v is None else ("PASS" if v == 0 else "FAIL")})
    v, _ = worst(r"^design__lvs_error__count", max)
    rows.append({"item": "LVS errors = 0", "value": v, "detail": "", "status": "UNKNOWN" if v is None else ("PASS" if v == 0 else "FAIL")})
    v, _ = worst(r"^design__xor_difference__count", max)
    rows.append({"item": "GDS vs DEF XOR = 0", "value": v, "detail": "", "status": "N/A" if v is None else ("PASS" if v == 0 else "FAIL")})
    v, _ = worst(r"^ir__voltage__worst")
    if v is None:
        rows.append({"item": "IR drop < 5% VDD", "value": None, "detail": "", "status": "UNKNOWN"})
    else:
        drop = (vdd - v) / vdd * 100
        rows.append({"item": "IR drop < 5% VDD", "value": round(drop, 3), "detail": f"worst V={v}", "status": "PASS" if drop < 5 else "FAIL"})
    rows.append({"item": "EM 分析", "value": None, "detail": "OpenLane 無 EM sign-off", "status": "N/A"})
    return rows


def signoff(c, rd: Path | None) -> Stage:
    s = Stage(10, "signoff", "Sign-off（STA、DRC、LVS、IR/EM Report）", 2)
    if rd is None:
        return s.finish("SKIPPED", "沒有 OpenLane run", "—")
    m = ol.flat_metrics(rd)
    rows = checks(m, c["design"]["vdd"])
    for fname, subs in (("STA", ("sta", "timing")), ("DRC", ("drc",)), ("LVS", ("lvs", "netgen")), ("IR", ("irdrop", "ir-drop", "ir_drop"))):
        for i, p in enumerate(ol.find_reports(rd, *subs, limit=3)):
            shutil.copy(p, s.dir / f"{fname}_{i}_{p.name}"); s.docs.append(f"{fname}_{i}_{p.name}")
    s.write("Signoff_Report.md", "# Sign-off Report（STA / DRC / LVS / IR / EM）\n\n"
            "| 項目 | 數值 | 說明 | 判定 |\n|---|---|---|---|\n" +
            "\n".join(f"| {r['item']} | {r['value'] if r['value'] is not None else '—'} | {r['detail']} | {STATUS_ICON.get(r['status'], '')} {r['status']} |" for r in rows) +
            "\n\n> 判定只看 OpenLane `final/metrics.json` 的數字；key 不存在 → UNKNOWN（不算 PASS）。原始報告已附在同資料夾。\n\n"
            "## 相關 metrics\n```\n" + "\n".join(f"{k} = {v}" for k, v in sorted(ol.keys(m, r'(timing__|drc|lvs|ir__|antenna|xor)').items())) + "\n```")
    wjson(WORK / "signoff_rows.json", rows)
    bad = [r for r in rows if r["status"] == "FAIL"]
    unk = [r for r in rows if r["status"] == "UNKNOWN"]
    st = "FAIL" if bad else ("PARTIAL" if unk else "PASS")
    return s.finish(st, f"{sum(r['status'] == 'PASS' for r in rows)} PASS / {len(bad)} FAIL / {len(unk)} UNKNOWN", "OpenLane(OpenSTA/Magic/Netgen/OpenROAD)")


# ------------------------------------------------------------------ 11 tape-out
def tapeout(c, rd: Path | None) -> tuple[Stage, Path | None]:
    s = Stage(11, "tapeout", "Tape-out（GDSII、Tape-out Checklist）", 2)
    gds = ol.gds_files(rd)[0] if rd and ol.gds_files(rd) else None
    if gds:
        shutil.copy(gds, s.dir / f"{c['design']['name']}.gds"); s.docs.append(f"{c['design']['name']}.gds")
    rows = rw_json(WORK / "signoff_rows.json", []) or []
    meta = rw_json(WORK / "rtl_meta.json", {}) or {}
    st1 = {r["item"]: r["status"] for r in rows}
    items = [("GDSII 檔案存在且非空", "PASS" if gds and gds.stat().st_size > 0 else "FAIL"),
             ("RTL 黃金 TB 0 mismatch", "PASS" if (meta.get("golden") or {}).get("mismatches") == 0 else "FAIL"),
             ("RTL 為 LLM 撰寫版本（非 fallback）", "PASS" if not meta.get("used_reference_rtl") else "N/A（使用參考 RTL）")]
    items += [(r["item"], r["status"]) for r in rows]
    bad = [i for i, st in items if st == "FAIL"]
    unk = [i for i, st in items if st == "UNKNOWN"]
    s.write("Tape-out_Checklist.md", "# Tape-out Checklist（由程式依報告填寫）\n\n| 項目 | 狀態 |\n|---|---|\n" +
            "\n".join(f"| {i} | {STATUS_ICON.get(st.split('（')[0], '')} {st} |" for i, st in items) +
            "\n\n> **這是開源 sky130 的展示流程，不是任何晶圓廠的正式 tape-out**：未做 foundry DRC deck 完整簽核、沒有 seal ring/IO pad/MPW 整合、沒有保證金/NDA。")
    if gds:
        wh = ol.gds_bbox_um(gds)
        s.metrics = {"gds_bytes": gds.stat().st_size, "bbox_um": wh}
    if not gds:
        return s.finish("SKIPPED" if rd is None else "FAIL", "沒有 GDSII", "—"), None
    return s.finish("FAIL" if bad else ("PARTIAL" if unk else "PASS"),
                    f"GDSII {gds.stat().st_size / 1024:.0f} KB；checklist FAIL={len(bad)} UNKNOWN={len(unk)}", "OpenLane + 程式 checklist"), gds


# ---------------------------------------------------------------- 12 silicon
def murphy(area_cm2: float, d0: float) -> float:
    x = area_cm2 * d0
    return 1.0 if x == 0 else ((1 - math.exp(-x)) / x) ** 2


def silicon(c, gds: Path | None) -> Stage:
    s = Stage(12, "silicon", "Silicon（Validation Report、Yield Report）", 2)
    meta = rw_json(WORK / "rtl_meta.json", {}) or {}
    g = meta.get("golden") or {}
    s.write("Validation_Report.md", "# Validation Report（無實體晶片 → 驗證計畫 + 前矽證據）\n\n"
            "> **沒有晶片，所以沒有任何實測資料。** 下表「量測」欄全為 N/A；「前矽證據」來自本專案的實際模擬/報告。\n\n"
            "| Test | 方法（上板） | 前矽證據 | 量測 |\n|---|---|---|---|\n"
            f"| Reset / idle | 上電 + rst_n 序列，量 busy | 黃金 TB 中途 reset 測試 PASS={g.get('mismatches') == 0} | N/A |\n"
            f"| 256 碼掃描 | 以 DAC 掃描輸入 + 邏輯分析儀擷取 result | 黃金 TB codes_tested={g.get('codes_tested')}，mismatches={g.get('mismatches')} | N/A |\n"
            f"| 轉換延遲 | 量 start→done | 模擬 {g.get('latency_cycles')} cycles（規格 ≤20） | N/A |\n"
            f"| 時脈頻率 | 掃 clock 至 fail 點（Shmoo） | STA WNS 見 Sign-off | N/A |\n"
            "| 溫度/電壓 | -40~125C、VDD ±10% | 僅 STA 多 corner | N/A |\n")
    wh = ol.gds_bbox_um(gds) if gds else None
    if not wh:
        s.write("Yield_Report.md", "# Yield Report\n\n沒有 GDSII，無法由面積估算良率。")
        return s.finish("PLAN", "驗證計畫已產出；無 GDS，良率模型略過", "—")
    a_cm2 = wh[0] * wh[1] * 1e-8
    wafer = c["yield_model"]["wafer_mm"]
    dies = int(math.pi * (wafer / 2) ** 2 / (wh[0] * wh[1] * 1e-6) - math.pi * wafer / math.sqrt(2 * wh[0] * wh[1] * 1e-6))
    rows = [(d0, murphy(a_cm2, d0)) for d0 in c["yield_model"]["d0_per_cm2"]]
    s.write("Yield_Report.md", "# Yield Report（🧮 模型，非實測）\n\n"
            f"- 晶粒尺寸（GDS bbox）：{wh[0]:.1f} × {wh[1]:.1f} µm = {a_cm2:.2e} cm²（**不含 seal ring / pad**）\n- {wafer} mm 晶圓粗估晶粒數：{dies}\n"
            "- 模型：Murphy，Y = ((1−e^(−A·D0))/(A·D0))²；**D0 為假設值**（本專案沒有任何製程缺陷資料）\n\n"
            "| D0 (/cm²) | 預估良率 | 每片良品 |\n|---|---|---|\n" + "\n".join(f"| {d} | {y * 100:.2f}% | {int(dies * y)} |" for d, y in rows) +
            "\n\n> 對這麼小的晶粒，良率主要由 D0 假設決定，結論參考價值有限；真實良率需 wafer sort / final test 資料。")
    s.metrics = {"die_um": wh, "yield_pct_d0_0.1": round(rows[1][1] * 100, 2)}
    return s.finish("MODEL", "驗證計畫（無實測）+ Murphy 良率模型（假設 D0）", "模型")


def run(mock: bool) -> list[Stage]:
    c = cfg()
    out = [guard(8, "dft", "DFT", 2, dft, c)]
    r = guard(9, "physical_design", "Physical Design", 2, physical, c, mock)
    pd, rd = r if isinstance(r, tuple) else (r, None)
    out.append(pd)
    out.append(guard(10, "signoff", "Sign-off", 2, signoff, c, rd))
    r = guard(11, "tapeout", "Tape-out", 2, tapeout, c, rd)
    to, gds = r if isinstance(r, tuple) else (r, None)
    out.append(to)
    out.append(guard(12, "silicon", "Silicon", 2, silicon, c, gds))
    # 把 sky130 合成報告補進 07
    if rd:
        d7 = DELIV / "07_synthesis"
        for i, p in enumerate(ol.find_reports(rd, "yosys", "synthesis", limit=3)):
            if d7.exists():
                shutil.copy(p, d7 / f"sky130_{i}_{p.name}")
    return out
