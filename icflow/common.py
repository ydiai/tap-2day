from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("IC_ROOT", Path(__file__).resolve().parents[1]))
TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
DELIV = ROOT / "deliverables"
WORK = ROOT / "work"
STATE = ROOT / "state"
STATUS_ICON = {"PASS": "✅", "FAIL": "❌", "PARTIAL": "🟡", "MODEL": "🧮", "SKIPPED": "⏭️", "PLAN": "📝"}


def cfg() -> dict:
    return yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "design.yaml").read_text(encoding="utf-8"))


def sh(cmd: list[str], cwd: Path | None = None, timeout: int = 300, env: dict | None = None) -> tuple[int, str]:
    e = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), "LANG": "C"}
    e.update(env or {})
    try:
        p = subprocess.run(cmd, cwd=cwd, env=e, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"TIMEOUT after {timeout}s"
    except FileNotFoundError:
        return 127, f"{cmd[0]}: command not found"


def have(tool: str) -> bool:
    return shutil.which(tool) is not None


def rw_json(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def wjson(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def fence_files(text: str) -> dict:
    """解析 ```lang name=x ...``` 區塊 → {name: body}（無 name 以 lang 為 key）。"""
    out = {}
    for lang, name, body in re.findall(r"```([A-Za-z][\w+-]*)(?:[ \t]+name=([\w.\-]+))?[ \t]*\n(.*?)```", text, re.S):
        out[name or lang.lower()] = body
    return out


class Stage:
    """每個階段的結果與文件。"""
    def __init__(self, num: int, slug: str, title: str, day: int):
        self.num, self.slug, self.title, self.day = num, slug, title, day
        self.dir = DELIV / f"{num:02d}_{slug}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.status, self.tool, self.summary, self.docs, self.metrics, self.notes = "PASS", "", "", [], {}, []

    def write(self, name: str, text: str) -> Path:
        p = self.dir / name
        p.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
        if name not in self.docs:
            self.docs.append(name)
        return p

    def copy(self, src: Path, name: str | None = None) -> None:
        shutil.copy(src, self.dir / (name or src.name))
        if (name or src.name) not in self.docs:
            self.docs.append(name or src.name)

    def finish(self, status: str, summary: str, tool: str = "") -> "Stage":
        self.status, self.summary, self.tool = status, summary, tool or self.tool
        rec = {"num": self.num, "slug": self.slug, "title": self.title, "day": self.day, "status": status, "tool": self.tool,
               "summary": summary, "docs": self.docs, "metrics": self.metrics, "notes": self.notes}
        wjson(self.dir / "stage.json", rec)
        update_index()
        return self


def load_stages() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(DELIV.glob("[0-9][0-9]_*/stage.json"))]


def status_table(stages: list[dict]) -> str:
    L = ["| # | 階段 | 狀態 | 工具/來源 | 結果 | 文件 |", "|---|---|---|---|---|---|"]
    for s in stages:
        L.append(f"| {s['num']} | {s['title']} | {STATUS_ICON.get(s['status'], '')} {s['status']} | {s['tool'] or '—'} | "
                 f"{s['summary'].replace('|', '/')} | {'、'.join(s['docs'][:6])} |")
    return "\n".join(L)


def update_index() -> None:
    st = load_stages()
    DELIV.mkdir(parents=True, exist_ok=True)
    (DELIV / "INDEX.md").write_text(
        "# 交付文件索引\n\n" + status_table(st) +
        "\n\n> ✅ 工具實際執行且由程式判定　🟡 部分/近似　🧮 模型（非實測）　📝 計畫　⏭️ 略過（缺工具）\n", encoding="utf-8")


def guard(num: int, slug: str, title: str, day: int, fn, *a, **k):
    """階段若丟出例外：不讓整天失敗，改成一個 FAIL 階段並保留 traceback，後續階段與寄信照常進行。"""
    import traceback
    try:
        return fn(*a, **k)
    except Exception:  # noqa: BLE001
        st = Stage(num, slug, title, day)
        st.write("error.txt", traceback.format_exc())
        return st.finish("FAIL", "階段執行時發生例外（見 error.txt）", "—")
