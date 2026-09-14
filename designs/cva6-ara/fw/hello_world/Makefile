# CVA6-Ara — hello_world build.
#
# Builds a bare-metal ELF that exercises CVA6 + Ara. Two boards:
#
#   BOARD=cva6ara   (default here) — the native cva6ara_soc (CVA6 + Ara) with our
#                              own UART/memory map, which is the design this
#                              tree describes. The only board adopted into this
#                              repository; the SoC workspace carries ara_soc and boom too,
#                              for SoCs no clause here describes.
#   BOARD=boom               — the BOOM SoC variant (cva6ara_soc_boom): rv64gc,
#                              NO vector (the kernel runs scalar), program resident
#                              in RAM @0x80000000 (BOOM boots from its internal
#                              bootrom). Run via `make sim-cva6ara-boom` (#28).
#
# Requires a RISC-V GCC with the V extension (rv64gcv) for the vector boards;
# the default CROSS matches the toolchain installed by tools/install-user-deps.sh.
#
#   make                     # ara_soc
#   make BOARD=cva6ara
#   make BOARD=boom          # rv64gc, no V
#   make NR_LANES=8          # ara_soc: match the SoC config's section alignment
#   make dump                # disassembly + raw binary

CROSS   ?= riscv-none-elf-
CC      := $(CROSS)gcc
OBJDUMP := $(CROSS)objdump
OBJCOPY := $(CROSS)objcopy

BOARD   ?= cva6ara
# BOOM is rv64gc (no vector unit, TODO #28); the Ara boards are rv64gcv. Set the
# default before COMMON_CFLAGS expands it (:=), still overridable on the cmdline.
ifeq ($(BOARD),boom)
  MARCH ?= rv64gc
else
  MARCH ?= rv64gcv
endif
MABI    ?= lp64d

# Generated headers come from the spec flow, and built objects go to the design's
# build root -- `designs/cva6-ara/build/`. The SoC workspace commits the .elf beside the
# source; here nothing generated is committed, so every output below is under
# $(OUT) and `hw/tools/gen-soc.sh` is what must have run first.
DESIGN  := $(abspath ../..)
BUILD   := $(DESIGN)/build
SWINC   := $(BUILD)/soc/sw
OUT     := $(BUILD)/fw/hello_world
TARGET  := $(OUT)/hello_world

# -fno-tree-vectorize: only the explicit RVV intrinsics in main.c may emit
# vector code. With auto-vectorization, GCC turns the scalar result-check loop
# into masked vector code too — defeating the scalar-reference check and (on
# the vendored Ara SoC model) deadlocking Ara at the vle32 after the kernel's
# vse32. The demo's contract is: CVA6 scalar everywhere, Ara only in the kernel.
## -fno-math-errno: let __builtin_sqrtf lower to a bare `fsqrt.s` (and the vector
## fsqrt) instead of a guarded libm `sqrtf` call — we link -nostdlib, so the call
## would be an undefined reference. Inputs are non-negative, so dropping the
## errno path is harmless.
COMMON_CFLAGS := -march=$(MARCH) -mabi=$(MABI) -mcmodel=medany -O2 \
                 -fno-tree-vectorize -fno-math-errno \
                 -fno-common -ffunction-sections -fdata-sections \
                 -Wall -Wextra -I.

# --- per-board configuration ------------------------------------------------
ifeq ($(BOARD),ara_soc)
  ARA_COMMON := $(REPO)/hw/vendor/ara/apps/common
  # Section alignment in Ara's linker script depends on the lane count
  # (AxiWideBeWidth = 4 * NrLanes). Keep NR_LANES in sync with the SoC config.
  NR_LANES   ?= 4
  ALIGNMENT  := $(shell echo $$(( 4 * $(NR_LANES) )))
  LINK_LD    := link.ara_soc.ld
  CFLAGS     := $(COMMON_CFLAGS) -I$(ARA_COMMON)
  ASFLAGS    := -march=$(MARCH) -mabi=$(MABI) -I$(ARA_COMMON)
  LDFLAGS    := -march=$(MARCH) -mabi=$(MABI) -mcmodel=medany \
                -nostartfiles -static -Wl,--gc-sections -T $(LINK_LD)
  LDLIBS     := -lm -lgcc
  OBJS       := main.o board_io.o crt0.o
