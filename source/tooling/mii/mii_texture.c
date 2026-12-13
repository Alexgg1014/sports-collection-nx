// Reads the pictures in the console's Mii archive (block-linear BC4, BC5 and ASTC 4x4) into plain RGBA.
// Written from the public format descriptions: the Khronos data format specification and the Tegra X1 manual.
// No libnx in here, so the same code can be checked on a PC.
#include <stdlib.h>
#include <string.h>

#include "mii_parts.h"

// ---- ASTC 4x4, the LDR modes
typedef struct {
  uint8_t trits, quints, bits;
} Range;

static const Range kWeight[12] = {{0, 0, 1}, {1, 0, 0}, {0, 0, 2}, {0, 1, 0}, {1, 0, 1}, {0, 0, 3},
                                  {0, 1, 1}, {1, 0, 2}, {0, 0, 4}, {0, 1, 2}, {1, 0, 3}, {0, 0, 5}};
static const Range kColor[17] = {{0, 0, 8}, {1, 0, 6}, {0, 1, 5}, {0, 0, 7}, {1, 0, 5}, {0, 1, 4}, {0, 0, 6}, {1, 0, 4}, {0, 1, 3},
                                 {0, 0, 5}, {1, 0, 3}, {0, 1, 2}, {0, 0, 4}, {1, 0, 2}, {0, 1, 1}, {0, 0, 3}, {1, 0, 1}};

static uint32_t bits_at(const uint8_t* p, int at, int n) {
  uint32_t v = 0;
  for (int i = 0; i < n; i++)
    if (at + i < 128) v |= (uint32_t)(p[(at + i) >> 3] >> ((at + i) & 7) & 1) << i;
  return v;
}

static int range_bits(Range r, int n) {
  return n * r.bits + (r.trits ? (8 * n + 4) / 5 : 0) + (r.quints ? (7 * n + 2) / 3 : 0);
}

// Reads n values. Each is (trit or quint) << 8 | low bits.
static void read_sequence(const uint8_t* p, int at, Range r, int n, uint16_t* out) {
  static const uint8_t tritBits[5] = {2, 2, 1, 2, 1}, quintBits[3] = {3, 2, 2};
  const int group = r.trits ? 5 : r.quints ? 3 : 1;
  const int end = at + range_bits(r, n);
  for (int i = 0; i < n; i += group) {
    uint32_t low[5] = {0}, extra = 0, high[5] = {0};
    for (int k = 0, e = 0; k < group; k++) {
      // Bits past the end of the sequence count as zero.
      const int got = at + r.bits <= end ? r.bits : end > at ? end - at : 0;
      low[k] = bits_at(p, at, got);
      at += r.bits;
      const int want = r.trits ? tritBits[k] : r.quints ? quintBits[k] : 0;
      const int have = at + want <= end ? want : end > at ? end - at : 0;
      extra |= bits_at(p, at, have) << e;
      e += want;
      at += want;
    }
    if (r.trits) {
      const uint32_t t = extra;
      uint32_t c;
      if ((t >> 2 & 7) == 7) {
        c = (t >> 5 & 7) << 2 | (t & 3);
        high[4] = high[3] = 2;
      } else {
        c = t & 31;
        if ((t >> 5 & 3) == 3) {
          high[4] = 2;
          high[3] = t >> 7 & 1;
        } else {
          high[4] = t >> 7 & 1;
          high[3] = t >> 5 & 3;
        }
      }
      if ((c & 3) == 3) {
        high[2] = 2;
        high[1] = c >> 4 & 1;
        high[0] = (c >> 3 & 1) << 1 | ((c >> 2 & 1) & ~(c >> 3 & 1));
      } else if ((c >> 2 & 3) == 3) {
        high[2] = high[1] = 2;
        high[0] = c & 3;
      } else {
        high[2] = c >> 4 & 1;
        high[1] = c >> 2 & 3;
        high[0] = (c >> 1 & 1) << 1 | ((c & 1) & ~(c >> 1 & 1));
      }
    } else if (r.quints) {
      const uint32_t q = extra;
      if ((q >> 1 & 3) == 3 && (q >> 5 & 3) == 0) {
        const uint32_t b = q & 1;
        high[2] = b << 2 | ((q >> 4 & 1) & ~b) << 1 | ((q >> 3 & 1) & ~b);
        high[1] = high[0] = 4;
      } else {
        uint32_t c;
        if ((q >> 1 & 3) == 3) {
          high[2] = 4;
          c = (q >> 3 & 3) << 3 | (~(q >> 5) & 3) << 1 | (q & 1);
        } else {
          high[2] = q >> 5 & 3;
          c = q & 31;
        }
        if ((c & 7) == 5) {
          high[1] = 4;
          high[0] = c >> 3 & 3;
        } else {
          high[1] = c >> 3 & 3;
          high[0] = c & 7;
        }
      }
    }
    for (int k = 0; k < group && i + k < n; k++) out[i + k] = (uint16_t)(high[k] << 8 | low[k]);
  }
}

