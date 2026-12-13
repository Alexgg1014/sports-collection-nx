# GPU lab for the staged deko3d backend (switch/deko), applied by stage_switch.py.
# 1. GPU time per frame: a timestamp at the top of each frame and one at the end of its present,
#    averaged in a "[dk] gpu frame" line every 30 s next to the frame stats.
# 2. Barrier count per frame in the same line.
# 3. perf.cfg `dk_pass_l2 0`: the render pass begin/end barriers keep the full wait and the texture
#    cache invalidation but stop invalidating L2 (the GPU's L2 is the coherence point between its
#    own passes). Copies and CPU uploads keep L2. With it on, L2 is invalidated once at frame start.
#    Default 1 = the backend as shipped.
# Usage: dk_gpu_lab.py <staged ws dir>
import sys
from pathlib import Path

BARRIER_OLD = """void barrier(uint32_t extraInvalidations) {
  dkCmdBufBarrier(R.cmd, DkBarrier_Full,
                  DkInvalidateFlags_Image | DkInvalidateFlags_L2Cache | extraInvalidations);
"""
BARRIER_NEW = """void barrier_flags(uint32_t flags);
void barrier(uint32_t extraInvalidations) {
  barrier_flags(DkInvalidateFlags_Image | DkInvalidateFlags_L2Cache | extraInvalidations);
}
// Render pass begin/end (Wii Sports lab, perf.cfg dk_pass_l2).
void barrier_pass() {
  static const bool l2 = !kartpad_opt || kartpad_opt("dk_pass_l2", 1) != 0;
  barrier_flags(l2 ? DkInvalidateFlags_Image | DkInvalidateFlags_L2Cache : DkInvalidateFlags_Image);
}
void barrier_flags(uint32_t flags) {
  ++wsports_dk_barriers;
  dkCmdBufBarrier(R.cmd, DkBarrier_Full, flags);
"""
BEGIN_OLD = """    kd::GpuCheckpoint checkpoint("begin render pass");
    kd::open();
    kd::barrier();
"""
BEGIN_NEW = """    kd::GpuCheckpoint checkpoint("begin render pass");
    kd::open();
    kd::barrier_pass();
"""
END_OLD = """    kd::GpuCheckpoint checkpoint("end render pass");
    kd::barrier();
"""
END_NEW = """    kd::GpuCheckpoint checkpoint("end render pass");
    kd::barrier_pass();
"""
DECL_OLD = "void barrier(uint32_t extraInvalidations = 0);\n"
DECL_NEW = "void barrier(uint32_t extraInvalidations = 0);\nvoid barrier_pass();\n"
GLOBAL_DECL = "namespace kd {\n"

TIMER = """
// Wii Sports lab: GPU time per frame from two GPU timestamps (top of the frame, end of its
// present), read kTsSlots - 1 frames later when the GPU is long done. Counted in GPU timer ns.
namespace {
Block g_gpuTs;
constexpr uint32_t kTsSlots = 8;
uint64_t g_gpuTsSum = 0, g_gpuTsN = 0, g_gpuTsMax = 0, g_barriersAtStats = 0;
void gpu_ts_report(uint64_t frame, int end) {
    if (!g_gpuTs) {
        g_gpuTs = block_create(kTsSlots * 32, "GPU frame timer");
        if (!g_gpuTs) return;
        std::memset(g_gpuTs.cpu, 0, g_gpuTs.size);
    }
    dkCmdBufReportCounter(R.cmd, end ? DkCounter_Timestamp : DkCounter_TimestampPipelineTop,
                          g_gpuTs.gpu + (frame % kTsSlots) * 32 + uint32_t(end) * 16);
}
void gpu_ts_collect(uint64_t frame) {
    if (!g_gpuTs || frame < kTsSlots) return;
    auto* p = reinterpret_cast<volatile uint64_t*>(reinterpret_cast<uint8_t*>(g_gpuTs.cpu) +
                                                   ((frame - (kTsSlots - 1)) % kTsSlots) * 32);
    const uint64_t a = p[1], b = p[3];
    if (a && b > a && b - a < 1000000000ull) {
        g_gpuTsSum += b - a;
        g_gpuTsN++;
        if (b - a > g_gpuTsMax) g_gpuTsMax = b - a;
    }
    p[1] = p[3] = 0;
}
void gpu_ts_log(double presents) {
    const double n = g_gpuTsN ? double(g_gpuTsN) : 1.0;
    dklog("gpu frame: %.2f ms avg, %.2f ms max over %llu frames; barriers %.1f/frame (dk_pass_l2 %d)",
          double(g_gpuTsSum) / n / 1e6, double(g_gpuTsMax) / 1e6, (unsigned long long)g_gpuTsN,
          presents > 0 ? double(wsports_dk_barriers - g_barriersAtStats) / presents : 0.0,
          kartpad_opt ? kartpad_opt("dk_pass_l2", 1) : 1);
    g_gpuTsSum = g_gpuTsN = g_gpuTsMax = 0;
    g_barriersAtStats = wsports_dk_barriers;
}
}  // namespace

"""
STATS_OLD = "void frame_stats(uint64_t presentNs) {\n"
STATS_LOG_OLD = "          size_t(heap.fordblks) >> 20, size_t(heap.ordblks));\n"
STATS_LOG_NEW = "          size_t(heap.fordblks) >> 20, size_t(heap.ordblks));\n    gpu_ts_log(n);\n"
OPEN_OLD = "    code_make_visible();\n    R.frameOpen = true;\n"
OPEN_NEW = """    code_make_visible();
    R.frameOpen = true;
    gpu_ts_report(frame, 0);
    if (kartpad_opt && kartpad_opt("dk_pass_l2", 1) == 0) dkCmdBufBarrier(R.cmd, DkBarrier_None, DkInvalidateFlags_L2Cache);
"""
PRESENT_OLD = "    if (capture_frame()) capture_image(color, R.width, R.height, DkImageFormat_RGBA8_Unorm, \"swapchain\");\n    frame_end();\n"
PRESENT_NEW = ("    if (capture_frame()) capture_image(color, R.width, R.height, DkImageFormat_RGBA8_Unorm, \"swapchain\");\n"
               "    gpu_ts_report(frame, 1);\n    gpu_ts_collect(frame);\n    frame_end();\n")
