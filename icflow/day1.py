"""Day 1：Planning → Architecture → Specification → RTL → Verification → Analog → Synthesis。"""
from __future__ import annotations

import datetime as dt
import re
import shutil

from . import ngspice
from .common import STATUS_ICON, TEMPLATES, WORK, Stage, cfg, fence_files, guard, have, sh, status_table, wjson
from .ledger import BudgetExceeded

SYS = ("你是 IC 設計公司的資深工程師，正在為一個小型數位 IP 撰寫工程文件。用繁體中文、Markdown，具體、可查核，"
       "有數字與表格；不要編造不存在的量測結果或工具輸出；不確定的寫「待確認」。控制在 700~1100 字。")


def _doc(llm, tag: str, user: str, max_tokens: int = 1800) -> tuple[str, bool]:
    try:
        return llm.complete(SYS, user, max_tokens=max_tokens, tag=tag), True
    except BudgetExceeded as e:
        return f"> ⚠️ 本文件略過：{e}\n", False


def _contract(c: dict) -> str:
    d = c["design"]
    return (f"設計：{d['title']}（module {d['name']}），PDK {d['pdk']}，clock {d['clock_period_ns']} ns。\n"
            f"介面：\n```\n{c['contract']['ports']}```\n行為：{c['contract']['behavior']}")


# ---------------------------------------------------------------- 1 planning
def planning(c, llm, date: dt.date) -> Stage:
    s = Stage(1, "planning", "Planning（PRD、Project Schedule）", 1)
    prd, ok = _doc(llm, "PRD", f"撰寫 PRD（產品需求文件）：目標應用（SAR ADC 的數位控制）、需求清單（含優先級 P0/P1）、"
                   f"成功標準、範圍外項目、風險、假設。\n{_contract(c)}")
    s.write("PRD.md", f"# PRD — {c['design']['title']}\n\n{prd}")
    d1, d2 = date, date + dt.timedelta(days=1)
    rows = [("Planning/Architecture/Spec", d1, "LLM 文件"), ("RTL + Lint", d1, "Verilator lint"), ("Verification", d1, "Verilator coverage"),
            ("Analog SPICE", d1, "ngspice"), ("Synthesis", d1, "Yosys"), ("DFT", d2, "faultsim"),
            ("Physical Design", d2, "OpenLane"), ("Sign-off", d2, "STA/DRC/LVS/IR"), ("Tape-out", d2, "GDSII + checklist"),
            ("Silicon（模型）", d2, "驗證計畫 + 良率模型")]
    sched = ["# Project Schedule", "", f"兩天時程（Day 1 = {d1}，Day 2 = {d2}；總長受 CI 時間與 LLM 額度限制）", "",
             "| 階段 | 日期 | 工具 | 出場條件 |", "|---|---|---|---|"]
    gate = {"RTL + Lint": "lint 無 error；黃金 TB 0 mismatch", "Verification": "256 碼全過；覆蓋率報告產出", "Synthesis": "Yosys 無 error",
            "Physical Design": "OpenLane 完成並產出 GDSII", "Sign-off": "setup/hold ≥ 0、DRC=0、LVS=0", "Tape-out": "checklist 全 PASS/N-A"}
    sched += [f"| {n} | {d} | {t} | {gate.get(n, '文件產出')} |" for n, d, t in rows]
    sched += ["", f"- Token 額度：Day 1 ≤ {c['budget']['day1_tokens']:,}、Day 2 ≤ {c['budget']['day2_tokens']:,}（Groq 免費層 TPD 200k，組織共用）",
              "- 關鍵路徑：Physical Design（OpenLane 安裝 + 執行）；Day 1 失敗不會阻擋 Day 2（有參考 RTL fallback）"]
    s.write("Project_Schedule.md", "\n".join(sched))
    return s.finish("PASS" if ok else "PARTIAL", "PRD（LLM）+ 兩天時程（程式）" + ("" if ok else "；PRD 因額度略過"), "LLM")


