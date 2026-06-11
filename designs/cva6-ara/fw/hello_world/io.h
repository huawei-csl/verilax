// CVA6-Ara — hello_world board I/O interface.
//
// The demo (main.c) and the Ara kernel are board-independent; each board under
// boards/<name>/ implements these two primitives plus its own boot/linker glue.

#ifndef CVA6ARA_HELLO_IO_H_
#define CVA6ARA_HELLO_IO_H_

#include <stdint.h>

void io_puts(const char *s);   // write a NUL-terminated string
void io_putd(int32_t v);       // write a signed integer in decimal

#endif  // CVA6ARA_HELLO_IO_H_
