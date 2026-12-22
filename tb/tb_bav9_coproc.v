`timescale 1ns/1ps
module tb_bav9_coproc;
    reg clk = 1'b0; always #5 clk = ~clk;
    reg rst, start;
    reg [3:0] cmd;
    reg [319:0] digit_bcd;
    reg [31:0] step_index;
    wire busy, done, error;
    wire [3:0] error_code;
    wire [63:0] result;
    wire [32:0] result_mod;
    wire [319:0] identifier_bcd;
    wire [265:0] identifier_value;
    wire [80*64-1:0] quadrant_weights;
    wire [20*64-1:0] track_weights;
    wire [15:0] angle_ddeg;
    wire [7:0] quadrant;
    wire [5:0] track;
    wire [6:0] sector;
    wire [9:0] digit_sum;
    wire partition_ok, invariant9_ok;

    bav9_coproc dut (
        .clk(clk), .rst(rst), .start(start), .cmd(cmd),
        .digit_bcd(digit_bcd), .step_index(step_index),
        .busy(busy), .done(done), .error(error), .error_code(error_code),
        .result(result), .result_mod(result_mod), .angle_ddeg(angle_ddeg),
        .identifier_bcd(identifier_bcd), .identifier_value(identifier_value),
        .quadrant_weights(quadrant_weights),
        .track_weights(track_weights),
        .quadrant(quadrant), .track(track), .sector(sector),
        .digit_sum(digit_sum), .partition_ok(partition_ok),
        .invariant9_ok(invariant9_ok)
    );

    integer failures = 0;
    integer d;
    integer idx;
    reg groups_ordered;
    reg [8*80-1:0] n_str;   // ordem n do secp256k1, 78 digitos + 2 zeros = 80

    task automatic check(input cond, input [8*72-1:0] name);
        begin
            if (cond === 1'b1) $display("[PASS] %0s", name);
            else begin $display("[FAIL] %0s", name); failures = failures + 1; end
        end
    endtask

    task automatic run(input [3:0] c);
        begin
            @(negedge clk); cmd = c; start = 1'b1;
            @(negedge clk); start = 1'b0;
            while ((done !== 1'b1) && (error !== 1'b1)) @(negedge clk);
        end
    endtask

    task automatic load_n;
        begin
            for (d = 0; d < 80; d = d + 1)
                digit_bcd[(79-d)*4 +: 4] = n_str[8*(79-d) +: 8] - 8'h30;
        end
    endtask

    initial begin
        n_str = "00115792089237316195423570985008687907852837564279074904382605163141518161494337";
        rst = 1'b1; start = 1'b0; cmd = 4'h0; digit_bcd = 320'd0; step_index = 32'd0;
        repeat (4) @(negedge clk); rst = 1'b0; @(negedge clk);

        run(4'h1);  // KERNEL_FREE
        $display("KERNEL_FREE: result=%0d mod=%0d", result, result_mod);
        check(done===1'b1 && error===1'b0,        "KF done sem erro");
        check(result===64'd7200000000,            "KF total=7200000000");
        check(result_mod===33'd0,                 "KF grupo=0");
        check(partition_ok===1'b1,                "KF particao");
        check(invariant9_ok===1'b1,               "KF invariante 9");
        check(quadrant_weights[0 +: 64]===64'd90000000, "Q1 kernel constante");
        check(track_weights[0 +: 64]===64'd360000000, "Rodilho 1 kernel constante");

        run(4'h2);  // KERNEL_MOD
        check(result_mod===33'd0,                 "KM grupo fecha em 0");
        check(result===64'd7200000000,            "KM livre=7200000000");

        run(4'h3);  // RAMP_FREE
        $display("RAMP_FREE: result=%0d", result);
        check(result===64'd2883600000000,         "RAMP total=2883600000000");
        check(partition_ok===1'b1,                "RAMP particao");
        check(quadrant_weights[0 +: 64]===64'd495000000, "Q1 soma dos 10 pesos");
        check(quadrant_weights[79*64 +: 64]===64'd71595000000, "Q80 soma dos 10 pesos");
        check(track_weights[0 +: 64]===64'd7380000000, "Rodilho 1 soma de 40 pesos");
        check(track_weights[19*64 +: 64]===64'd280980000000, "Rodilho 20 soma de 40 pesos");
        check(track_weights[0 +: 64]!==track_weights[19*64 +: 64], "Subtotais dos rodilhos distintos");
        groups_ordered = 1'b1;
        for (idx = 0; idx < 19; idx = idx + 1)
            if (track_weights[idx*64 +: 64] >= track_weights[(idx+1)*64 +: 64])
                groups_ordered = 1'b0;
        check(groups_ordered, "Todos os subtotais dos rodilhos sao distintos");
        groups_ordered = 1'b1;
        for (idx = 0; idx < 79; idx = idx + 1)
            if (quadrant_weights[idx*64 +: 64] >= quadrant_weights[(idx+1)*64 +: 64])
                groups_ordered = 1'b0;
        check(groups_ordered, "Todos os subtotais dos quadrantes sao distintos");

        digit_bcd = {80{4'h9}}; run(4'h4);        // DIGIT_A todos 9
        check(digit_sum===10'd720,                "A9 S=720");
        check(result===64'd7200000000,            "A9 peso=7200000000");
        check(result_mod===33'd0,                 "A9 grupo=0");
        check(identifier_value===266'h35f9dea3e1f6bdfef70cdd17b25efa418ca63a22764cec0ffffffffffffffffffff,
              "A9 identificador decimal exato");
        check(track_weights[0 +: 64]===64'd7380000000, "subtotais mantidos apos conversao");

        digit_bcd = 320'd0; run(4'h4);            // DIGIT_A todos 0
        check(result===64'd720000000,             "A0 peso=720000000");
        check(identifier_value===266'd0,           "A0 identificador zero");

        load_n; run(4'h4);                        // DIGIT_A n
        $display("n regra A: S=%0d peso=%0d", digit_sum, result);
        check(digit_sum===10'd349,                "n S=349");
        check(result===64'd3861000000,            "n A peso=3861000000");
        check(identifier_bcd===digit_bcd,         "identificador BCD preserva os 80 digitos");
        check(identifier_value[255:0]===256'hfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141
              && identifier_value[265:256]===10'd0, "identificador binario sem colisao");

        run(4'h5);                                // DIGIT_B n
        check(result===64'd3141000000,            "n B peso=3141000000");

        digit_bcd = 320'd0; digit_bcd[3:0] = 4'hA; run(4'h4);
        check(error===1'b1 && error_code===4'h2,  "digito invalido");

        step_index=32'd1;   run(4'h6);
        check(angle_ddeg===16'd9 && quadrant===8'd1 && track===6'd1 && sector===7'd1, "k=1");
        step_index=32'd400; run(4'h6);
        check(angle_ddeg===16'd3600 && quadrant===8'd40 && track===6'd10 && sector===7'd40, "k=400");
        step_index=32'd800; run(4'h6);
        check(angle_ddeg===16'd0 && quadrant===8'd80 && track===6'd20 && sector===7'd40, "k=800");
        step_index=32'd801; run(4'h6);
        check(angle_ddeg===16'd9 && quadrant===8'd1, "k=801 rodopia");
        step_index=32'd0;   run(4'h6);
        check(error===1'b1 && error_code===4'h5,  "k=0 fora de faixa");

        run(4'h7);                                // SELFCHECK
        check(done===1'b1 && error===1'b0 && partition_ok===1'b1 && invariant9_ok===1'b1, "SELFCHECK");

        run(4'h0);                                // comando invalido
        check(error===1'b1 && error_code===4'h1,  "comando invalido");

        if (failures == 0) $display("TODOS OS TESTES PASSARAM");
        else               $display("FALHAS: %0d", failures);
        $finish;
    end

    initial begin #500000; $display("TIMEOUT GLOBAL"); $finish; end
endmodule