# ---------------------------------------------------------- 2 architecture
def architecture(c, llm) -> Stage:
    s = Stage(2, "architecture", "Architecture（Architecture Document）", 1)
    t, ok = _doc(llm, "Architecture", "撰寫 Architecture Document：系統框圖（ASCII 或 mermaid：SAR logic、比較器、電容式 DAC、取樣開關）、"
                 "SAR FSM（狀態圖與狀態轉移表）、資料路徑與 critical path 預期、時脈/reset 策略、功耗與面積考量、可測試性（DFT）考量、"
                 f"介面時序（waveform 以 ASCII 表示）。\n{_contract(c)}", 2200)
    s.write("Architecture.md", f"# Architecture — {c['design']['title']}\n\n{t}")
    return s.finish("PASS" if ok else "PARTIAL", "架構文件（LLM 撰寫）", "LLM")


# --------------------------------------------------------- 3 specification
def specification(c, llm) -> Stage:
    s = Stage(3, "specification", "Specification（Design Specification）", 1)
    t, ok = _doc(llm, "Spec", "撰寫 Design Specification：功能規格、時序規格（含最大轉換延遲 ≤20 cycles）、reset 行為、邊界條件與錯誤處理"
                 "（start 於 busy 中、reset 中途中止）、可驗證性需求（每條需求給編號 REQ-xxx 以便對應 Test Plan）。\n" + _contract(c), 2200)
    s.write("Design_Specification.md", f"# Design Specification\n\n## 固定介面（由程式帶入，LLM 不可改）\n```\n{c['contract']['ports']}```\n\n{t}")
    return s.finish("PASS" if ok else "PARTIAL", "設計規格（LLM 撰寫；介面表由程式帶入）", "LLM")


# ---------------------------------------------------------------- 4 RTL
def _golden_sim(rtl, outdir):
    shutil.copy(TEMPLATES / "tb_golden.sv", outdir / "tb_golden.sv")
    rc, log = sh(["iverilog", "-g2012", "-Wall", "-o", "sim.vvp", rtl.name, "tb_golden.sv"], outdir, 60)
    if rc != 0:
        return {"ok": False, "why": "iverilog 編譯失敗", "log": log, "res": {}}
    rc, out = sh(["vvp", "sim.vvp"], outdir, 120)
    res = dict(re.findall(r"RESULT (\w+) = (\d+)", out))
    res = {k: int(v) for k, v in res.items()}
    ok = rc == 0 and res.get("mismatches", 1) == 0 and res.get("codes_tested", 0) >= 256 and res.get("latency_cycles", 99) <= 20
    return {"ok": ok, "why": "" if ok else f"黃金 TB 未通過：{res}\n{out[-800:]}", "log": out, "res": res}


def _lint(rtl, outdir):
    rc, log = sh(["verilator", "--lint-only", "-Wall", "-Wno-DECLFILENAME", "-Wno-TIMESCALEMOD", "--top-module", c_top(), rtl.name], outdir, 60)
    warns = re.findall(r"%Warning-(\w+)", log)
    errs = log.count("%Error")
    return {"rc": rc, "errors": errs, "warnings": warns, "log": log}


def c_top() -> str:
    return cfg()["design"]["name"]


