# CoreMark for XiangShan's DiffTest simulator — the program CON-IPC-001 measures.
#
# This is the firmware half of the port: the benchmark whose timed region
# produced 239,295 cycles over 333,603 instructions at MinimalConfig
# (designs/xiangshan/ndf/40-constraints/constraints.md). It is adapted from the
# repository that ran that campaign, and the adaptation is a NARROWING — that
# tree builds three boards from one Makefile and only one of them is a board
# this design has, so the other two are gone rather than left to fail at link
# time on a board directory that is not here.
#
# ONE board, and it is not one of anybody's SoCs: `emu`, the Verilator model
# DiffTest builds from an elaboration of this design (SOC-SIM-001). rv64gc,
# RAM-resident at 0x8000_0000, and it exits through XiangShan's own trap
# instruction rather than an EXIT CSR. The console is XiangShan's SimMMIO
# UARTLite at 0x4060_0000 (SOC-UART-001), addressed directly by the port under
# -DCVA6ARA_BOARD_XIANGSHAN=1 — that define is the upstream port's own spelling
# and is kept rather than renamed, because renaming it would fork port/ from the
# tree it came from for no gain.
#
# WHAT THIS BUILDS IS NOT WHAT RAN. `emu` does not exist here — building it
# needs the Chisel toolchain Q-003 records as absent — so this stage compiles
# the program and stops. scripts/fw.sh says the same thing in general terms: a
# program that has been compiled has been checked for exactly one thing.
#
#   make                       # coremark.elf, into the design's build root
#   make bin                   # the raw image `emu -i` wants
#   make dump                  # disassembly beside it
#   make ITERATIONS=2          # upstream's own smoke image uses 2
#   make EXTRA_CFLAGS='-DCVA6ARA_COUNT_INSTRET=1'   # the instret/IPC line
#
# The last one is how CON-WINDOW-001's window is produced: two rdcycle/rdinstret
# pairs INSIDE the timed region, so the measurement covers the same interval as
# the cores it is compared against. It costs 952 cycles and CON-IPC-001 states
# the figure measured WITH it, which is why the flag is documented here rather
# than left to be rediscovered.

CROSS   ?= riscv-none-elf-
CC      := $(CROSS)gcc
OBJDUMP := $(CROSS)objdump
OBJCOPY := $(CROSS)objcopy

# rv64gc, and the -march is load-bearing rather than a default: CON-SAME-001
# requires the compared cores to run the same instructions, and the campaign
# established that by compiling this benchmark to byte-identical objects across
# boards. A different -march here breaks that precondition silently.
MARCH   ?= rv64gc
MABI    ?= lp64d
ITERATIONS ?= 1

DESIGN  := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))../..)
BUILD   := $(DESIGN)/build
OUT     := $(BUILD)/fw/coremark
TARGET  := $(OUT)/coremark

CM_DIR   := coremark
PORT_DIR := port
HW_BOARD := boards/xiangshan

CM_CFLAGS := -DITERATIONS=$(ITERATIONS) -DPERFORMANCE_RUN=1
EXTRA_CFLAGS ?=

# -fno-tree-vectorize keeps CoreMark scalar. This design HAS a vector unit
# (ISA-VLEN-001), and letting the compiler reach for it would change the
# instruction stream — which is the one thing CON-SAME-001 forbids.
COMMON_CFLAGS := -march=$(MARCH) -mabi=$(MABI) -mcmodel=medany -O2 \
                 -fno-tree-vectorize -fno-math-errno -ffreestanding \
                 -fno-common -ffunction-sections -fdata-sections \
                 -Wall -Wextra \
                 -I$(CM_DIR) -I$(PORT_DIR) \
                 -DCVA6ARA_BOARD_XIANGSHAN=1 \
                 $(CM_CFLAGS) $(EXTRA_CFLAGS)

FLAGS_STR := "-march=$(MARCH) -mabi=$(MABI) -O2 -fno-tree-vectorize $(EXTRA_CFLAGS)"
CFLAGS    := $(COMMON_CFLAGS) -DFLAGS_STR='$(FLAGS_STR)'

ASFLAGS := -march=$(MARCH) -mabi=$(MABI)
LINK_LD := $(HW_BOARD)/link.ld
LDFLAGS := -march=$(MARCH) -mabi=$(MABI) -mcmodel=medany \
           -nostdlib -nostartfiles -Wl,--gc-sections -T $(LINK_LD)
LDLIBS  := -lgcc

CM_SRCS   := core_main core_list_join core_matrix core_state core_util
PORT_SRCS := core_portme ee_printf cvt
OBJS      := $(addprefix $(OUT)/cm_,$(addsuffix .o,$(CM_SRCS))) \
             $(addprefix $(OUT)/port_,$(addsuffix .o,$(PORT_SRCS))) \
             $(OUT)/start.o

.PHONY: all bin dump clean toolchain-check
all: $(TARGET).elf

$(TARGET).elf: $(OBJS) $(LINK_LD) | toolchain-check
	@mkdir -p $(OUT)
	$(CC) $(LDFLAGS) $(OBJS) $(LDLIBS) -o $@
	@echo "built $@  ($(MARCH)/$(MABI), ITERATIONS=$(ITERATIONS))"

$(OUT)/cm_%.o: $(CM_DIR)/%.c | toolchain-check
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) -c $< -o $@

$(OUT)/port_%.o: $(PORT_DIR)/%.c | toolchain-check
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) -c $< -o $@

$(OUT)/start.o: $(HW_BOARD)/start.S | toolchain-check
	@mkdir -p $(OUT)
	$(CC) $(ASFLAGS) -c $< -o $@

# The raw image, which is how `emu -i` loads a program: byte 0 lands at
# 0x8000_0000. Its sha256 is part of the measurement record.
bin: $(TARGET).bin
$(TARGET).bin: $(TARGET).elf
	$(OBJCOPY) -O binary $< $@
	@echo "wrote $@  ($$(stat -c%s $@) bytes, sha256 $$(sha256sum $@ | cut -c1-16)…)"

dump: $(TARGET).elf $(TARGET).bin
	$(OBJDUMP) -d $< > $(TARGET).dis
	@echo "wrote $(TARGET).dis"

toolchain-check:
	@command -v $(CC) >/dev/null 2>&1 || { \
	  echo "ERROR: '$(CC)' not found on PATH."; \
	  echo "       A RISC-V GCC is a host prerequisite; set CROSS= for another."; \
	  exit 1; }

clean:
	rm -rf $(OUT)