static int repeat(uint32_t v, int from, int to) {
  uint32_t r = 0;
  for (int at = to - from; at > -from; at -= from) r |= at >= 0 ? v << at : v >> -at;
  return (int)(r & ((1u << to) - 1));
}

static int color_value(uint16_t v, Range r) {
  const uint32_t m = v & 255, d = v >> 8;
  if (!r.trits && !r.quints) return repeat(m, r.bits, 8);
  static const uint8_t tritC[7] = {0, 204, 93, 44, 22, 11, 5}, quintC[6] = {0, 113, 54, 26, 13, 6};
  const uint32_t a = m & 1 ? 511 : 0, x = m >> 1;
  uint32_t b = 0;
  if (r.trits) switch (r.bits) {
      case 2: b = x << 8 | x << 4 | x << 2 | x << 1; break;
      case 3: b = x << 7 | x << 2 | x; break;
      case 4: b = x << 6 | x; break;
      case 5: b = x << 5 | x >> 2; break;
      case 6: b = x << 4 | x >> 4; break;
    }
  else switch (r.bits) {
      case 2: b = x << 8 | x << 3 | x << 2; break;
      case 3: b = x << 7 | x << 1 | x >> 1; break;
      case 4: b = x << 6 | x >> 1; break;
      case 5: b = x << 5 | x >> 3; break;
    }
  const uint32_t t = (d * (r.trits ? tritC : quintC)[r.bits] + b) ^ a;
  return (int)((a & 128) | t >> 2);
}

static int weight_value(uint16_t v, Range r) {
  const uint32_t m = v & 255, d = v >> 8;
  int w;
  if (!r.trits && !r.quints) w = repeat(m, r.bits, 6);
  else if (!r.bits) w = r.trits ? (int[]){0, 32, 63}[d] : (int[]){0, 16, 32, 47, 63}[d];
  else {
    const uint32_t a = m & 1 ? 127 : 0, x = m >> 1;
    uint32_t b = 0, c;
    if (r.trits) {
      c = (uint32_t[]){0, 50, 23, 11}[r.bits];
      b = r.bits == 2 ? x << 6 | x << 2 | x : r.bits == 3 ? x << 5 | x : 0;
    } else {
      c = (uint32_t[]){0, 28, 13}[r.bits];
      b = r.bits == 2 ? x << 6 | x << 1 : 0;
    }
    w = (int)((a & 32) | ((d * c + b) ^ a) >> 2);
  }
  return w > 32 ? w + 1 : w;
}

