// Runs the Mii conversion on a PC: test_mii_parts <ShapeMid.dat> <NXTextureMidSRGB.dat> <out>
#include <stdio.h>
#include <stdlib.h>

#include "mii_parts.h"

static uint8_t* read_all(const char* path, size_t* size) {
  FILE* f = fopen(path, "rb");
  if (!f) return NULL;
  fseek(f, 0, SEEK_END);
  *size = (size_t)ftell(f);
  rewind(f);
  uint8_t* p = malloc(*size);
  if (p && fread(p, 1, *size, f) != *size) p = NULL;
  fclose(f);
  return p;
}

int main(int argc, char** argv) {
  size_t a = 0, b = 0, n = 0;
  uint8_t* shape = argc == 4 ? read_all(argv[1], &a) : NULL;
  uint8_t* texture = argc == 4 ? read_all(argv[2], &b) : NULL;
  uint8_t* out = shape && texture ? mii_parts_make(shape, a, texture, b, &n) : NULL;
  if (!out) return puts("failed"), 1;
  FILE* f = fopen(argv[3], "wb");
  if (!f || fwrite(out, 1, n, f) != n || fclose(f)) return puts("cannot write"), 1;
  printf("%zu bytes\n", n);
  return 0;
}
