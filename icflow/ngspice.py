from __future__ import annotations

import re
from pathlib import Path

from .common import sh

BAN = re.compile(r"(?im)^\s*(shell|system|exec|source|cd|write|wrdata|hardcopy|csvwrite|codemodel|osdi|load|plot|gnuplot|rusage)\b|^\s*!|\.(include|lib|inc)\s+['\"]?[/~.]")
NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
RES = re.compile(rf"(?im)^\s*RESULT\s+([A-Za-z_]\w*)\s*[=:]\s*({NUM})")
MEAS = re.compile(rf"(?im)^\s*([A-Za-z_]\w*)\s*=\s*({NUM})\s*(?:from|at|$)")


def run_sp(path: Path, timeout: int = 90) -> dict:
    if BAN.search(path.read_text(encoding="utf-8")):
        return {"ok": False, "log": "BLOCKED：網表含不允許的指令", "results": {}}
    rc, log = sh(["ngspice", "-b", path.name], path.parent, timeout)
    (path.parent / (path.stem + ".log")).write_text(log, encoding="utf-8")
    res = {m.group(1): float(m.group(2)) for m in RES.finditer(log)}
    for m in MEAS.finditer(log):
        res.setdefault(m.group(1), float(m.group(2)))
    fatal = re.search(r"(?i)(fatal|error:|no such|unknown subckt|singular matrix|timestep too small)", log)
    return {"ok": rc == 0 and not fatal and bool(res), "log": log, "results": res}


def check(specs: list[dict], res: dict) -> list[dict]:
    rows = []
    for s in specs:
        v = res.get(s["name"])
        if v is None:
            st = "UNKNOWN"
        elif s["op"] == ">=":
            st = "PASS" if v >= s["target"] else "FAIL"
        elif s["op"] == "<=":
            st = "PASS" if v <= s["target"] else "FAIL"
        else:
            st = "PASS" if s["target"][0] <= v <= s["target"][1] else "FAIL"
        rows.append({**s, "value": v, "status": st})
    return rows
