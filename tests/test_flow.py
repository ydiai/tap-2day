import os, shutil, struct, subprocess, sys
from pathlib import Path
import pytest

SRC = Path(__file__).resolve().parents[1]
need = pytest.mark.skipif(not all(shutil.which(t) for t in ("iverilog", "verilator", "yosys", "ngspice")), reason="缺模擬工具")


def run(root, *args, env=None):
    e = {**os.environ, "IC_ROOT": str(root), "PYTHONPATH": str(SRC), **(env or {})}
    return subprocess.run([sys.executable, "-m", "icflow", *args], cwd=SRC, env=e, capture_output=True, text=True)


@need
def test_day1_day2_mock_and_mail(tmp_path):
    r = run(tmp_path, "day1", "--mock", "--date", "2026-12-17")
    assert r.returncode == 0, r.stderr
    assert r.stdout.count("[PASS") == 7, r.stdout
    assert (tmp_path / "deliverables/04_rtl/sar_ctrl.v").exists() and (tmp_path / "deliverables/05_verification/Coverage_Report.md").exists()
    assert "Day 2" in run(tmp_path, "auto", "--date", "2026-12-17").stdout          # 同天不連跑
    r = run(tmp_path, "auto", "--date", "2026-12-18", "--mock")
    assert r.returncode == 0 and "#8 DFT" in r.stdout and "[SKIPPED] #9" in r.stdout    # 沒有 OpenLane 時不假造 layout
    assert not list((tmp_path / "deliverables/11_tapeout").glob("*.gds"))
    assert "兩天流程都已完成" in run(tmp_path, "auto", "--date", "2026-12-19").stdout
    for d in (1, 2):
        out = run(tmp_path, "mail", "--day", str(d), "--dry-run").stdout
        assert f"Day {d}" in out and f"ic-day{d}-deliverables.zip" in out


def test_ledger_blocks_over_budget(tmp_path, monkeypatch):
    monkeypatch.setenv("IC_ROOT", str(tmp_path)); sys.path.insert(0, str(SRC))
    import importlib, icflow.common as cm, icflow.ledger as lg
    importlib.reload(cm); importlib.reload(lg)
    L = lg.Ledger("day1", 1000)
    L.check(900); L.charge(900)
    with pytest.raises(lg.BudgetExceeded):
        L.check(200)


def test_signoff_checks_unknown_is_not_pass(tmp_path, monkeypatch):
    monkeypatch.setenv("IC_ROOT", str(tmp_path)); sys.path.insert(0, str(SRC))
    from icflow import day2
    good = {"timing__setup__ws": 1.2, "timing__setup__ws__corner:ss": 0.3, "timing__hold__ws": 0.1, "magic__drc_error__count": 0,
            "design__lvs_error__count": 0, "ir__voltage__worst": 1.79}
    rows = {r["item"]: r for r in day2.checks(good, 1.8)}
    assert rows["setup WNS ≥ 0 (ns)"]["value"] == 0.3 and rows["setup WNS ≥ 0 (ns)"]["status"] == "PASS"
    assert rows["IR drop < 5% VDD"]["status"] == "PASS"
    bad = day2.checks({"timing__setup__ws": -0.2, "magic__drc_error__count": 3}, 1.8)
    st = {r["item"]: r["status"] for r in bad}
    assert st["setup WNS ≥ 0 (ns)"] == "FAIL" and st["DRC (Magic) = 0"] == "FAIL"
    assert st["LVS errors = 0"] == "UNKNOWN" and st["hold WNS ≥ 0 (ns)"] == "UNKNOWN"   # 缺 key 不是 PASS


def test_gds_bbox_and_yield(tmp_path, monkeypatch):
    monkeypatch.setenv("IC_ROOT", str(tmp_path)); sys.path.insert(0, str(SRC))
    from icflow import openlane_run as ol, day2
    def rec(rt, dt, body=b""):
        return struct.pack(">HBB", 4 + len(body), rt, dt) + body
    def real(x):  # excel-64 real
        e = 0
        while x >= 1: x /= 16; e += 1
        while x < 1 / 16: x *= 16; e -= 1
        return bytes([64 + e]) + int(x * (1 << 56)).to_bytes(7, "big")
    g = rec(0, 2, b"\x00\x03") + rec(3, 5, real(1e-3) + real(1e-9)) + rec(8, 0) + \
        rec(0x10, 3, struct.pack(">8i", 0, 0, 100000, 0, 100000, 50000, 0, 50000)) + rec(0x11, 0)   # 100 x 50 um（1nm db）
    p = tmp_path / "x.gds"; p.write_bytes(g)
    w, h = ol.gds_bbox_um(p)
    assert abs(w - 100) < 0.5 and abs(h - 50) < 0.5
    assert 0 < day2.murphy(1e-4, 0.1) <= 1 and day2.murphy(0, 0.1) == 1


@need
def test_faultsim_and_failing_stage_is_guarded(tmp_path):
    sys.path.insert(0, str(SRC))
    from icflow import faultsim
    r = run(tmp_path, "day1", "--mock", "--date", "2026-12-17")
    j = tmp_path / "work/netlist.json"
    res = faultsim.analyze(j, "sar_ctrl")
    assert res["faults"] > 100 and res["coverage_pct"] > 90
    # day2 在沒有 day1 產物的目錄執行：DFT 應該 SKIPPED 而不是整天崩潰
    empty = tmp_path / "empty"; empty.mkdir()
    r = run(empty, "day2", "--mock", "--date", "2026-12-18")
    assert r.returncode == 0 and "[SKIPPED] #8" in r.stdout


@need
def test_rtl_repair_and_reference_fallback(tmp_path):
    code = r'''
import sys, json
sys.path.insert(0, %r)
from icflow import day1
from icflow.common import cfg, TEMPLATES
good = (TEMPLATES / "rtl_reference.v").read_text()
bad = good.replace("nd | (8'h01 << (bitn - 3'd1))", "nd")   # 少了試探下一位元 → 黃金 TB 必 fail
class L:
    def __init__(s, seq): s.seq, s.n = seq, 0
    def complete(s, sy, u, max_tokens=0, tag=""):
        s.n += 1; return "```verilog name=sar_ctrl.v\n" + s.seq[min(s.n - 1, len(s.seq) - 1)] + "```"
llm = L([bad, good]); st = day1.rtl(cfg(), llm, False)
print("A", st.status, llm.n, st.metrics["used_reference_rtl"])
llm = L([bad]); st = day1.rtl(cfg(), llm, False)
print("B", st.status, llm.n, st.metrics["used_reference_rtl"])
''' % str(SRC)
    r = subprocess.run([sys.executable, "-c", code], env={**os.environ, "IC_ROOT": str(tmp_path)}, capture_output=True, text=True)
    assert "A PASS 2 False" in r.stdout, r.stdout + r.stderr          # 第二輪修好
    assert "B PARTIAL 3 True" in r.stdout, r.stdout + r.stderr        # 三輪都壞 → 參考 RTL，且明確標 PARTIAL