static int partition(uint32_t seed, int x, int y, int parts) {
  if (parts == 1) return 0;
  x <<= 1;
  y <<= 1;
  seed += (uint32_t)(parts - 1) * 1024;
  uint32_t p = seed;
  p ^= p >> 15; p -= p << 17; p += p << 7; p += p << 4; p ^= p >> 5;
  p += p << 16; p ^= p >> 7; p ^= p >> 3; p ^= p << 6; p ^= p >> 17;
  uint32_t s[8];
  const int one = seed & 1 ? (seed & 2 ? 4 : 5) : parts == 3 ? 6 : 5;
  const int two = seed & 1 ? (parts == 3 ? 6 : 5) : seed & 2 ? 4 : 5;
  for (int i = 0; i < 8; i++) {
    s[i] = p >> (i * 4) & 15;
    s[i] = s[i] * s[i] >> (i & 1 ? two : one);
  }
  const uint32_t ux = (uint32_t)x, uy = (uint32_t)y;
  const uint32_t a = (s[0] * ux + s[1] * uy + (p >> 14)) & 63, b = (s[2] * ux + s[3] * uy + (p >> 10)) & 63;
  const uint32_t c = parts < 3 ? 0 : (s[4] * ux + s[5] * uy + (p >> 6)) & 63, d = parts < 4 ? 0 : (s[6] * ux + s[7] * uy + (p >> 2)) & 63;
  if (a >= b && a >= c && a >= d) return 0;
  if (b >= c && b >= d) return 1;
  return c >= d ? 2 : 3;
}

static int clamp(int v) { return v < 0 ? 0 : v > 255 ? 255 : v; }

static void delta(int* a, int* b) {
  *b = *b >> 1 | (*a & 128);
  *a = *a >> 1 & 63;
  if (*a & 32) *a -= 64;
}

static void contract(int* e) {
  e[0] = (e[0] + e[2]) >> 1;
  e[1] = (e[1] + e[2]) >> 1;
}

static int endpoints(int mode, int* v, int lo[4], int hi[4]) {
  lo[3] = hi[3] = 255;
  switch (mode) {
    case 0: case 4:
      for (int i = 0; i < 3; i++) { lo[i] = v[0]; hi[i] = v[1]; }
      if (mode == 4) { lo[3] = v[2]; hi[3] = v[3]; }
      return 1;
    case 1: {
      const int l = v[0] >> 2 | (v[1] & 0xC0), h = clamp(l + (v[1] & 63));
      for (int i = 0; i < 3; i++) { lo[i] = l; hi[i] = h; }
      return 1;
    }
    case 5:
      delta(&v[1], &v[0]);
      delta(&v[3], &v[2]);
      for (int i = 0; i < 3; i++) { lo[i] = clamp(v[0]); hi[i] = clamp(v[0] + v[1]); }
      lo[3] = clamp(v[2]);
      hi[3] = clamp(v[2] + v[3]);
      return 1;
    case 6: case 10:
      for (int i = 0; i < 3; i++) { lo[i] = v[i] * v[3] >> 8; hi[i] = v[i]; }
      if (mode == 10) { lo[3] = v[4]; hi[3] = v[5]; }
      return 1;
    case 8: case 12: {
      const int swap = v[1] + v[3] + v[5] < v[0] + v[2] + v[4];
      for (int i = 0; i < 3; i++) { lo[i] = v[i * 2 + swap]; hi[i] = v[i * 2 + !swap]; }
      if (mode == 12) { lo[3] = v[6 + swap]; hi[3] = v[6 + !swap]; }
      if (swap) { contract(lo); contract(hi); }
      return 1;
    }
    case 9: case 13: {
      for (int i = 0; i < (mode == 13 ? 4 : 3); i++) delta(&v[i * 2 + 1], &v[i * 2]);
      const int swap = v[1] + v[3] + v[5] < 0;
      int* a = swap ? hi : lo;
      int* b = swap ? lo : hi;
      for (int i = 0; i < (mode == 13 ? 4 : 3); i++) { a[i] = v[i * 2]; b[i] = v[i * 2] + v[i * 2 + 1]; }
      if (swap) { contract(lo); contract(hi); }
      for (int i = 0; i < 4; i++) { lo[i] = clamp(lo[i]); hi[i] = clamp(hi[i]); }
      return 1;
    }
  }
  return 0;  // HDR: not used by these pictures
}

