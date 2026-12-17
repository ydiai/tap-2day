"""Token 額度管控：每個 day 一個上限；超過就拒絕呼叫（該階段的 LLM 文件標為略過），不會把整天額度燒光。"""
from __future__ import annotations

from .common import STATE, rw_json, wjson

P = STATE / "tokens.json"


class BudgetExceeded(Exception):
    pass


class Ledger:
    def __init__(self, key: str, cap: int):
        self.key, self.cap = key, cap
        self.data = rw_json(P, {}) or {}

    @property
    def used(self) -> int:
        return int(self.data.get(self.key, 0))

    def check(self, est: int) -> None:
        if self.used + est > self.cap:
            raise BudgetExceeded(f"{self.key} 額度 {self.cap} tokens 不足（已用 {self.used}，本次預估 {est}）")

    def charge(self, n: int) -> None:
        self.data[self.key] = self.used + int(n)
        wjson(P, self.data)
