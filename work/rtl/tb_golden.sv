// 黃金 testbench（人工撰寫，不由 LLM 產生）：全 256 碼 + 連續轉換 + 中途 reset；以行為式比較器模型驅動 cmp。
`timescale 1ns/1ps
module tb;
    reg clk = 0, rst_n = 0, start = 0;
    reg [7:0] vin_code;
    wire [7:0] dac, result;
    wire busy, done;
    wire cmp = (vin_code >= dac);
    integer i, errors = 0, lat = 0, maxlat = 0, tested = 0;

    sar_ctrl dut (.clk(clk), .rst_n(rst_n), .start(start), .cmp(cmp), .dac(dac), .result(result), .busy(busy), .done(done));
    always #5 clk = ~clk;

    task convert(input [7:0] v);
        begin
            vin_code = v; lat = 0;
            @(negedge clk); start = 1; @(negedge clk); start = 0;
            while (!done && lat < 64) begin @(negedge clk); lat = lat + 1; end
            if (!done) begin errors = errors + 1; $display("TIMEOUT vin=%0d", v); end
            else if (result !== v) begin errors = errors + 1; $display("MISMATCH vin=%0d result=%0d", v, result); end
            if (lat + 1 > maxlat) maxlat = lat + 1;
            tested = tested + 1;
            @(negedge clk);
        end
    endtask

    initial begin
        vin_code = 0;
        repeat (3) @(negedge clk);
        rst_n = 1;
        for (i = 0; i < 256; i = i + 1) convert(i[7:0]);
        // 中途 reset 後應回到 IDLE 並可再轉換
        vin_code = 8'd77; @(negedge clk); start = 1; @(negedge clk); start = 0; repeat (4) @(negedge clk);
        rst_n = 0; @(negedge clk); rst_n = 1; @(negedge clk);
        if (busy !== 1'b0) begin errors = errors + 1; $display("busy not cleared by reset"); end
        convert(8'd200);
        $display("RESULT codes_tested = %0d", tested);
        $display("RESULT mismatches = %0d", errors);
        $display("RESULT latency_cycles = %0d", maxlat);
        $finish;
    end
endmodule
