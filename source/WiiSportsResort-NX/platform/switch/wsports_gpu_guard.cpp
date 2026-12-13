// Scene loads in Wii Sports hit the same NVIDIA channel failure (2348-0006) that KartPadNX measured
// at course changes, and take the same cure: while a scene loads, each GPU operation completes
// before the next is recorded (switch/deko/backend_commands.cpp asks here every 5 ms).
//
// A load shows up as disc traffic. Music streams from the disc too, far below kLoadBytes per window.
// The other trigger needs no disc: after a Mii is chosen the game renders hundreds of 128x128 copies
// in a few frames, and every recorded failure ends in that burst.
#include <atomic>
#include <chrono>
#include <cstdint>

namespace {
using Clock = std::chrono::steady_clock;
constexpr int64_t kWindowMs = 500;
constexpr int64_t kLoadBytes = 128 * 1024;
// Scene setup keeps decompressing and uploading after its last read.
constexpr int64_t kHoldMs = 3000;
constexpr int64_t kIconHoldMs = 1000;
// Tennis makes these copies every frame, a few at a time, and must stay asynchronous: treating each
// one as a burst held the whole match at about 11 fps. The burst after choosing a Mii is ~70 a frame.
constexpr int64_t kIconWindowMs = 33;
constexpr int64_t kIconBurstCopies = 40;  // 16 held the tennis menu in synchronous mode at 10 fps

std::atomic<int64_t> g_windowStart{0}, g_windowBytes{0}, g_lastLoad{INT64_MIN / 2}, g_lastIconCopy{INT64_MIN / 2},
    g_iconWindowStart{0}, g_iconCopies{0};

int64_t NowMs() {
  return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now().time_since_epoch()).count();
}
}  // namespace

extern "C" void WsportsNoteDiscRead(int64_t bytes) {
  const int64_t now = NowMs();
  if (now - g_windowStart.load(std::memory_order_relaxed) > kWindowMs) {
    g_windowStart.store(now, std::memory_order_relaxed);
    g_windowBytes.store(0, std::memory_order_relaxed);
  }
  if (g_windowBytes.fetch_add(bytes, std::memory_order_relaxed) + bytes >= kLoadBytes)
    g_lastLoad.store(now, std::memory_order_relaxed);
}

extern "C" int64_t WsportsMsSinceDiscLoad() { return NowMs() - g_lastLoad.load(std::memory_order_relaxed); }

extern "C" void WsportsNoteEfbCopy(uint32_t width, uint32_t height) {
  if (width != 128 || height != 128) return;
  const int64_t now = NowMs();
  if (now - g_iconWindowStart.load(std::memory_order_relaxed) > kIconWindowMs) {
    g_iconWindowStart.store(now, std::memory_order_relaxed);
    g_iconCopies.store(0, std::memory_order_relaxed);
  }
  if (g_iconCopies.fetch_add(1, std::memory_order_relaxed) + 1 >= kIconBurstCopies)
    g_lastIconCopy.store(now, std::memory_order_relaxed);
}

extern "C" int kartpad_opt(const char* key, int fallback) __attribute__((weak));

extern "C" int kartpad_gpu_transition_guard(void) {
  static const bool enabled = !kartpad_opt || kartpad_opt("wsports_gpu_guard", 1) != 0;
  if (!enabled) return 0;
  const int64_t now = NowMs();
  return now - g_lastLoad.load(std::memory_order_relaxed) < kHoldMs ||
         now - g_lastIconCopy.load(std::memory_order_relaxed) < kIconHoldMs;
}
