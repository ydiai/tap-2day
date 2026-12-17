# Synthesis Report（Yosys，通用閘庫；非 sky130 對映）

> 這是 Day 1 的通用閘級合成（結構/面積趨勢）。Day 2 的 OpenLane 會用 sky130 cell 重新合成並把真正的 sky130 報告附在此資料夾。

- cell 總數：85；flip-flop：23

## stat
```

5. Printing statistics.

=== sar_ctrl ===

   Number of wires:                 55
   Number of wire bits:             89
   Number of public wires:          11
   Number of public wire bits:      35
   Number of memories:               0
   Number of memory bits:            0
   Number of processes:              0
   Number of cells:                 85
     $_ANDNOT_                       3
     $_AND_                         17
     $_DFFE_PN0P_                   19
     $_DFFE_PN1P_                    3
     $_DFF_PN0_                      1
     $_NAND_                         7
     $_NOT_                          3
     $_ORNOT_                       10
     $_OR_                          22


```

## yosys log（錯誤/警告）
```
ABC: Warning: The network is combinational (run "fraig" or "fraig_sweep").
```