OPT_DECL = '#include "dk_aurora.h"\n'
OPT_DECL_NEW = '#include "dk_aurora.h"\nextern "C" int kartpad_opt(const char* key, int fallback) __attribute__((weak));\nextern unsigned long long wsports_dk_barriers;\n'


# 4. gx_worker split: of its busy time, how much is waiting for the frame worker to seal, decoding
#    FIFO streams, and running closures. "[gxw] split" every 30 s.
EXEC_OLD = """  case kStreamBE:
  case kStreamLE:
    // What drain() did before decoding on the guest thread: the frame worker must have
    // released producer-shared renderer state (SEALED) before new commands decode.
    aurora::wait_for_frame_worker_sealed();
    fifo::process(payload, header.payloadBytes, header.kind == kStreamBE);
    break;
  case kCall:
    // Closures touch the same producer-shared renderer state as decoding does.
    aurora::wait_for_frame_worker_sealed();
    header.fn(payload);
    break;
"""
EXEC_NEW = """  case kStreamBE:
  case kStreamLE: {
    // What drain() did before decoding on the guest thread: the frame worker must have
    // released producer-shared renderer state (SEALED) before new commands decode.
    g_splitSealNs += uint64_t(aurora::wait_for_frame_worker_sealed().count());
    const uint64_t t0 = now_ns();
    fifo::process(payload, header.payloadBytes, header.kind == kStreamBE);
    g_splitStreamNs += now_ns() - t0;
    ++g_splitStreams;
    break;
  }
  case kCall: {
    // Closures touch the same producer-shared renderer state as decoding does.
    g_splitSealNs += uint64_t(aurora::wait_for_frame_worker_sealed().count());
    const uint64_t t0 = now_ns();
    header.fn(payload);
    g_splitCallNs += now_ns() - t0;
    ++g_splitCalls;
    break;
  }
"""
SPLIT_DECL_OLD = "void execute(const Header& header, const uint8_t* payload) {\n"
SPLIT_DECL_NEW = ("uint64_t g_splitSealNs = 0, g_splitStreamNs = 0, g_splitCallNs = 0, g_splitStreams = 0, g_splitCalls = 0, g_splitLog = 0;\n"
                  "void execute(const Header& header, const uint8_t* payload) {\n")
LOOP_OLD = """    busyNs += now_ns() - start;
    g_statBusyNs.store(busyNs, std::memory_order_relaxed);
"""
LOOP_NEW = """    busyNs += now_ns() - start;
    g_statBusyNs.store(busyNs, std::memory_order_relaxed);
    if (const uint64_t n = now_ns(); g_splitLog == 0) g_splitLog = n;
    else if (n - g_splitLog > 30000000000ull) {
      const double s = double(n - g_splitLog) / 1e9;
      std::fprintf(stderr, "[gxw] split ms/s: sealWait %.1f stream %.1f (%.0f/s) call %.1f (%.0f/s)\\n",
                   g_splitSealNs / 1e6 / s, g_splitStreamNs / 1e6 / s, g_splitStreams / s, g_splitCallNs / 1e6 / s,
                   g_splitCalls / s);
      g_splitSealNs = g_splitStreamNs = g_splitCallNs = g_splitStreams = g_splitCalls = 0;
      g_splitLog = n;
    }
"""


def edit(path: Path, pairs, marker: str) -> None:
    text = path.read_text()
    if marker in text:
        return
    for old, new in pairs:
        if text.count(old) != 1:
            sys.exit(f"{path.name}: anchor not found ({text.count(old)}): {old.strip()[:70]}")
        text = text.replace(old, new, 1)
    path.unlink()  # may be a hard link into the toolkit
    path.write_text(text, newline="\n")


