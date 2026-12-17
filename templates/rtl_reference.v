// 參考實作（mock 模式與 LLM 失敗時的對照）；非同步低有效 reset，單 clock
module sar_ctrl (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       start,   // 1-cycle pulse 開始轉換
    input  wire       cmp,     // 1: Vin >= Vdac
    output reg  [7:0] dac,     // 送給 CDAC 的試探碼
    output reg  [7:0] result,  // 轉換結果（done=1 時有效）
    output reg        busy,
    output reg        done     // 1-cycle pulse
);
    localparam IDLE = 2'd0, SETTLE = 2'd1, DECIDE = 2'd2;
    reg [1:0] st;
    reg [2:0] bitn;
    wire [7:0] mask = 8'h01 << bitn;
    wire [7:0] nd   = cmp ? dac : (dac & ~mask);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            st <= IDLE; bitn <= 3'd7; dac <= 8'h00; result <= 8'h00; busy <= 1'b0; done <= 1'b0;
        end else begin
            done <= 1'b0;
            case (st)
                IDLE: if (start) begin
                    dac <= 8'h80; bitn <= 3'd7; busy <= 1'b1; st <= SETTLE;
                end
                SETTLE: st <= DECIDE;
                DECIDE: begin
                    if (bitn == 3'd0) begin
                        result <= nd; dac <= nd; busy <= 1'b0; done <= 1'b1; st <= IDLE;
                    end else begin
                        dac <= nd | (8'h01 << (bitn - 3'd1));
                        bitn <= bitn - 3'd1; st <= SETTLE;
                    end
                end
                default: st <= IDLE;
            endcase
        end
    end
endmodule
