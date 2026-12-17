# Schematic（網表即 schematic；無 GUI 繪圖）

```
  Vin ─[S_samp]─┬─ Ctop ── comparator(+)      Vdac_i = Σ bit_i·Vref·2^i/256
                ├─ C7(128u)─[S7]─ Vref/GND
                ├─ C6 … C0 (binary weighted) 
                └─ Cdummy(1u)
```

完整網表見 `cdac_schematic_netlist.sp`。
