from __future__ import annotations

import argparse
import datetime as dt
import os
import sys

from . import day1, day2, mailer
from .common import STATE, cfg, rw_json, wjson
from .ledger import Ledger
from .llm import get_llm


def today() -> dt.date:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()


def run_day(n: int, mock: bool, date: dt.date) -> None:
    c = cfg()
    ledger = Ledger(f"day{n}", c["budget"][f"day{n}_tokens"])
    prog = rw_json(STATE / "progress.json", {}) or {}
    if n == 1:
        stages = day1.run(get_llm(mock, ledger), mock, date)
    else:
        stages = day2.run(mock)
    prog[f"day{n}"] = date.isoformat()
    wjson(STATE / "progress.json", prog)
    for s in stages:
        print(f"[{s.status:7}] #{s.num} {s.title} — {s.summary}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="icflow")
    ap.add_argument("cmd", choices=["day1", "day2", "auto", "mail"])
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--date")
    ap.add_argument("--day", type=int, choices=[1, 2])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--plan", action="store_true", help="只決定今天要跑哪一天（輸出 day=N），不執行")
    a = ap.parse_args(argv)
    date = dt.date.fromisoformat(a.date) if a.date else today()
    if a.cmd == "mail":
        sys.exit(mailer.mail(a.day or 1, a.dry_run))
    n = {"day1": 1, "day2": 2}.get(a.cmd)
    if a.cmd == "auto":
        prog = rw_json(STATE / "progress.json", {}) or {}
        n = 1 if "day1" not in prog else (2 if "day2" not in prog else 0)
        if not n:
            print("兩天流程都已完成；要重跑請刪除 state/progress.json")
            return
        if n == 2 and prog["day1"] == date.isoformat() and not os.environ.get("ALLOW_SAME_DAY"):
            print("Day 1 今天剛跑完；Day 2 排到明天（設 ALLOW_SAME_DAY=1 可立刻接著跑）")
            n = 0
    if a.plan or not n:
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a", encoding="utf-8") as f:
                f.write(f"day={n}\n")
        print(f"day={n}")
        return
    run_day(n, a.mock, date)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"day={n}\n")


if __name__ == "__main__":
    main()
