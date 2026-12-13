// PC only: the first scene's boot task (black screen of console runs 2-4). 802317B0 hands
// 8023140C to an EGG::TaskThread with 801C2B68 and polls 801C2E40 every frame for the reply.
#include <cstdio>

#include "isa/ppc_isa_context.h"
#include "memory.h"

namespace {
int g_lines = 0;
bool Room() { return g_lines++ < 400; }
}  // namespace

extern "C" {
void __real_func_801C2B68(CpuContext* ctx);  // EGG::TaskThread::request(func, arg, ...)
void __real_func_8023140C(CpuContext* ctx);  // the scene's boot task
void __real_func_801C2E40(CpuContext* ctx);  // poll for a finished task
void __wrap_func_801C2B68(CpuContext* ctx) {
  const uint32_t thread = ctx->gpr[3], func = ctx->gpr[4], arg = ctx->gpr[5];
  const uint32_t done = ctx->gpr[6];
  __real_func_801C2B68(ctx);
  uint32_t doneQueue = 0;
  Memory::TryRead32(thread + 0x58, doneQueue);
  if (Room())
    std::fprintf(stderr, "[task] request thread %08x func %08x arg %08x done-msg %08x done-queue %08x -> %u\n", thread, func,
                 arg, done, doneQueue, ctx->gpr[3]);
}
void __wrap_func_8023140C(CpuContext* ctx) {
  const uint32_t scene = ctx->gpr[3];
  uint32_t before[18];
  for (int i = 0; i < 18; ++i) before[i] = ctx->gpr[14 + i];
  if (Room()) {
    std::fprintf(stderr, "[task] boot task start scene %08x lr %08x r1 %08x\n", scene, ctx->lr, ctx->gpr[1]);
    for (int i = 0; i < 32; i += 8)
      std::fprintf(stderr, "[task]   r%-2d %08x %08x %08x %08x %08x %08x %08x %08x\n", i, ctx->gpr[i], ctx->gpr[i + 1],
                   ctx->gpr[i + 2], ctx->gpr[i + 3], ctx->gpr[i + 4], ctx->gpr[i + 5], ctx->gpr[i + 6], ctx->gpr[i + 7]);
  }
  __real_func_8023140C(ctx);
  if (Room()) std::fprintf(stderr, "[task] boot task end scene %08x r29 %08x r1 %08x\n", scene, ctx->gpr[29], ctx->gpr[1]);
  for (int i = 0; i < 18; ++i)
    if (before[i] != ctx->gpr[14 + i] && Room())
      std::fprintf(stderr, "[task]   r%d changed %08x -> %08x\n", 14 + i, before[i], ctx->gpr[14 + i]);
}
void __wrap_func_801C2E40(CpuContext* ctx) {
  const uint32_t queue = ctx->gpr[3];
  __real_func_801C2E40(ctx);
  static uint32_t polls = 0;
  if (++polls % 120 == 1 && Room()) {
    uint32_t arr = 0, count = 0, first = 0, used = 0;
    Memory::TryRead32(queue + 0x10, arr);
    Memory::TryRead32(queue + 0x14, count);
    Memory::TryRead32(queue + 0x18, first);
    Memory::TryRead32(queue + 0x1C, used);
    std::fprintf(stderr, "[task] poll %u queue %08x -> %08x (array %08x count %u first %u used %u)\n", polls, queue,
                 ctx->gpr[3], arr, count, first, used);
  }
}
}