def main(ws: Path) -> None:
    deko = ws / "switch/deko"
    edit(deko / "backend_internal.h", [(DECL_OLD, DECL_NEW)], "barrier_pass")
    edit(deko / "backend_commands.cpp",
         [(GLOBAL_DECL, "unsigned long long wsports_dk_barriers = 0;\nnamespace kd {\n"),
          (BARRIER_OLD, BARRIER_NEW), (BEGIN_OLD, BEGIN_NEW), (END_OLD, END_NEW)], "barrier_pass")
    edit(deko / "device.cpp",
         [(OPT_DECL, OPT_DECL_NEW), (STATS_OLD, TIMER + STATS_OLD), (STATS_LOG_OLD, STATS_LOG_NEW),
          (OPEN_OLD, OPEN_NEW), (PRESENT_OLD, PRESENT_NEW)], "gpu_ts_report")
    edit(ws / "build/wiicompiled-fpscr/aurora-main/lib/gx/gx_worker.cpp",
         [(SPLIT_DECL_OLD, SPLIT_DECL_NEW), (EXEC_OLD, EXEC_NEW), (LOOP_OLD, LOOP_NEW)], "g_splitSealNs")


# 5. gx_worker CPU vs wall (2026-11-29, busy 920 ms/s at 45 % CPU). Every closure's wall time from
#    the system tick; one closure in `gxw_cpu_sample` (default 64, 0 = off) also reads the thread's
#    CPU time (svcGetInfo ThreadTickCount) around it, minus the svc's own cost (calibrated per sample).
#    Per 30 s: thread CPU by core, spin and sleep time, closure wall-time buckets with their sampled
#    CPU share, the closures with the most wall time (image offsets), renderer GPU mutex waits on the
#    worker and the deko3d ring flow-control fence waits. "[gxw] cpu ..." lines.
#    Placement knobs (perf_switch.cpp): gxw_mask/fw_mask/pres_mask (0 = default), gxw_prio/fw_prio/
#    pres_prio. Ring fence knobs (backend_commands.cpp): dk_fence_chunk (96), dk_fence_inflight (6, max 16).
TICK_HELPER = """inline unsigned long long wsports_tick() {
  unsigned long long v;
  __asm__ __volatile__("mrs %0, cntpct_el0" : "=r"(v));
  return v;
}
"""
CALL_OLD = """    const uint64_t t0 = now_ns();
    header.fn(payload);
    g_splitCallNs += now_ns() - t0;
    ++g_splitCalls;
"""
CALL_NEW = """    const bool sample = g_cpuSampleEvery != 0 && ++g_cpuSampleCtr >= g_cpuSampleEvery;
    uint64_t c0 = 0;
    if (sample) c0 = thread_cpu_ticks(-1);
    const uint64_t t0 = wsports_tick();
    header.fn(payload);
    const uint64_t w = wsports_tick() - t0;
    g_splitCallNs += w;  // ticks here; converted at log time
    ++g_splitCalls;
    int b = 0;
    while (b < kBuckets - 1 && w >= kBucketTicks[b]) ++b;
    g_bucketN[b]++;
    g_bucketWall[b] += w;
    FnStat* f = fn_stat(reinterpret_cast<uintptr_t>(header.fn));
    if (f) { f->n++; f->wall += w; if (w > f->max) f->max = w; }
    if (sample) {
      const uint64_t c1 = thread_cpu_ticks(-1);
      const uint64_t c2 = thread_cpu_ticks(-1);
      g_cpuSampleCtr = 0;
      const uint64_t calib = c2 - c1;
      const uint64_t cpu = c1 - c0 > calib ? c1 - c0 - calib : 0;
      g_sampN++;
      g_sampWall += w;
      g_sampCpu += cpu;
      g_sampCalib += calib;
      g_bucketSampN[b]++;
      g_bucketSampWall[b] += w;
      g_bucketSampCpu[b] += cpu;
      if (f) { f->sn++; f->swall += w; f->scpu += cpu; }
    }
"""
STAT_DECL = """
// ---- CPU vs wall lab (dk_gpu_lab.py section 5) ----
extern "C" unsigned long long wsports_gpumtx_wait_ticks, wsports_gpumtx_waits, wsports_gpumtx_locks;
extern "C" unsigned long long wsports_dk_fence_wait_ticks, wsports_dk_fence_waits, wsports_dk_flow_submit_ticks;
""" + TICK_HELPER + """uint32_t g_cpuSampleEvery = 64, g_cpuSampleCtr = 0;
uint32_t g_cpuHandle = 0;
constexpr int kBuckets = 6;  // < 1, 4, 16, 64, 256 us, more (19.2 MHz ticks)
constexpr uint64_t kBucketTicks[kBuckets - 1] = {19, 77, 307, 1229, 4915};
uint64_t g_bucketN[kBuckets], g_bucketWall[kBuckets], g_bucketSampN[kBuckets], g_bucketSampWall[kBuckets],
    g_bucketSampCpu[kBuckets];
uint64_t g_sampN = 0, g_sampWall = 0, g_sampCpu = 0, g_sampCalib = 0, g_spinTicks = 0, g_sleepTicks = 0;
uint64_t g_busyTicksLab = 0, g_cpuAtLog[5];
struct FnStat { uintptr_t fn; uint64_t n, wall, max, sn, swall, scpu; };
constexpr int kFnSlots = 128;
FnStat g_fn[kFnSlots];
FnStat* fn_stat(uintptr_t fn) {
  uint32_t h = static_cast<uint32_t>((fn >> 4) * 2654435761u) % kFnSlots;
  for (int i = 0; i < kFnSlots; ++i, h = (h + 1) % kFnSlots) {
    if (g_fn[h].fn == fn) return &g_fn[h];
    if (g_fn[h].fn == 0) { g_fn[h].fn = fn; return &g_fn[h]; }
  }
  return nullptr;
}
uint64_t thread_cpu_ticks(int core) {
  u64 t = 0;
  svcGetInfo(&t, InfoType_ThreadTickCount, g_cpuHandle, static_cast<u64>(static_cast<s64>(core)));
  return t;
}
void lab_log(double s) {
  const double tps = 19200000.0;
  auto ms = [&](uint64_t ticks) { return double(ticks) / tps * 1e3 / s; };
  uint64_t cores[5];
  for (int c = 0; c < 4; ++c) cores[c] = thread_cpu_ticks(c);
  cores[4] = thread_cpu_ticks(-1);
  std::fprintf(stderr,
               "[gxw] cpu ms/s: thread %.1f (core0 %.1f core1 %.1f core2 %.1f core3 %.1f) busy %.1f spin %.1f sleep %.1f | "
               "sampled %llu calls: wall %.2f us cpu %.2f us (svc %.2f us) cpu/wall %.0f%%\\n",
               ms(cores[4] - g_cpuAtLog[4]), ms(cores[0] - g_cpuAtLog[0]), ms(cores[1] - g_cpuAtLog[1]),
               ms(cores[2] - g_cpuAtLog[2]), ms(cores[3] - g_cpuAtLog[3]), ms(g_busyTicksLab), ms(g_spinTicks),
               ms(g_sleepTicks), (unsigned long long)g_sampN, g_sampN ? double(g_sampWall) / g_sampN / 19.2 : 0.0,
               g_sampN ? double(g_sampCpu) / g_sampN / 19.2 : 0.0, g_sampN ? double(g_sampCalib) / g_sampN / 19.2 : 0.0,
               g_sampWall ? 100.0 * double(g_sampCpu) / double(g_sampWall) : 0.0);
  for (int c = 0; c < 5; ++c) g_cpuAtLog[c] = cores[c];
  static const char* names[kBuckets] = {"<1us", "1-4us", "4-16us", "16-64us", "64-256us", ">256us"};
  char buf[640];
  int used = 0;
  for (int b = 0; b < kBuckets; ++b) {
    const int n = std::snprintf(buf + used, sizeof(buf) - used, " %s %.0f/s %.1fms/s cpu%.0f%%", names[b],
                                g_bucketN[b] / s, ms(g_bucketWall[b]),
                                g_bucketSampWall[b] ? 100.0 * double(g_bucketSampCpu[b]) / double(g_bucketSampWall[b]) : -1.0);
    if (n > 0 && n < int(sizeof(buf)) - used) used += n;
    g_bucketN[b] = g_bucketWall[b] = g_bucketSampN[b] = g_bucketSampWall[b] = g_bucketSampCpu[b] = 0;
  }
  std::fprintf(stderr, "[gxw] cpu buckets:%s\\n", buf);
  // Top 6 closures by wall time.
  for (int k = 0; k < 6; ++k) {
    int best = -1;
    for (int i = 0; i < kFnSlots; ++i)
      if (g_fn[i].fn && g_fn[i].n && (best < 0 || g_fn[i].wall > g_fn[best].wall)) best = i;
    if (best < 0) break;
    FnStat& f = g_fn[best];
    std::fprintf(stderr, "[gxw] cpu top%d fn=image+0x%llx %.0f/s wall %.1fms/s avg %.2fus max %.0fus cpu%.0f%%\\n", k,
                 (unsigned long long)(f.fn - reinterpret_cast<uintptr_t>(__start__)), f.n / s, ms(f.wall),
                 double(f.wall) / f.n / 19.2, double(f.max) / 19.2,
                 f.swall ? 100.0 * double(f.scpu) / double(f.swall) : -1.0);
    f.n = 0;  // excluded from the next picks; reset below
    f.wall = 0;
  }
  for (auto& f : g_fn) f.n = f.wall = f.max = f.sn = f.swall = f.scpu = 0;
  static unsigned long long mtxT = 0, mtxN = 0, mtxL = 0, fT = 0, fN = 0, fS = 0;
  std::fprintf(stderr,
               "[gxw] cpu gpumtx on worker: %.0f locks/s %.0f contended/s wait %.1fms/s | dk ring fence: %.1f waits/s "
               "wait %.1fms/s flow submit %.1fms/s (all threads)\\n",
               (wsports_gpumtx_locks - mtxL) / s, (wsports_gpumtx_waits - mtxN) / s, ms(wsports_gpumtx_wait_ticks - mtxT),
               (wsports_dk_fence_waits - fN) / s, ms(wsports_dk_fence_wait_ticks - fT), ms(wsports_dk_flow_submit_ticks - fS));
  mtxT = wsports_gpumtx_wait_ticks; mtxN = wsports_gpumtx_waits; mtxL = wsports_gpumtx_locks;
  fT = wsports_dk_fence_wait_ticks; fN = wsports_dk_fence_waits; fS = wsports_dk_flow_submit_ticks;
  g_sampN = g_sampWall = g_sampCpu = g_sampCalib = g_spinTicks = g_sleepTicks = g_busyTicksLab = 0;
}
"""
SPLITLOG_OLD = """      std::fprintf(stderr, "[gxw] split ms/s: sealWait %.1f stream %.1f (%.0f/s) call %.1f (%.0f/s)\\n",
                   g_splitSealNs / 1e6 / s, g_splitStreamNs / 1e6 / s, g_splitStreams / s, g_splitCallNs / 1e6 / s,
                   g_splitCalls / s);
"""
SPLITLOG_NEW = """      std::fprintf(stderr, "[gxw] split ms/s: sealWait %.1f stream %.1f (%.0f/s) call %.1f (%.0f/s)\\n",
                   g_splitSealNs / 1e6 / s, g_splitStreamNs / 1e6 / s, g_splitStreams / s, g_splitCallNs / 19200.0 / s,
                   g_splitCalls / s);
      lab_log(s);
"""
WSTART_OLD = "  t_onWorker = true;\n  uint64_t read = g_read.load(std::memory_order_relaxed);\n"
WSTART_NEW = """  t_onWorker = true;
  g_cpuHandle = threadGetCurHandle();
  g_cpuSampleEvery = kartpad_opt ? static_cast<uint32_t>(kartpad_opt("gxw_cpu_sample", 64)) : 64;
  for (int c = 0; c < 4; ++c) g_cpuAtLog[c] = thread_cpu_ticks(c);
  g_cpuAtLog[4] = thread_cpu_ticks(-1);
  uint64_t read = g_read.load(std::memory_order_relaxed);
"""
SPIN_OLD = """    if (read == write) {
      // Commands arrive in bursts all through the guest's draw phase; spin a
      // little before paying a sleep/wake round trip.
      for (int spin = 0; spin < 2048 && read == write; ++spin) {
        cpu_relax();
        write = g_write.load(std::memory_order_acquire);
      }
      if (read == write) {
        worker_sleep(read);
        continue;
      }
    }
    const uint64_t start = now_ns();
"""
SPIN_NEW = """    if (read == write) {
      // Commands arrive in bursts all through the guest's draw phase; spin a
      // little before paying a sleep/wake round trip.
      const uint64_t s0 = wsports_tick();
      for (int spin = 0; spin < 2048 && read == write; ++spin) {
        cpu_relax();
        write = g_write.load(std::memory_order_acquire);
      }
      const uint64_t s1 = wsports_tick();
      g_spinTicks += s1 - s0;
      if (read == write) {
        worker_sleep(read);
        g_sleepTicks += wsports_tick() - s1;
        continue;
      }
    }
    const uint64_t start = now_ns();
    const uint64_t labStart = wsports_tick();
"""
BUSY_OLD = "    busyNs += now_ns() - start;\n"
BUSY_NEW = "    busyNs += now_ns() - start;\n    g_busyTicksLab += wsports_tick() - labStart;\n"

