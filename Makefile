IVERILOG ?= iverilog
VVP ?= vvp
PYTHON ?= python3
BUILD_DIR ?= build

.PHONY: all test test-coprocessor test-parallel-scan test-blockchain clean

all: test

test: test-coprocessor test-parallel-scan test-blockchain

test-coprocessor: $(BUILD_DIR)
	$(IVERILOG) -g2012 -Wall -s tb_bav9_coproc -o $(BUILD_DIR)/tb_bav9_coproc rtl/bav9_coproc.sv tb/tb_bav9_coproc.v
	$(VVP) $(BUILD_DIR)/tb_bav9_coproc

test-parallel-scan: $(BUILD_DIR)
	$(IVERILOG) -g2012 -Wall -s tb_bav9_parallel_scan -o $(BUILD_DIR)/tb_bav9_parallel_scan rtl/bav9_parallel_scan.sv tb/tb_bav9_parallel_scan.sv
	$(VVP) $(BUILD_DIR)/tb_bav9_parallel_scan

test-blockchain:
	$(PYTHON) -m unittest discover -s tests -v

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

clean:
	rm -rf $(BUILD_DIR) *.vcd