def rtl(c, llm, mock: bool) -> Stage:
    s = Stage(4, "rtl", "RTL（RTL Source、Lint Report）", 1)
    work = WORK / "rtl"
    work.mkdir(parents=True, exist_ok=True)
    f = work / "sar_ctrl.v"
    feedback, hist, used_ref = "", [], False
    lint, sim = {"errors": 1, "warnings": [], "log": ""}, {"ok": False, "why": "", "log": "", "res": {}}
    for n in range(1, 4):
        try:
            txt = llm.complete("你是 RTL 工程師。只輸出一個 ```verilog name=sar_ctrl.v 區塊（完整可合成 module）與一行 // 註解；不要其他文字。",
                               f"依下列規格寫 module sar_ctrl。\n{_contract(c)}\n" + (f"\n上一輪問題（請修正）：\n{feedback}\n" if feedback else ""),
                               max_tokens=1500, tag=f"rtl#{n}")
            code = next(iter(fence_files(txt).values()), "")
        except BudgetExceeded as e:
            hist.append(f"attempt {n}: 略過（{e}）")
            break
        if "module sar_ctrl" not in code:
            feedback = "沒有輸出 module sar_ctrl 的 verilog 區塊"
            hist.append(f"attempt {n}: 格式錯誤")
            continue
        f.write_text(code, encoding="utf-8")
        lint = _lint(f, work)
        sim = _golden_sim(f, work) if lint["errors"] == 0 else {"ok": False, "why": "lint 有 error", "log": lint["log"], "res": {}}
        hist.append(f"attempt {n}: lint errors={lint['errors']} warnings={len(lint['warnings'])}；黃金 TB={'PASS' if sim['ok'] else 'FAIL'} {sim['res']}")
        if lint["errors"] == 0 and sim["ok"]:
            break
        feedback = (lint["log"][-900:] if lint["errors"] else "") + "\n" + sim["why"][-900:]
    final_ok = f.exists() and lint["errors"] == 0 and sim["ok"]
    if not final_ok and c["design"]["fallback_to_reference_rtl"]:
        shutil.copy(TEMPLATES / "rtl_reference.v", f)
        used_ref = True
        lint, sim = _lint(f, work), _golden_sim(f, work)
    s.copy(f, "sar_ctrl.v")
    s.write("Lint_Report.md", "# Lint Report（Verilator --lint-only -Wall）\n\n" +
            f"- 最終使用的 RTL：{'**參考 RTL（LLM 版本未通過，fallback）**' if used_ref else 'LLM 撰寫版本'}\n"
            f"- errors: {lint['errors']}，warnings: {len(lint['warnings'])}（{', '.join(sorted(set(lint['warnings']))) or '無'}）\n\n"
            "## 嘗試紀錄\n" + "\n".join(f"- {h}" for h in hist) + "\n\n## 原始輸出\n```\n" + (lint["log"] or "(無輸出＝乾淨)")[-3000:] + "\n```")
    s.metrics = {"used_reference_rtl": used_ref, "lint_errors": lint["errors"], "lint_warnings": len(lint["warnings"]), "golden": sim["res"]}
    wjson(WORK / "rtl_meta.json", s.metrics)
    if lint["errors"] or not sim["ok"]:
        return s.finish("FAIL", "RTL 未通過 lint/黃金 TB", "Verilator+iverilog")
    st = "PARTIAL" if used_ref else "PASS"
    return s.finish(st, ("⚠️ LLM RTL 未通過，已改用參考 RTL；" if used_ref else "LLM RTL 通過；") +
                    f"lint warnings={len(lint['warnings'])}，黃金 TB 0 mismatch，延遲 {sim['res'].get('latency_cycles')} cycles", "Verilator+iverilog")


# ------------------------------------------------------------ 5 verification
def verification(c, llm) -> Stage:
    s = Stage(5, "verification", "Verification（Test Plan、Coverage Report）", 1)
    plan, ok = _doc(llm, "TestPlan", "撰寫 Test Plan：驗證目標、測試項目表（Test ID、對應 REQ、方法、通過準則）、覆蓋率目標（line/toggle/FSM）、"
                    "回歸策略、已知缺口。已有人工撰寫的黃金 testbench：全 256 碼掃描、連續轉換、中途 reset；請據此對應。\n" + _contract(c), 2000)
    s.write("Test_Plan.md", f"# Test Plan\n\n{plan}\n\n## 黃金 Testbench（人工撰寫，非 LLM）\n- 全 256 個 vin 碼逐一轉換並比對 result\n- 連續轉換（back-to-back）\n- 轉換中途 reset 後 busy 必須清除，並可再轉換\n- 最大延遲量測（≤20 cycles）")
    if not have("verilator"):
        return s.finish("SKIPPED", "缺 verilator，無法產生覆蓋率", "—")
    obj = WORK / "cov"
    shutil.rmtree(obj, ignore_errors=True)
    obj.mkdir(parents=True)
    rtlp = WORK / "rtl" / "sar_ctrl.v"
    rc, log = sh(["verilator", "--cc", "--exe", "--build", "--timing", "--coverage", "-Wno-fatal", "-Wno-TIMESCALEMOD", "--top-module", "tb",
                  "-Mdir", str(obj), str(rtlp), str(TEMPLATES / "tb_golden.sv"), str(TEMPLATES / "sim_main.cpp")], WORK, 600)
    if rc != 0:
        s.write("Coverage_Report.md", f"# Coverage Report\n\nVerilator 建置失敗\n```\n{log[-2000:]}\n```")
        return s.finish("FAIL", "Verilator 建置失敗", "Verilator")
    rc, out = sh(["./Vtb"], obj, 300)
    res = {k: int(v) for k, v in re.findall(r"RESULT (\w+) = (\d+)", out)}
    sh(["verilator_coverage", "--annotate", "ann", "--annotate-min", "1", "cov.dat"], obj, 60)
    _, cov = sh(["verilator_coverage", "--annotate", "ann", "--annotate-min", "1", "cov.dat"], obj, 60)
    m = re.search(r"Total coverage \((\d+)/(\d+)\)\s+([\d.]+)%", cov)
    pct = float(m.group(3)) if m else None
    ann = obj / "ann" / "sar_ctrl.v"
    uncovered = [ln for ln in ann.read_text(encoding="utf-8").splitlines() if ln.startswith("%00")][:40] if ann.exists() else []
    passed = res.get("mismatches", 1) == 0 and res.get("codes_tested", 0) >= 256
    s.write("Coverage_Report.md", "# Coverage Report（Verilator 5，真實模擬）\n\n"
            f"- 回歸結果：codes_tested={res.get('codes_tested')}，mismatches={res.get('mismatches')}，latency_cycles={res.get('latency_cycles')}\n"
            f"- 總覆蓋率（line + toggle 等 Verilator 點數）：{('%.1f%%' % pct) if pct is not None else '無法解析'}"
            f"（{m.group(1)}/{m.group(2)} 個點）\n\n## 未覆蓋的行（%00 標記）\n```\n" + ("\n".join(uncovered) or "（無）") + "\n```\n\n## 模擬輸出\n```\n" + out[-1500:] + "\n```")
    if ann.exists():
        s.copy(ann, "sar_ctrl.annotated.v")
    s.metrics = {"coverage_pct": pct, **res}
    return s.finish("PASS" if passed and pct is not None else "FAIL",
                    f"黃金 TB {'全過' if passed else '失敗'}；覆蓋率 {('%.1f%%' % pct) if pct is not None else '?'}", "Verilator")