CP_DECL_OLD = "// Forward declarations for register handlers\n"
CP_DECL_NEW = ("extern \"C\" { unsigned long long wsports_gpumtx_wait_ticks = 0, wsports_gpumtx_waits = 0, wsports_gpumtx_locks = 0; }\n"
               + TICK_HELPER + CP_DECL_OLD)
CP_LOCK_OLD = "  std::lock_guard gpuLock(aurora::renderer_gpu_mutex());\n  u32 pos = 0;\n"
CP_LOCK_NEW = """  auto& gpuMutex = aurora::renderer_gpu_mutex();
  const bool labOnWorker = worker::on_worker();
  if (!gpuMutex.try_lock()) {
    const unsigned long long t = wsports_tick();
    gpuMutex.lock();
    if (labOnWorker) { wsports_gpumtx_wait_ticks += wsports_tick() - t; ++wsports_gpumtx_waits; }
  }
  if (labOnWorker) ++wsports_gpumtx_locks;
  std::lock_guard gpuLock(gpuMutex, std::adopt_lock);
  u32 pos = 0;
"""
FENCE_OLD = """  constexpr unsigned kChunk = 96, kInFlight = 6;
  static std::array<DkFence, kInFlight> fences{};
  static std::array<bool, kInFlight> pending{};
  static unsigned barriers = 0, next = 0;
  if (++barriers < kChunk || !R.frameOpen)
    return;
  barriers = 0;
  if (pending[next])
    dkFenceWait(&fences[next], -1);
  dkCmdBufSignalFence(R.cmd, &fences[next], false);
  submit_readback("ring flow control");
"""
FENCE_NEW = """  // perf.cfg dk_fence_chunk / dk_fence_inflight (Wii Sports lab; 96 / 6 as shipped).
  static const unsigned kChunk = [] { const int v = kartpad_opt ? kartpad_opt("dk_fence_chunk", 96) : 96; return unsigned(v < 8 ? 8 : v); }();
  static const unsigned kInFlight = [] { const int v = kartpad_opt ? kartpad_opt("dk_fence_inflight", 6) : 6; return unsigned(v < 1 ? 1 : v > 16 ? 16 : v); }();
  static std::array<DkFence, 16> fences{};
  static std::array<bool, 16> pending{};
  static unsigned barriers = 0, next = 0;
  if (++barriers < kChunk || !R.frameOpen)
    return;
  barriers = 0;
  if (pending[next]) {
    const u64 t = armGetSystemTick();
    dkFenceWait(&fences[next], -1);
    wsports_dk_fence_wait_ticks += armGetSystemTick() - t;
    ++wsports_dk_fence_waits;
  }
  dkCmdBufSignalFence(R.cmd, &fences[next], false);
  const u64 ts = armGetSystemTick();
  submit_readback("ring flow control");
  wsports_dk_flow_submit_ticks += armGetSystemTick() - ts;
"""
FENCE_GLOBAL_OLD = "unsigned long long wsports_dk_barriers = 0;\nnamespace kd {\n"
FENCE_GLOBAL_NEW = ("unsigned long long wsports_dk_barriers = 0;\n"
                    "extern \"C\" { unsigned long long wsports_dk_fence_wait_ticks = 0, wsports_dk_fence_waits = 0, "
                    "wsports_dk_flow_submit_ticks = 0; }\n"
                    "namespace kd {\n")

