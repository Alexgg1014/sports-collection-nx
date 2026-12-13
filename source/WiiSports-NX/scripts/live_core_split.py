# Live core split for perf_switch.cpp (staged), switched with + and - while playing (wsports_wiimote.cpp).
# spm-nx (Eladerino, switch/docs/PERF-HANDOFF.md, 2026-11-08) found its frame worker and GX worker
# fighting over one core. Here both start on the worker cores with core 0 preferred, and in box 2P
# (run66) the GX worker waited ~436 ms/s. Ideas only; no spm-nx code.
import sys
from pathlib import Path

APPLY_OLD = "  const Result rcMask = svcSetThreadCoreMask(CUR_THREAD_HANDLE, ideal, static_cast<u32>(mask));\n"
APPLY_NEW = """  if (index == 0 && (role == KARTPAD_ROLE_FRAME_WORKER || role == KARTPAD_ROLE_GX_WORKER)) {
    g_liveCoreThread[role == KARTPAD_ROLE_GX_WORKER] = threadGetCurHandle();
    g_liveCoreDefault[role == KARTPAD_ROLE_GX_WORKER] = mask;
  }
""" + APPLY_OLD

DECL_ANCHOR = 'extern "C" int kartpad_thread_apply(int role, int index) {\n'
DECL = """// Live core split: the frame worker's and the GX worker's handles and start masks.
Handle g_liveCoreThread[2] = {0, 0};  // [0] frame worker, [1] GX worker
u64 g_liveCoreDefault[2] = {0, 0};

"""

API_ANCHOR = "// Called by the pthread_create trampoline (clang_tls_switch.c) for every new\n"
API = """// 0 as placed at start; 1 the frame worker on the highest worker core (with gx_hle, which outranks
// it) and the GX worker alone on the lowest; 2 the other way round.
extern "C" int kartpad_core_split_set(int mode) {
  const u64 workers = worker_mask();
  const int lo = lowest_core(workers), hi = highest_core(workers);
  int rc = 0;
  for (int i = 0; i < 2; ++i) {
    if (g_liveCoreThread[i] == 0) {
      rc = -1;
      continue;
    }
    u64 mask = g_liveCoreDefault[i];
    int ideal = lowest_core(mask);
    if (mode != 0) {
      const bool high = (mode == 1) == (i == 0);
      ideal = high ? hi : lo;
      mask = u64{1} << ideal;
    }
    const Result r = svcSetThreadCoreMask(g_liveCoreThread[i], ideal, static_cast<u32>(mask));
    std::fprintf(stderr, "[THREAD] live split %d: %s mask=0x%llx ideal=%d rc=%08x\\n", mode,
                 i == 0 ? "frame_worker" : "gx_worker", static_cast<unsigned long long>(mask), ideal, r);
    if (R_FAILED(r)) rc = -1;
  }
  return rc;
}

"""


def main(path: Path) -> None:
    text = path.read_text()
    if "kartpad_core_split_set" in text:
        return
    for anchor in (APPLY_OLD, DECL_ANCHOR, API_ANCHOR):
        if text.count(anchor) != 1:
            sys.exit(f"perf_switch.cpp: anchor not found: {anchor.strip()[:60]}")
    text = text.replace(APPLY_OLD, APPLY_NEW, 1)
    text = text.replace(DECL_ANCHOR, DECL + DECL_ANCHOR, 1)
    text = text.replace(API_ANCHOR, API + API_ANCHOR, 1)
    path.unlink()  # may be a hard link into the toolkit
    path.write_text(text, newline="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
