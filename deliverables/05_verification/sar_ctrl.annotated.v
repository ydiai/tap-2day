//      // verilator_coverage annotation
        // 參考實作（mock 模式與 LLM 失敗時的對照）；非同步低有效 reset，單 clock
        module sar_ctrl (
 009788     input  wire       clk,
 000003     input  wire       rst_n,
 000516     input  wire       start,   // 1-cycle pulse 開始轉換
 001161     input  wire       cmp,     // 1: Vin >= Vdac
 000259     output reg  [7:0] dac,     // 送給 CDAC 的試探碼
 000003     output reg  [7:0] result,  // 轉換結果（done=1 時有效）
 000516     output reg        busy,
 000514     output reg        done     // 1-cycle pulse
        );
            localparam IDLE = 2'd0, SETTLE = 2'd1, DECIDE = 2'd2;
 004116     reg [1:0] st;
 000514     reg [2:0] bitn;
 000514     wire [7:0] mask = 8'h01 << bitn;
 000003     wire [7:0] nd   = cmp ? dac : (dac & ~mask);
        
 004895     always @(posedge clk or negedge rst_n) begin
 000005         if (!rst_n) begin
 000005             st <= IDLE; bitn <= 3'd7; dac <= 8'h00; result <= 8'h00; busy <= 1'b0; done <= 1'b0;
 004890         end else begin
 004890             done <= 1'b0;
 004890             case (st)
 000258                 IDLE: if (start) begin
 000258                     dac <= 8'h80; bitn <= 3'd7; busy <= 1'b1; st <= SETTLE;
                        end
 002058                 SETTLE: st <= DECIDE;
 002058                 DECIDE: begin
 000257                     if (bitn == 3'd0) begin
 000257                         result <= nd; dac <= nd; busy <= 1'b0; done <= 1'b1; st <= IDLE;
 001801                     end else begin
 001801                         dac <= nd | (8'h01 << (bitn - 3'd1));
 001801                         bitn <= bitn - 3'd1; st <= SETTLE;
                            end
                        end
%000000                 default: st <= IDLE;
                    endcase
                end
            end
        endmodule
        