PRIO_OLD = """    case KARTPAD_ROLE_PRESENTER: return 0x2A;
    case KARTPAD_ROLE_FRAME_WORKER: return 0x2B;
    case KARTPAD_ROLE_GX_WORKER: return 0x2B;"""
PRIO_NEW = """    case KARTPAD_ROLE_PRESENTER: return kartpad_perf_int("pres_prio", 0x2A);
    case KARTPAD_ROLE_FRAME_WORKER: return kartpad_perf_int("fw_prio", 0x2B);
    case KARTPAD_ROLE_GX_WORKER: return kartpad_perf_int("gxw_prio", 0x2B);"""
MASK_OLD = "  if (index == 0 && (role == KARTPAD_ROLE_FRAME_WORKER || role == KARTPAD_ROLE_GX_WORKER)) {\n"
MASK_NEW = """  // Wii Sports lab: perf.cfg gxw_mask / fw_mask / pres_mask (0 = the placement above).
  if (role == KARTPAD_ROLE_GX_WORKER || role == KARTPAD_ROLE_FRAME_WORKER || role == KARTPAD_ROLE_PRESENTER) {
    const char* key = role == KARTPAD_ROLE_GX_WORKER ? "gxw_mask" : role == KARTPAD_ROLE_FRAME_WORKER ? "fw_mask" : "pres_mask";
    const u64 m = static_cast<u64>(kartpad_perf_int(key, 0)) & allowed_cores();
    if (m != 0) {
      mask = m;
      ideal = lowest_core(m);
    }
  }
""" + MASK_OLD


