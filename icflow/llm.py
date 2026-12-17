from __future__ import annotations

import os
import re
import time

from .common import TEMPLATES
from .ledger import BudgetExceeded, Ledger  # noqa: F401


class MockLLM:
    """管線自我測試：固定輸出。文件內容明確標示 [mock]。"""
    def complete(self, system: str, user: str, max_tokens: int = 2000, tag: str = "") -> str:
        if tag.startswith("rtl"):
            return "```verilog name=sar_ctrl.v\n" + (TEMPLATES / "rtl_reference.v").read_text(encoding="utf-8") + "```"
        if tag.startswith("spice"):
            return ("```spice name=cdac.sp\n* RC settling self-test\nV1 in 0 DC 0 AC 1\nR1 in out 1k\nC1 out 0 159n\n.control\n"
                    "ac dec 50 10 100k\nmeas ac f3db_hz when vdb(out)=-3.0103\nquit\n.endc\n.end\n```")
        return f"# [mock] {tag}\n\n（mock 模式：不呼叫 LLM。這裡本來是 {tag} 的 LLM 撰寫內容。）\n"


class GroqLLM:
    def __init__(self, ledger: Ledger):
        from groq import Groq
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            raise SystemExit("缺少 GROQ_API_KEY（或加 --mock）")
        self.client, self.ledger = Groq(api_key=key), ledger
        self.model = os.environ.get("IC_MODEL", "openai/gpt-oss-120b")
        self.gap = float(os.environ.get("IC_MIN_INTERVAL", "20"))
        self._last = 0.0

    def complete(self, system: str, user: str, max_tokens: int = 2000, tag: str = "") -> str:
        est = (len(system) + len(user)) // 2 + max_tokens
        self.ledger.check(est)
        if est > 7500:
            raise RuntimeError(f"{tag}: 預估 {est} tokens 超過 8000 TPM，請縮短 prompt/輸出")
        for attempt in range(5):
            wait = self._last + self.gap - time.time()
            if wait > 0:
                time.sleep(wait)
            try:
                r = self.client.chat.completions.create(
                    model=self.model, temperature=0.3, max_tokens=max_tokens,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
                self._last = time.time()
                self.ledger.charge(getattr(r.usage, "total_tokens", est))
                return r.choices[0].message.content or ""
            except Exception as e:  # noqa: BLE001
                self._last = time.time()
                m = str(e)
                if "tokens per day" in m or "TPD" in m:
                    raise BudgetExceeded("Groq 每日 token 額度（TPD）已用完") from e
                if "429" in m or "rate" in m.lower():
                    t = re.search(r"try again in ([0-9.]+)s", m)
                    time.sleep(float(t.group(1)) + 2 if t else 30)
                    continue
                if attempt == 4:
                    raise
                time.sleep(5)
        raise RuntimeError("Groq 重試用盡")


def get_llm(mock: bool, ledger: Ledger):
    return MockLLM() if mock else GroqLLM(ledger)
