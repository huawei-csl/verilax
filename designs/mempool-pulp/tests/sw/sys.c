// The evaluation system of D-0013: every core arrived through the boot ROM
// (its jump register is main's second argument, crt0.S), the ROM holds the
// two instructions D-0022 gives it, and the RO-cache region registers reset
// off and read back what was written (SYS-BOOT-001, SYS-CTRL-001).
#include "runtime.h"
DEFINE_BARRIER
L1 volatile uint32_t not_booted;

int main(uint32_t id, uint32_t boot_t0) {
  if (boot_t0 != 0x80000000u) __atomic_fetch_add(&not_booted, 1, __ATOMIC_RELAXED);
  barrier();
  if (id != 0) return 0;
  int err = 0;
  if (not_booted != 0) err |= 1;
  if (BOOT_ROM[0] != 0x800002B7u || BOOT_ROM[1] != 0x00028067u) err |= 2;
  for (uint32_t i = 0; i < 4; i++)
    if (*CTRL_ROC_START(i) != 0 || *CTRL_ROC_END(i) != 0) err |= 4;
  for (uint32_t i = 0; i < 4; i++) {
    *CTRL_ROC_START(i) = 0x80000000u + 0x1000u * i;
    *CTRL_ROC_END(i)   = 0x80000800u + 0x1000u * i;
  }
  for (uint32_t i = 0; i < 4; i++)
    if (*CTRL_ROC_START(i) != 0x80000000u + 0x1000u * i ||
        *CTRL_ROC_END(i) != 0x80000800u + 0x1000u * i) err |= 8;
  *CTRL_ROC_FLUSH = 1;
  puts_("sys "); putu(err); puts_(err ? " FAIL\n" : " ok\n");
  return err;
}