def main_lab5(ws: Path) -> None:
    gxw = ws / "build/wiicompiled-fpscr/aurora-main/lib/gx/gx_worker.cpp"
    edit(gxw, [(SPLIT_DECL_NEW, STAT_DECL + SPLIT_DECL_NEW), (CALL_OLD, CALL_NEW), (SPLITLOG_OLD, SPLITLOG_NEW),
               (WSTART_OLD, WSTART_NEW), (SPIN_OLD, SPIN_NEW), (BUSY_OLD, BUSY_NEW)], "g_cpuSampleEvery")
    edit(ws / "build/wiicompiled-fpscr/aurora-main/lib/gx/command_processor.cpp",
         [(CP_DECL_OLD, CP_DECL_NEW), (CP_LOCK_OLD, CP_LOCK_NEW)], "wsports_gpumtx_waits")
    edit(ws / "switch/deko/backend_commands.cpp", [(FENCE_GLOBAL_OLD, FENCE_GLOBAL_NEW), (FENCE_OLD, FENCE_NEW)],
         "wsports_dk_fence_waits")
    edit(ws / "switch/src/perf_switch.cpp", [(PRIO_OLD, PRIO_NEW), (MASK_OLD, MASK_NEW)], "gxw_mask")
    main_lab6(ws)
    main_lab7(ws)


# 6. GXCopyTex on the worker, by part (run r_base: its closure is 868/s at ~430 us wall and ~7 % CPU,
#    i.e. it sleeps ~370 ms/s). [0] drain + source rect, [1] cache + pool acquire, [2] alpha clear,
#    [3] resolve_pass, [4] bookkeeping, [5] efb_ram::schedule; plus copy textures created. "[gxw] copytex".
CT_DECL_OLD = 'namespace aurora::gx { extern std::atomic<int> aurora_diag_trace; }\n'
CT_DECL_NEW = (CT_DECL_OLD + 'extern "C" { unsigned long long wsports_copytex_ticks[6] = {}, wsports_copytex_n = 0, '
               'wsports_copytex_creates = 0; }\n'
               '#define WSPORTS_TICK() ({ unsigned long long v_; __asm__ __volatile__("mrs %0, cntpct_el0" : "=r"(v_)); v_; })\n')