# ----------------------------------------------------------------- 6 analog
def analog(c, llm, mock: bool) -> Stage:
    s = Stage(6, "analog", "Analog（Schematic、SPICE Report）", 1)
    specs = ([{"name": "f3db_hz", "op": "between", "target": [900, 1100], "unit": "Hz"}] if mock else
             [{"name": "lsb_mv", "op": "between", "target": [3.7, 4.1], "unit": "mV"},
              {"name": "settle_ns", "op": "<=", "target": 20, "unit": "ns"}])
    prompt = ("寫 ngspice 網表：8-bit 二進位加權電容 DAC（Vref=1.0V、Cunit=10fF、開關用 voltage-controlled switch 或電阻 1k）的 MSB 大躍遷"
              "（碼 0x7F→0x80）暫態。用 `meas tran` 直接以名稱 lsb_mv（單位 mV，=Vref/256 的理論或量測 LSB 步階）與 settle_ns（輸出進入 ±0.5LSB 的時間，ns）輸出；"
              "或用 echo \"RESULT name = $&value\"。不得 .include 外部檔；.control 結尾 quit。只輸出 ```spice name=cdac.sp 區塊。") if not mock else "mock"
    feedback, best = "", None
    for n in range(1, 3):
        try:
            txt = llm.complete("你是類比 IC 工程師，只輸出一個 spice fenced block。", prompt + (f"\n上一輪回饋：{feedback}" if feedback else ""),
                               max_tokens=1800, tag=f"spice#{n}")
        except BudgetExceeded as e:
            feedback = str(e); break
        code = next(iter(fence_files(txt).values()), "")
        sp = WORK / "analog"
        sp.mkdir(parents=True, exist_ok=True)
        (sp / "cdac.sp").write_text(code, encoding="utf-8")
        r = ngspice.run_sp(sp / "cdac.sp") if have("ngspice") else {"ok": False, "log": "ngspice 未安裝", "results": {}}
        rows = ngspice.check(specs, r["results"]) if r["ok"] else ngspice.check(specs, {})
        best = (r, rows)
        if r["ok"] and all(x["status"] == "PASS" for x in rows):
            break
        feedback = ("ngspice 失敗：" + r["log"][-700:]) if not r["ok"] else "；".join(f"{x['name']}={x['value']} 需 {x['op']} {x['target']}" for x in rows if x["status"] != "PASS")
    if not best:
        s.write("SPICE_Report.md", f"# SPICE Report\n\n未能產生網表：{feedback}")
        return s.finish("SKIPPED", "無網表（額度或格式問題）", "ngspice")
    r, rows = best
    s.copy(WORK / "analog" / "cdac.sp", "cdac_schematic_netlist.sp")
    s.write("Schematic.md", "# Schematic（網表即 schematic；無 GUI 繪圖）\n\n"
            "```\n  Vin ─[S_samp]─┬─ Ctop ── comparator(+)      Vdac_i = Σ bit_i·Vref·2^i/256\n                ├─ C7(128u)─[S7]─ Vref/GND\n"
            "                ├─ C6 … C0 (binary weighted) \n                └─ Cdummy(1u)\n```\n\n完整網表見 `cdac_schematic_netlist.sp`。")
    allp = r["ok"] and all(x["status"] == "PASS" for x in rows)
    s.write("SPICE_Report.md", "# SPICE Report（ngspice，內嵌理想元件；無 PDK 類比模型）\n\n| 量測 | 規格 | 模擬值 | 判定 |\n|---|---|---|---|\n" +
            "\n".join(f"| {x['name']} | {x['op']} {x['target']} {x.get('unit', '')} | {x['value'] if x['value'] is not None else '—'} | {x['status']} |" for x in rows) +
            "\n\n## ngspice log（末段）\n```\n" + r["log"][-2000:] + "\n```\n\n> 判定由程式依 ngspice 輸出計算；此為行為/理想元件層級，不代表任何製程。")
    s.metrics = {x["name"]: x["value"] for x in rows}
    return s.finish("PASS" if allp else "PARTIAL", ("全部量測達標" if allp else "部分量測未達標/未取得；見報告") + ("（mock 自我測試）" if mock else ""), "ngspice")