static int astc_block(const uint8_t* p, uint8_t out[16][4]) {
  const uint32_t mode = bits_at(p, 0, 11);
  memset(out, 0, 64);
  if ((mode & 0x1FF) == 0x1FC) {  // one colour
    for (int i = 0; i < 16; i++)
      for (int c = 0; c < 4; c++) out[i][c] = p[9 + c * 2];
    return 1;
  }
  int w, h, dual = mode >> 10 & 1, high = mode >> 9 & 1, r = mode >> 4 & 1;
  const int a = mode >> 5 & 3, b = mode >> 7 & 3;
  if (mode & 3) {
    r |= (mode & 3) << 1;
    switch (mode >> 2 & 3) {
      case 0: w = b + 4; h = a + 2; break;
      case 1: w = b + 8; h = a + 2; break;
      case 2: w = a + 2; h = b + 8; break;
      default:
        if (b & 2) { w = (b & 1) + 2; h = a + 2; }
        else { w = a + 2; h = (b & 1) + 6; }
    }
  } else {
    r |= (mode >> 2 & 3) << 1;
    switch (b) {
      case 0: w = 12; h = a + 2; break;
      case 1: w = a + 2; h = 12; break;
      case 2: w = a + 6; h = (mode >> 9 & 3) + 6; dual = high = 0; break;
      default:
        if (a > 1) return 0;
        w = a ? 10 : 6;
        h = a ? 6 : 10;
    }
  }
  if (r < 2 || w > 4 || h > 4) return 0;
  const Range wr = kWeight[high * 6 + r - 2];
  const int count = w * h * (dual + 1), weightBits = range_bits(wr, count);
  if (count > 64 || weightBits < 24 || weightBits > 96) return 0;

  const int parts = (int)bits_at(p, 11, 2) + 1;
  if (parts == 4 && dual) return 0;
  int modes[4], at, below = 128 - weightBits;
  uint32_t seed = 0;
  if (parts == 1) {
    modes[0] = (int)bits_at(p, 13, 4);
    at = 17;
  } else {
    seed = bits_at(p, 13, 10);
    uint32_t m = bits_at(p, 23, 6);
    at = 29;
    if ((m & 3) == 0) {
      for (int i = 0; i < parts; i++) modes[i] = (int)(m >> 2);
    } else {
      below -= 3 * parts - 4;
      m |= bits_at(p, below, 3 * parts - 4) << 6;
      for (int i = 0; i < parts; i++) modes[i] = (int)(((m & 3) - 1 + (m >> (2 + i) & 1)) << 2 | (m >> (2 + parts + 2 * i) & 3));
    }
  }
  int second = -1;
  if (dual) {
    below -= 2;
    second = (int)bits_at(p, below, 2);
  }
  int values = 0;
  for (int i = 0; i < parts; i++) values += ((modes[i] >> 2) + 1) * 2;
  if (values > 18) return 0;
  int range = 0;
  while (range < 17 && range_bits(kColor[range], values) > below - at) range++;
  if (range == 17) return 0;
  uint16_t raw[64];
  read_sequence(p, at, kColor[range], values, raw);
  int lo[4][4], hi[4][4];
  for (int i = 0, n = 0; i < parts; i++) {
    int v[8];
    const int k = ((modes[i] >> 2) + 1) * 2;
    for (int j = 0; j < k; j++) v[j] = color_value(raw[n + j], kColor[range]);
    n += k;
    if (!endpoints(modes[i], v, lo[i], hi[i])) return 0;
  }

  uint8_t back[16];  // the weights are stored from the other end
  for (int i = 0; i < 16; i++) {
    uint8_t v = p[15 - i];
    v = (uint8_t)((v & 0x0F) << 4 | v >> 4);
    v = (uint8_t)((v & 0x33) << 2 | (v >> 2 & 0x33));
    back[i] = (uint8_t)((v & 0x55) << 1 | (v >> 1 & 0x55));
  }
  read_sequence(back, 0, wr, count, raw);
  int grid[2][32] = {{0}};
  for (int i = 0; i < count; i++) grid[dual ? i & 1 : 0][dual ? i >> 1 : i] = weight_value(raw[i], wr);
  for (int y = 0; y < 4; y++)
    for (int x = 0; x < 4; x++) {
      const int gx = (342 * x * (w - 1) + 32) >> 6, gy = (342 * y * (h - 1) + 32) >> 6;
      const int fx = gx & 15, fy = gy & 15, q = (gx >> 4) + (gy >> 4) * w;
      const int w11 = (fx * fy + 8) >> 4, w10 = fy - w11, w01 = fx - w11, w00 = 16 - fx - fy + w11;
      int t[2] = {0, 0};
      for (int k = 0; k <= dual; k++)
        t[k] = (grid[k][q] * w00 + grid[k][q + 1] * w01 + grid[k][q + w] * w10 + grid[k][q + w + 1] * w11 + 8) >> 4;
      const int part = partition(seed, x, y, parts);
      for (int c = 0; c < 4; c++) {
        const int k = c == second ? t[1] : t[0];
        out[y * 4 + x][c] = (uint8_t)((lo[part][c] * 257 * (64 - k) + hi[part][c] * 257 * k + 32) >> 14);
      }
    }
  return 1;
}