CT_CREATE_OLD = "  auto handle = create_copy_texture(width, height, texCopyFmt);\n"
CT_CREATE_NEW = "  ++wsports_copytex_creates;\n" + CT_CREATE_OLD
CT_PAIRS = [
    ("  AURORA_GX_RUN_ON_WORKER(GXCopyTex(dest, clear));\n",
     "  AURORA_GX_RUN_ON_WORKER(GXCopyTex(dest, clear));\n  unsigned long long labT = WSPORTS_TICK(), labN;\n"
     "  ++wsports_copytex_n;\n"),
    ("  // Keep one live copy per destination and retire stale GPU textures.\n",
     "  labN = WSPORTS_TICK(); wsports_copytex_ticks[0] += labN - labT; labT = labN;\n"
     "  // Keep one live copy per destination and retire stale GPU textures.\n"),
    ("  const bool alphaUpdate = g_gxState.alphaUpdate && aurora::gx::render_target_has_alpha(g_gxState.pixelFmt);\n",
     "  labN = WSPORTS_TICK(); wsports_copytex_ticks[1] += labN - labT; labT = labN;\n"
     "  const bool alphaUpdate = g_gxState.alphaUpdate && aurora::gx::render_target_has_alpha(g_gxState.pixelFmt);\n"),
    ("  const auto copyFilter = combined_copy_filter_coefficients(g_gxState.copyFilterVFilter);\n",
     "  labN = WSPORTS_TICK(); wsports_copytex_ticks[2] += labN - labT; labT = labN;\n"
     "  const auto copyFilter = combined_copy_filter_coefficients(g_gxState.copyFilterVFilter);\n"),
    ("  ++handle.revision;\n  handle.lastProducedFrame = currentFrame;\n",
     "  labN = WSPORTS_TICK(); wsports_copytex_ticks[3] += labN - labT; labT = labN;\n"
     "  ++handle.revision;\n  handle.lastProducedFrame = currentFrame;\n"),
    ("  aurora::gfx::efb_ram::schedule(dest, logicalDstWidth, logicalDstHeight, texCopyFmt, handle.handle);\n}\n",
     "  labN = WSPORTS_TICK(); wsports_copytex_ticks[4] += labN - labT; labT = labN;\n"
     "  aurora::gfx::efb_ram::schedule(dest, logicalDstWidth, logicalDstHeight, texCopyFmt, handle.handle);\n"
     "  wsports_copytex_ticks[5] += WSPORTS_TICK() - labT;\n}\n"),
]
CT_LOG_DECL_OLD = "extern \"C\" unsigned long long wsports_dk_fence_wait_ticks, wsports_dk_fence_waits, wsports_dk_flow_submit_ticks;\n"
CT_LOG_DECL_NEW = CT_LOG_DECL_OLD + "extern \"C\" unsigned long long wsports_copytex_ticks[6], wsports_copytex_n, wsports_copytex_creates;\n"
CT_LOG_OLD = "  g_sampN = g_sampWall = g_sampCpu = g_sampCalib = g_spinTicks = g_sleepTicks = g_busyTicksLab = 0;\n}\n"
CT_LOG_NEW = """  static unsigned long long ctN = 0, ctC = 0, ctT[6] = {};
  std::fprintf(stderr,
               "[gxw] copytex %.0f/s created %.1f/s ms/s: drain %.1f acquire %.1f alphaclear %.1f resolve %.1f book %.1f "
               "efbram %.1f\\n",
               (wsports_copytex_n - ctN) / s, (wsports_copytex_creates - ctC) / s, ms(wsports_copytex_ticks[0] - ctT[0]),
               ms(wsports_copytex_ticks[1] - ctT[1]), ms(wsports_copytex_ticks[2] - ctT[2]),
               ms(wsports_copytex_ticks[3] - ctT[3]), ms(wsports_copytex_ticks[4] - ctT[4]),
               ms(wsports_copytex_ticks[5] - ctT[5]));
  ctN = wsports_copytex_n;
  ctC = wsports_copytex_creates;
  for (int i = 0; i < 6; ++i) ctT[i] = wsports_copytex_ticks[i];
""" + CT_LOG_OLD


# 7. resolve_pass by part (run r_base2: 350 ms/s of GXCopyTex's 370 is resolve_pass, sleeping).
#    [0] checks + rects + sampling plan, [1] source snapshot, [2] uniform push, [3] new render pass,
#    [4] clear draw + viewport/scissor commands. "[gxw] resolve" line.
RP_DECL_OLD = "static RenderPass& push_render_pass(RenderPass&& pass) {\n"
RP_DECL_NEW = ('extern "C" { unsigned long long wsports_resolve_ticks[5] = {}; }\n'
               '#define WSPORTS_TICK() ({ unsigned long long v_; __asm__ __volatile__("mrs %0, cntpct_el0" : "=r"(v_)); v_; })\n'
               + RP_DECL_OLD)