# -------------------------------------------------------------- 7 synthesis
def synthesis(c) -> Stage:
    s = Stage(7, "synthesis", "Synthesis（Synthesis Report）", 1)
    if not have("yosys"):
        return s.finish("SKIPPED", "缺 yosys", "—")
    rtlp = WORK / "rtl" / "sar_ctrl.v"
    top = c["design"]["name"]
    rc, log = sh(["yosys", "-q", "-l", "yosys.log", "-p",
                  f"read_verilog {rtlp}; synth -top {top} -flatten; abc -g AND,NAND,OR,NOR,XOR,XNOR,ANDNOT,ORNOT,MUX; opt_clean; "
                  f"tee -o stat.rpt stat; write_json netlist.json; write_verilog -noattr netlist_generic.v"], WORK, 300)
    stat = (WORK / "stat.rpt").read_text(encoding="utf-8") if (WORK / "stat.rpt").exists() else log
    cells = re.search(r"Number of cells:\s+(\d+)", stat)
    flops = sum(int(m.group(1)) for m in re.finditer(r"\$_S?DFF\w*_\s+(\d+)", stat))
    s.write("Synthesis_Report.md", "# Synthesis Report（Yosys，通用閘庫；非 sky130 對映）\n\n"
            "> 這是 Day 1 的通用閘級合成（結構/面積趨勢）。Day 2 的 OpenLane 會用 sky130 cell 重新合成並把真正的 sky130 報告附在此資料夾。\n\n"
            f"- cell 總數：{cells.group(1) if cells else '?'}；flip-flop：{flops}\n\n## stat\n```\n{stat[-3500:]}\n```\n\n## yosys log（錯誤/警告）\n```\n" +
            "\n".join(l for l in open(WORK / 'yosys.log', encoding='utf-8').read().splitlines() if 'arning' in l or 'rror' in l)[:1500] + "\n```")
    s.copy(WORK / "netlist_generic.v")
    s.metrics = {"cells": int(cells.group(1)) if cells else None, "flops": flops}
    return s.finish("PASS" if rc == 0 and cells else "FAIL", f"cells={s.metrics['cells']}，flops={flops}（通用閘庫）", "Yosys")


def run(llm, mock: bool, date: dt.date) -> list[Stage]:
    c = cfg()
    return [guard(1, "planning", "Planning", 1, planning, c, llm, date), guard(2, "architecture", "Architecture", 1, architecture, c, llm),
            guard(3, "specification", "Specification", 1, specification, c, llm), guard(4, "rtl", "RTL", 1, rtl, c, llm, mock),
            guard(5, "verification", "Verification", 1, verification, c, llm), guard(6, "analog", "Analog", 1, analog, c, llm, mock),
            guard(7, "synthesis", "Synthesis", 1, synthesis, c)]
