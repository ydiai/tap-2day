"""全掃描假設下的隨機圖樣 stuck-at 故障模擬（Yosys 通用閘級 JSON）。

不是商用 ATPG：沒有 deterministic pattern 產生、沒有真正的 scan 插入；
flop 的 Q 視為偽輸入（掃描載入），D/EN 視為偽輸出（掃描取出）。用來給出「可測試性趨勢」與未偵測故障清單。
"""
from __future__ import annotations

import json
import random
from pathlib import Path

GATES = {
    "$_AND_": lambda a, b, m: a & b, "$_NAND_": lambda a, b, m: ~(a & b) & m, "$_OR_": lambda a, b, m: a | b,
    "$_NOR_": lambda a, b, m: ~(a | b) & m, "$_XOR_": lambda a, b, m: a ^ b, "$_XNOR_": lambda a, b, m: ~(a ^ b) & m,
    "$_ANDNOT_": lambda a, b, m: a & (~b & m), "$_ORNOT_": lambda a, b, m: a | (~b & m),
}


def _bits(v):
    return v if isinstance(v, list) else [v]


def analyze(json_path: Path, top: str, n_patterns: int = 2048, seed: int = 1) -> dict:
    mod = json.loads(json_path.read_text(encoding="utf-8"))["modules"][top]
    M = (1 << n_patterns) - 1
    names = {}
    for nm, d in mod["netnames"].items():
        for i, b in enumerate(d["bits"]):
            if isinstance(b, int):
                names.setdefault(b, f"{nm}[{i}]" if len(d["bits"]) > 1 else nm)
    pis, pos = [], []
    for nm, p in mod["ports"].items():
        (pis if p["direction"] == "input" else pos).extend(b for b in p["bits"] if isinstance(b, int))
    gates, flops = [], []
    for c in mod["cells"].values():
        t, cn = c["type"], c["connections"]
        if t.startswith("$_DFF") or t.startswith("$_SDFF"):
            flops.append(c)
        elif t in GATES:
            gates.append((t, _bits(cn["A"])[0], _bits(cn["B"])[0], _bits(cn["Y"])[0]))
        elif t == "$_NOT_":
            gates.append((t, _bits(cn["A"])[0], None, _bits(cn["Y"])[0]))
        elif t == "$_BUF_":
            gates.append((t, _bits(cn["A"])[0], None, _bits(cn["Y"])[0]))
        elif t == "$_MUX_":
            gates.append((t, (_bits(cn["A"])[0], _bits(cn["B"])[0], _bits(cn["S"])[0]), None, _bits(cn["Y"])[0]))
        else:
            raise ValueError(f"不支援的 cell {t}")
    rst_nets = set()
    for f in flops:
        for k in ("R", "S"):
            if k in f["connections"]:
                rst_nets.add(_bits(f["connections"][k])[0])
    qs = [_bits(f["connections"]["Q"])[0] for f in flops]
    free = [n for n in set(pis) | set(qs) if isinstance(n, int)]
    obs = [n for n in pos if isinstance(n, int)]
    for f in flops:
        for k in ("D", "E"):
            if k in f["connections"]:
                b = _bits(f["connections"][k])[0]
                if isinstance(b, int):
                    obs.append(b)
    obs = sorted(set(obs))
    # 拓樸排序
    avail = set(free)
    order, pend = [], list(gates)
    while pend:
        nxt = []
        for g in pend:
            ins = [x for x in (g[1] if isinstance(g[1], tuple) else (g[1], g[2])) if x is not None]
            if all((not isinstance(i, int)) or i in avail for i in ins):
                order.append(g); avail.add(g[3])
            else:
                nxt.append(g)
        if len(nxt) == len(pend):
            raise ValueError("組合迴圈或未解析的輸入")
        pend = nxt
    rng = random.Random(seed)
    base = {n: rng.getrandbits(n_patterns) for n in free}
    for n in rst_nets:          # 非同步 reset 在測試時不啟動（低有效假設：保持 1）
        if n in base:
            base[n] = M

    def simulate(fault=None):
        v = dict(base)
        if fault and fault[0] in v:
            v[fault[0]] = M if fault[1] else 0
        def g(x):
            if x == "1": return M
            if x == "0" or x == "x": return 0
            return v[x]
        for t, a, b, y in order:
            if t == "$_MUX_":
                A, B, S = (g(x) for x in a); r = (A & ~S & M) | (B & S)
            elif t in ("$_NOT_",):
                r = ~g(a) & M
            elif t == "$_BUF_":
                r = g(a)
            else:
                r = GATES[t](g(a), g(b), M)
            if fault and fault[0] == y:
                r = M if fault[1] else 0
            v[y] = r
        return {o: v.get(o, 0) for o in obs}, v

    good, goodv = simulate()
    used = set(obs)
    for t, a, b, y in order:
        used.update(x for x in (a if isinstance(a, tuple) else (a, b)) if isinstance(x, int))
    # clk、非同步 reset 在全掃描測試模式不屬於組合測試範圍，從故障清單排除
    nets = sorted((set(free) | {g[3] for g in order}) & used - rst_nets)
    detect_at, undetected = {}, []
    for n in nets:
        for sa in (0, 1):
            f, _ = simulate((n, sa))
            diff = 0
            for o in obs:
                diff |= f[o] ^ good[o]
            if diff:
                detect_at[(n, sa)] = (diff & -diff).bit_length() - 1
            else:
                undetected.append((names.get(n, f"net{n}"), sa))
    total = len(nets) * 2
    curve = []
    for k in (16, 64, 256, 1024, n_patterns):
        if k <= n_patterns:
            curve.append((k, round(100.0 * sum(1 for i in detect_at.values() if i < k) / total, 2)))
    chain = len(flops)
    pats = next((k for k, pc in curve if pc >= curve[-1][1] - 0.5), n_patterns)
    return {"faults": total, "detected": len(detect_at), "coverage_pct": round(100.0 * len(detect_at) / total, 2), "curve": curve,
            "undetected": undetected[:40], "undetected_count": len(undetected), "flops": chain, "pis": len(pis), "pos": len(pos),
            "patterns_for_plateau": pats, "scan_test_cycles_est": (pats + 1) * (chain + 1) + chain}
