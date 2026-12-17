"""每天寄一封信：本文 = 各階段狀態表與警示；附件 = 當天各階段文件 zip（含 GDSII）。Secrets：SMTP_HOST/PORT/USER/PASS、MAIL_TO（可選 MAIL_FROM）。"""
from __future__ import annotations

import io
import os
import smtplib
import ssl
import zipfile
from email.message import EmailMessage

from .common import DELIV, STATE, STATUS_ICON, load_stages, rw_json, status_table

MAX_ZIP = 18 * 1024 * 1024


def build(day: int, sender: str, to: list[str], run_url: str = "") -> EmailMessage:
    st = [s for s in load_stages() if s["day"] == day]
    cnt = {}
    for s in st:
        cnt[s["status"]] = cnt.get(s["status"], 0) + 1
    tok = (rw_json(STATE / "tokens.json", {}) or {}).get(f"day{day}")
    warn = []
    for s in st:
        if s["status"] in ("FAIL", "SKIPPED"):
            warn.append(f"- {STATUS_ICON[s['status']]} #{s['num']} {s['title']}：{s['summary']}")
        if s["slug"] == "rtl" and s["metrics"].get("used_reference_rtl"):
            warn.append("- ⚠️ RTL：LLM 版本未通過驗證，已改用參考 RTL（後續所有結果都是參考 RTL 的）")
    body = [f"IC 兩天 RTL→GDSII 流程 — Day {day}", "", status_table(st), "",
            "圖例：✅ 工具實際執行且由程式判定　🟡 部分/近似　🧮 模型（非實測）　📝 計畫　⏭️ 略過", "",
            "需要注意：" if warn else "沒有失敗或略過的階段。", *warn, "",
            f"LLM token 使用：{tok if tok is not None else '—'}", "",
            "誠實聲明：開源 sky130 展示流程，不是正式 tape-out；DFT 為隨機圖樣近似；Silicon 階段無實測資料。"]
    if run_url:
        body.append(f"Actions run：{run_url}")
    msg = EmailMessage()
    n_pass = cnt.get("PASS", 0)
    msg["Subject"] = f"[IC 兩天流程] Day {day}：{n_pass}/{len(st)} 階段 PASS" + (f"，{cnt['FAIL']} FAIL" if cnt.get("FAIL") else "")
    msg["From"], msg["To"] = sender, ", ".join(to)
    msg.set_content("\n".join(body))
    files = []
    for s in st:
        for d in s["docs"]:
            p = DELIV / f"{s['num']:02d}_{s['slug']}" / d
            if p.exists():
                files.append((p, f"{s['num']:02d}_{s['slug']}/{d}"))
    files.append((DELIV / "INDEX.md", "INDEX.md"))
    files = [f for f in files if f[0].exists()]
    files.sort(key=lambda f: f[0].stat().st_size)
    buf, total, skipped = io.BytesIO(), 0, []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p, arc in files:
            if total + p.stat().st_size > MAX_ZIP:
                skipped.append(arc); continue
            z.write(p, arc); total += p.stat().st_size
        if skipped:
            z.writestr("SKIPPED_TOO_LARGE.txt", "\n".join(skipped))
    msg.add_attachment(buf.getvalue(), maintype="application", subtype="zip", filename=f"ic-day{day}-deliverables.zip")
    return msg


def send(msg: EmailMessage) -> None:
    host, port = os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "465"))
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=60) as s:
            s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"]); s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=60) as s:
            s.starttls(context=ctx); s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"]); s.send_message(msg)


def mail(day: int, dry: bool = False) -> int:
    miss = [k for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS", "MAIL_TO") if not os.environ.get(k)]
    if miss and not dry:
        print(f"::warning::缺少 {', '.join(miss)}，略過寄信")
        return 0
    to = [x.strip() for x in os.environ.get("MAIL_TO", "me@example.com").replace(";", ",").split(",") if x.strip()]
    run = ""
    if os.environ.get("GITHUB_RUN_ID"):
        run = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    msg = build(day, os.environ.get("MAIL_FROM") or os.environ.get("SMTP_USER", "agent@example.com"), to, run)
    if dry:
        print(msg["Subject"], [p.get_filename() for p in msg.iter_attachments()]); return 0
    send(msg)
    print(f"已寄出：{msg['Subject']}")
    return 0
