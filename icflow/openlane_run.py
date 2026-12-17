"""OpenLane 2 執行與結果收集。只信任 metrics.json 的數字；找不到的 key 一律標 UNKNOWN，不會當作 PASS。"""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
from pathlib import Path

from .common import WORK, cfg, have, sh, wjson

RUN_TAG = "day2"


def prepare(rtl: Path, c: dict) -> Path:
    d = WORK / "openlane"
    shutil.rmtree(d, ignore_errors=True)
    (d / "src").mkdir(parents=True)
    shutil.copy(rtl, d / "src" / rtl.name)
    wjson(d / "config.json", {
        "DESIGN_NAME": c["design"]["name"], "VERILOG_FILES": f"dir::src/{rtl.name}", "CLOCK_PORT": "clk",
        "CLOCK_PERIOD": c["design"]["clock_period_ns"], "PDK": c["design"]["pdk"], "FP_CORE_UTIL": 35,
    })
    return d


def available() -> str:
    if os.environ.get("OPENLANE_CMD"):
        return os.environ["OPENLANE_CMD"]
    rc, _ = sh(["python3", "-c", "import openlane"], timeout=30)
    if rc == 0 and have("docker"):
        return "python3 -m openlane --dockerized"
    if rc == 0 and have("openroad") and have("yosys"):
        return "python3 -m openlane"
    return ""


def run(d: Path, cmd: str, timeout: int = 3300) -> dict:
    env = {k: os.environ[k] for k in ("PDK_ROOT", "DOCKER_HOST", "XDG_RUNTIME_DIR", "USER") if os.environ.get(k)}
    rc, log = sh(cmd.split() + ["--run-tag", RUN_TAG, "config.json"], d, timeout, env=env)
    (d / "openlane.log").write_text(log, encoding="utf-8")
    return {"rc": rc, "log": log}


def run_dir(d: Path) -> Path | None:
    p = d / "runs" / RUN_TAG
    return p if p.exists() else None


def flat_metrics(rd: Path) -> dict:
    m = next(iter(sorted(rd.glob("**/final/metrics.json"))), None)
    return json.loads(m.read_text(encoding="utf-8")) if m else {}


def keys(metrics: dict, pattern: str) -> dict:
    r = re.compile(pattern)
    return {k: v for k, v in metrics.items() if r.search(k) and isinstance(v, (int, float))}


def gds_files(rd: Path) -> list[Path]:
    return sorted(rd.glob("**/final/gds/*.gds")) or sorted(rd.glob("**/final/klayout_gds/*.gds"))


def find_reports(rd: Path, *substr: str, limit: int = 6, max_bytes: int = 400_000) -> list[Path]:
    out = []
    for p in sorted(rd.rglob("*")):
        low = str(p.relative_to(rd)).lower()
        if p.is_file() and p.suffix in (".rpt", ".log", ".json", ".txt", ".md") and any(s in low for s in substr) and p.stat().st_size <= max_bytes:
            out.append(p)
    return out[:limit]


def gds_bbox_um(p: Path) -> tuple[float, float] | None:
    """最小 GDSII 解析：取所有 XY 座標範圍，單位用 UNITS 記錄換算成 um。"""
    data, i, xs, ys, db_m = p.read_bytes(), 0, [], [], 1e-9
    while i + 4 <= len(data):
        n, rt = struct.unpack(">HB", data[i:i + 3])
        if n < 4:
            break
        body = data[i + 4:i + n]
        if rt == 0x03 and len(body) >= 16:       # UNITS: [user units per db unit][db unit in meters] 各 8-byte excess-64 real
            def real(b):
                sign = -1 if b[0] & 0x80 else 1
                exp = (b[0] & 0x7F) - 64
                mant = int.from_bytes(b[1:8], "big") / (1 << 56)
                return sign * mant * (16 ** exp)
            db_m = real(body[8:16])
        elif rt == 0x10:
            pts = struct.unpack(f">{len(body) // 4}i", body)
            xs += pts[0::2]; ys += pts[1::2]
        i += n
    if not xs:
        return None
    k = db_m * 1e6
    return ((max(xs) - min(xs)) * k, (max(ys) - min(ys)) * k)