RP_PAIRS = [
    ("  // Resolve current render pass\n  if (!has_current_render_pass()) {\n",
     "  unsigned long long rpT = WSPORTS_TICK(), rpN;\n  // Resolve current render pass\n  if (!has_current_render_pass()) {\n"),
    ("  prevPass.resolveNeedsConversion = samplingPlan.needsConversion;\n",
     "  rpN = WSPORTS_TICK(); wsports_resolve_ticks[0] += rpN - rpT; rpT = rpN;\n"
     "  prevPass.resolveNeedsConversion = samplingPlan.needsConversion;\n"),
    ("  // GX's copy-clamp bits pin every vertical filter tap to the first or last source texel; without\n",
     "  rpN = WSPORTS_TICK(); wsports_resolve_ticks[1] += rpN - rpT; rpT = rpN;\n"
     "  // GX's copy-clamp bits pin every vertical filter tap to the first or last source texel; without\n"),
    ("  prevPass.resolveUniformRange = push_uniform(resolveUniform);\n",
     "  prevPass.resolveUniformRange = push_uniform(resolveUniform);\n"
     "  rpN = WSPORTS_TICK(); wsports_resolve_ticks[2] += rpN - rpT; rpT = rpN;\n"),
    ("  push_render_pass(std::move(newPass));\n  ++g_currentRenderPass;\n\n  if ((!useAttachmentColorClear",
     "  push_render_pass(std::move(newPass));\n  ++g_currentRenderPass;\n"
     "  rpN = WSPORTS_TICK(); wsports_resolve_ticks[3] += rpN - rpT; rpT = rpN;\n\n  if ((!useAttachmentColorClear"),
    ("  push_command(CommandType::SetScissor, Command::Data{.setScissor = g_cachedScissor});\n}\n\nvoid queue_palette_conv(",
     "  push_command(CommandType::SetScissor, Command::Data{.setScissor = g_cachedScissor});\n"
     "  wsports_resolve_ticks[4] += WSPORTS_TICK() - rpT;\n}\n\nvoid queue_palette_conv("),
]
RP_LOG_DECL_OLD = "extern \"C\" unsigned long long wsports_copytex_ticks[6], wsports_copytex_n, wsports_copytex_creates;\n"
RP_LOG_DECL_NEW = RP_LOG_DECL_OLD + "extern \"C\" unsigned long long wsports_resolve_ticks[8];\n"
RP_LOG_OLD = "  ctN = wsports_copytex_n;\n"
RP_LOG_NEW = """  static unsigned long long rpT[8] = {};
  std::fprintf(stderr, "[gxw] resolve ms/s: plan %.1f snapshot %.1f uniform %.1f newpass %.1f clear %.1f | "
               "cmdlist pool lock wait %.1f (%.0f/s, any thread) pass emplace %.1f\\n",
               ms(wsports_resolve_ticks[0] - rpT[0]), ms(wsports_resolve_ticks[1] - rpT[1]),
               ms(wsports_resolve_ticks[2] - rpT[2]), ms(wsports_resolve_ticks[3] - rpT[3]),
               ms(wsports_resolve_ticks[4] - rpT[4]), ms(wsports_resolve_ticks[5] - rpT[5]),
               (wsports_resolve_ticks[7] - rpT[7]) / s, ms(wsports_resolve_ticks[6] - rpT[6]));
  for (int i = 0; i < 8; ++i) rpT[i] = wsports_resolve_ticks[i];
""" + RP_LOG_OLD


# 8. Inside "newpass" (run r_base3: 370 ms/s): the command-list pool mutex (shared with the frame
#    worker's recycle) and the render pass vector's emplace_back. [5] pool lock wait, [6] emplace.
RP_PAIRS += [
    ("static CommandList acquire_command_list() noexcept {\n  std::lock_guard lock{g_commandListPoolMutex};\n",
     "static CommandList acquire_command_list() noexcept {\n"
     "  if (!g_commandListPoolMutex.try_lock()) {\n"
     "    const unsigned long long t = WSPORTS_TICK();\n"
     "    g_commandListPoolMutex.lock();\n"
     "    wsports_resolve_ticks[5] += WSPORTS_TICK() - t;\n"
     "    ++wsports_resolve_ticks[7];\n"
     "  }\n"
     "  std::lock_guard lock{g_commandListPoolMutex, std::adopt_lock};\n"),
    ("  auto& out = g_renderPasses.emplace_back(std::move(pass));\n",
     "  const unsigned long long epT = WSPORTS_TICK();\n"
     "  auto& out = g_renderPasses.emplace_back(std::move(pass));\n"
     "  wsports_resolve_ticks[6] += WSPORTS_TICK() - epT;\n"),
]


def main_lab7(ws: Path) -> None:
    # The pool mutex and emplace are above their first use: declare the counters at the file top.
    top_old = "static CommandListPool g_commandListPool;\n"
    top_new = ('extern "C" { unsigned long long wsports_resolve_ticks[8] = {}; }\n'
               '#define WSPORTS_TICK() ({ unsigned long long v_; __asm__ __volatile__("mrs %0, cntpct_el0" : "=r"(v_)); v_; })\n'
               + top_old)
    edit(ws / "build/wiicompiled-fpscr/aurora-main/lib/gfx/common.cpp", [(top_old, top_new)] + RP_PAIRS,
         "wsports_resolve_ticks")
    edit(ws / "build/wiicompiled-fpscr/aurora-main/lib/gx/gx_worker.cpp",
         [(RP_LOG_DECL_OLD, RP_LOG_DECL_NEW), (RP_LOG_OLD, RP_LOG_NEW)], "wsports_resolve_ticks")


def main_lab6(ws: Path) -> None:
    edit(ws / "build/wiicompiled-fpscr/aurora-main/lib/dolphin/gx/GXFrameBuffer.cpp",
         [(CT_DECL_OLD, CT_DECL_NEW), (CT_CREATE_OLD, CT_CREATE_NEW)] + CT_PAIRS, "wsports_copytex_n")
    edit(ws / "build/wiicompiled-fpscr/aurora-main/lib/gx/gx_worker.cpp",
         [(CT_LOG_DECL_OLD, CT_LOG_DECL_NEW), (CT_LOG_OLD, CT_LOG_NEW)], "wsports_copytex_n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
    main_lab5(Path(sys.argv[1]))