else ifeq ($(BOARD),cva6ara)
  BDIR       := boards/cva6ara
  LINK_LD    := $(BDIR)/link.ld
  CFLAGS     := $(COMMON_CFLAGS) -I$(SWINC) -ffreestanding
  ASFLAGS    := -march=$(MARCH) -mabi=$(MABI)
  LDFLAGS    := -march=$(MARCH) -mabi=$(MABI) -mcmodel=medany \
                -nostdlib -nostartfiles -Wl,--gc-sections -T $(LINK_LD)
  LDLIBS     :=
  OBJS       := $(OUT)/main.o $(OUT)/board_io.o $(OUT)/start.o
else ifeq ($(BOARD),boom)
  # BOOM SoC variant (cva6ara_soc_boom): rv64gc, no vector; program resident in
  # RAM @0x80000000 (BOOM's bootrom jumps there at reset). Same uncore/UART as
  # the cva6ara board, so it reuses the SoC include tree (baseline_boom map).
  BDIR       := boards/boom
  LINK_LD    := $(BDIR)/link.ld
  CFLAGS     := $(COMMON_CFLAGS) -I$(REPO)/sw/include -ffreestanding
  ASFLAGS    := -march=$(MARCH) -mabi=$(MABI)
  LDFLAGS    := -march=$(MARCH) -mabi=$(MABI) -mcmodel=medany \
                -nostdlib -nostartfiles -Wl,--gc-sections -T $(LINK_LD)
  LDLIBS     :=
  OBJS       := main.o board_io.o start.o
else
  $(error unknown BOARD '$(BOARD)' — use ara_soc, cva6ara, or boom)
endif

.PHONY: all dump clean toolchain-check
all: $(TARGET).elf

$(TARGET).elf: $(OBJS) $(LINK_LD) | toolchain-check headers
	$(CC) $(LDFLAGS) $(OBJS) $(LDLIBS) -o $@
	@echo "built $@  (BOARD=$(BOARD), $(MARCH)/$(MABI))"

$(OUT)/main.o: main.c | toolchain-check headers
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) -c $< -o $@

# The board I/O is written against the SoC's own register offsets and memory map,
# and both of those are GENERATED from hw/spec/. Saying so here turns a confusing
# "uart.h: No such file" into the one instruction that fixes it.
.PHONY: headers
headers:
	@test -f $(SWINC)/uart.h && test -f $(SWINC)/variants/baseline_cva6/memory_map.h || { \
	  echo "ERROR: generated SoC headers missing under $(SWINC)."; \
	  echo "       Run: designs/cva6-ara/hw/tools/gen-soc.sh"; \
	  exit 1; }

# --- board I/O + startup ----------------------------------------------------
ifeq ($(BOARD),ara_soc)
board_io.o: boards/ara_soc/io.c | toolchain-check
	$(CC) $(CFLAGS) -c $< -o $@
crt0.o: $(ARA_COMMON)/crt0.S | toolchain-check
	$(CC) $(ASFLAGS) -c $< -o $@
# Ara's linker script is a template; substitute the lane-dependent alignment.
$(LINK_LD): $(ARA_COMMON)/arch.link.ld
	sed 's/ALIGNMENT/$(ALIGNMENT)/g' $< > $@
else
# cva6ara and boom both use $(BDIR)/{io.c,start.S} (BDIR set per board above).
$(OUT)/board_io.o: $(BDIR)/io.c | toolchain-check headers
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) -c $< -o $@
$(OUT)/start.o: $(BDIR)/start.S | toolchain-check
	@mkdir -p $(OUT)
	$(CC) $(ASFLAGS) -c $< -o $@
endif

# Human-readable disassembly + raw binary.
dump: $(TARGET).elf
	$(OBJDUMP) -d $< > $(TARGET).dis
	$(OBJCOPY) -O binary $< $(TARGET).bin
	@echo "wrote $(TARGET).dis and $(TARGET).bin"

toolchain-check:
	@command -v $(CC) >/dev/null 2>&1 || { \
	  echo "ERROR: '$(CC)' not found on PATH."; \
	  echo "       It is a host prerequisite, like verilator and bender: install a"; \
	  echo "       RISC-V GCC with the V extension (rv64gcv), or set CROSS."; \
	  exit 1; }

clean:
	rm -rf $(OUT)