// ---- BC4
static void bc4_block(const uint8_t* p, uint8_t out[16][4], int channel) {
  int v[8] = {p[0], p[1]};
  for (int i = 2; i < 8; i++)
    v[i] = v[0] > v[1] ? (v[0] * (8 - i) + v[1] * (i - 1) + 3) / 7 : i == 6 ? 0 : i == 7 ? 255 : (v[0] * (6 - i) + v[1] * (i - 1) + 2) / 5;
  for (int i = 0; i < 16; i++) out[i][channel] = (uint8_t)v[bits_at(p + 2, i * 3, 3)];
}

// The largest picture of a texture, four bytes per pixel: BC4 gives r, BC5 r and g, ASTC all four.
uint8_t* mii_texture_read(const uint8_t* data, size_t bytes, int w, int h, int format) {
  const int size = format == kMiiBc4 ? 8 : 16, across = (w + 3) / 4, down = (h + 3) / 4;
  const int gobs = (across * size + 63) / 64;
  int tall = 1;  // GOBs per block: the fewest that hold the rows, 16 at most
  while (tall < 16 && tall * 8 < down) tall *= 2;
  uint8_t* out = calloc((size_t)w * (size_t)h, 4);
  if (!out) return NULL;
  for (int by = 0; by < down; by++)
    for (int bx = 0; bx < across; bx++) {
      const size_t x = (size_t)bx * (size_t)size, y = (size_t)by;
      const size_t at = ((y / 8 / (size_t)tall) * (size_t)gobs + x / 64) * 512 * (size_t)tall + (y / 8 % (size_t)tall) * 512 +
                        ((x & 32) << 3 | (y & 6) << 5 | (x & 16) << 1 | (y & 1) << 4 | (x & 15));
      uint8_t px[16][4] = {{0}};
      if (at + (size_t)size > bytes) {
        free(out);
        return NULL;
      }
      if (format == kMiiAstc4x4) {
        if (!astc_block(data + at, px)) {
          free(out);
          return NULL;
        }
      } else {
        bc4_block(data + at, px, 0);
        if (format == kMiiBc5) bc4_block(data + at + 8, px, 1);
      }
      for (int i = 0; i < 16; i++) {
        const int tx = bx * 4 + (i & 3), ty = by * 4 + (i >> 2);
        if (tx < w && ty < h) memcpy(out + (ty * w + tx) * 4, px[i], 4);
      }
    }
  return out;
}
