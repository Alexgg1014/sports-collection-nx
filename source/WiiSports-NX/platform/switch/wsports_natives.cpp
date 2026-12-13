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
void __real_func_800D1D7C(CpuContext* ctx);  // __ieee754_sqrt
void __real_func_800D1FC8(CpuContext* ctx);  // sqrt
void __wrap_func_800D1D7C(CpuContext* ctx) {
  if (!NativeSqrt(ctx)) __real_func_800D1D7C(ctx);
}
void __wrap_func_800D1FC8(CpuContext* ctx) {
  if (!NativeSqrt(ctx)) __real_func_800D1FC8(ctx);
}
}
