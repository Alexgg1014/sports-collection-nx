// Native replacements for hot translated functions, through the linker's --wrap seam the way
// KartPadNX wraps its matrix kernels (switch/src/native_vector.cpp): every call from another object
// reaches __wrap_func_X, which either does the work or hands the call to the translated body.
//
// sqrt. The game's math library computes it in software (fdlibm's bit-by-bit e_sqrt.c; Broadway
// has no fsqrt), and the profiler put __ieee754_sqrt at 5.7 % of the game thread in a boxing fight
// (run59, prof-race-03). fdlibm's result is the correctly rounded square root, which is what the
// A57's fsqrt returns in round-to-nearest, so for finite x >= 0 the answer is the same bit pattern.
// Negative, NaN and the libm error path stay with the translated code. `sqrt` (w_sqrt) is only a
// tail call to __ieee754_sqrt here, and most callers call it, so both are wrapped.
#include "isa/ppc_isa_context.h"

#include <cmath>

namespace {
inline bool NativeSqrt(CpuContext* ctx) {
  const double x = ctx->fpr[1].d;
  if (!(x >= 0.0) || !std::isfinite(x)) return false;
  ctx->fpr[1].d = std::sqrt(x);
  return true;
}
}  // namespace

extern "C" {
void __real_func_80016EE8(CpuContext* ctx);  // __ieee754_sqrt
void __real_func_80017134(CpuContext* ctx);  // sqrt
void __wrap_func_80016EE8(CpuContext* ctx) {
  if (!NativeSqrt(ctx)) __real_func_80016EE8(ctx);
}
void __wrap_func_80017134(CpuContext* ctx) {
  if (!NativeSqrt(ctx)) __real_func_80017134(ctx);
}
}

// Disc paths, for the black screen of run2/run3: the game ran at 60 FPS and never read a file. Every
// path the game asks for, with the answer, so one console run shows which lookup fails. DVDOpen and
// DVDConvertPathToEntrynum share a shard (calls between them are not wrapped), so both are logged.
#include <cstdio>

#include "memory.h"

namespace {
void GuestString(uint32_t addr, char* out, size_t size) {
  size_t n = 0;
  for (; n + 1 < size; ++n) {
    if (!Memory::Contains(addr + n, 1)) break;
    const char c = static_cast<char>(Memory::Read8(addr + n));
    if (c == 0) break;
    out[n] = c;
  }
  out[n] = 0;
}

void LogPath(const char* what, uint32_t pathAddr, int32_t result) {
  static int lines = 0;
  if (lines >= 600) return;
  ++lines;
  char path[128];
  GuestString(pathAddr, path, sizeof(path));
  std::fprintf(stderr, "[dvdpath] %s '%s' -> %d\n", what, path, result);
}
}  // namespace

extern "C" {
void __real_func_8009A6D0(CpuContext* ctx);  // DVDOpen(path, fileInfo) -> BOOL
void __real_func_8009A350(CpuContext* ctx);  // DVDConvertPathToEntrynum(path) -> entry or -1
void __real_func_8009A940(CpuContext* ctx);  // DVDChangeDir(path) -> BOOL
void __wrap_func_8009A6D0(CpuContext* ctx) {
  const uint32_t path = ctx->gpr[3];
  __real_func_8009A6D0(ctx);
  LogPath("open", path, static_cast<int32_t>(ctx->gpr[3]));
}
void __wrap_func_8009A350(CpuContext* ctx) {
  const uint32_t path = ctx->gpr[3];
  __real_func_8009A350(ctx);
  LogPath("entry", path, static_cast<int32_t>(ctx->gpr[3]));
}
void __wrap_func_8009A940(CpuContext* ctx) {
  const uint32_t path = ctx->gpr[3];
  __real_func_8009A940(ctx);
  LogPath("chdir", path, static_cast<int32_t>(ctx->gpr[3]));
}
}
