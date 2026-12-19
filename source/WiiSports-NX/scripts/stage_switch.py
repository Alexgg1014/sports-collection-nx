#!/usr/bin/env python3
"""Fit the working copy of KartPadNX's toolkit to Wii Sports.

Removes the Switch-layer pieces tied to Mario Kart addresses and writes the translator manifest.
The native kernels can return later as measured optimizations, re-keyed to this game.
"""
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WS = Path(sys.argv[1])
MKW_SOURCES = ("thp_video_decoder", "thp_video_hle", "native_matrix", "native_vector", "native_scene", "native_subsystems")


def fit_fullapp():
    # Hard links: replace the file, never write through into the toolkit.
    path = WS / "switch/cmake/FullApp.cmake"
    text = path.read_text()
    path.unlink()
    for name in MKW_SOURCES:
        text = re.sub(rf'^\s*"\$\{{CMAKE_SOURCE_DIR\}}/src/{name}\.cpp"\n', "", text, flags=re.M)
    text, a = re.subn(r'^\s*"\$\{_NATIVE_MODEL_REGION\}"\n', "", text, flags=re.M)
    text, b = re.subn(r'^(\s*)"\$\{_NATIVE_SCENE_REGION\}"\)\n', r"\1)\n", text, count=1, flags=re.M)
    if not a or not b:
        sys.exit("FullApp.cmake: native regions not found")
    path.write_text(text, newline="\n")


def write_manifest():
    source = (ROOT / "projects/wsports/recomp.yml").read_text()
    dol = re.search(r"path: (\S*main_patched\.dol)", source)[1]
    sha = re.search(r"sha256: ([0-9a-f]{64})", source)[1]
    sda = re.search(r"sda_base: (0x[0-9A-F]+)", source)[1]
    sda2 = re.search(r"sda2_base: (0x[0-9A-F]+)", source)[1]
    (WS / "build/wsports.yml").write_text(f"""\
schema_version: 1
workspace_root: ..

project:
  id: wsports-sp2e01
  display_name: Wii Sports
  game_id: SP2E01
  region: E

memory:
  base: 0x80000000
  size: 0x01800000
  sda_base: {sda}
  sda2_base: {sda2}

inputs:
  dol:
    path: {dol}
    sha256: {sha}

translation:
  entry_points:
    - 0x80006310
  function_map:
    path: {(ROOT / 'projects/wsports/MAP.txt').as_posix()}
  allow_unsupported_instructions: true

runtime:
  native_registration_root: build/wiicompiled-fpscr/runtime/src
  native_abi_directories:
    - build/wiicompiled-fpscr/runtime/src/hle/gx

output:
  root: private/self-build/translation
  functions: functions
  runtime_config: RuntimeConfig.h
  data_initializer: data_sections_init.cpp
  base_manifest: base/base_manifest.json
""", newline="\n")


def fit_link():
    # This game has no THP video, and that decoder was the only user of libjpeg.
    path = WS / "switch/cmake/GraphicsLink.cmake"
    text = path.read_text()
    path.unlink()
    if "jpeg expat" not in text:
        sys.exit("GraphicsLink.cmake: jpeg not found")
    # These guest symbols are Mario Kart's natives; at this game's addresses they are other functions.
    # This game's own: platform/switch/wsports_natives.cpp (__ieee754_sqrt and sqrt).
    text, count = re.subn(r"set\(KARTPAD_GUEST_WRAP_SYMBOLS\n.*?\)\n",
                          "set(KARTPAD_GUEST_WRAP_SYMBOLS func_800D1D7C func_800D1FC8)\n", text, count=1, flags=re.S)
    if not count:
        sys.exit("GraphicsLink.cmake: wrap list not found")
    # curl: the players menu looks for a newer version (wsports_update.cpp).
    path.write_text(text.replace("jpeg expat", "curl expat"), newline="\n")


def own_sd_folder():
    # KartPadNX and this game can share a card: nothing here may touch sdmc:/switch/kartpad.
    roots = [WS / "switch/src", WS / "switch/deko", WS / "build/wiicompiled-fpscr/runtime/src",
             WS / "build/wiicompiled-fpscr/runtime/include"]
    roots += [WS / "build/wiicompiled-fpscr/aurora-main/lib", WS / "switch/cmake"]
    for root in roots:
        for path in root.rglob("*"):
            if path.suffix not in (".cpp", ".c", ".h", ".hpp", ".inc", ".cmake") or not path.is_file():
                continue
            data = path.read_bytes()
            if b"/switch/kartpad" in data:
                path.unlink()  # may be a hard link into the toolkit
                path.write_bytes(data.replace(b"/switch/kartpad", b"/switch/wiisports"))
    # Mario Kart's recorded pipelines would only waste the boot prewarm; this game records its own.
    for name in ("initial_pipeline_cache.db", "initial_pipeline_cache.id"):
        (WS / "private/deko-training" / name).unlink(missing_ok=True)


def own_transition_guard():
    # Mario Kart's guard reads its race state. Same symbol, this game's signal.
    path = WS / "switch/src/transition_guard.cpp"
    path.unlink()  # may be a hard link into the toolkit
    shutil.copy(ROOT / "platform/switch/wsports_gpu_guard.cpp", path)


GUARD_POLICY_OLD = '    const bool synchronous = kartpad_gpu_transition_guard && kartpad_gpu_transition_guard() != 0;\n    if (synchronous != R.synchronous)\n'
GUARD_POLICY_NEW = "    const bool synchronous = kartpad_gpu_transition_guard && kartpad_gpu_transition_guard() != 0;\n    // It turns on at once, because the copy burst runs inside one long frame. It turns off only\n    // between frames, so a frame's tail is not left half synchronous.\n    static uint64_t policyFrame = 0;\n    if (!synchronous && R.synchronous && R.frame == policyFrame) return R.synchronous;\n    policyFrame = R.frame;\n    if (synchronous != R.synchronous)\n"


def guard_policy_between_frames():
    path = WS / "switch/deko/backend_commands.cpp"
    text = path.read_text()
    if text.count(GUARD_POLICY_OLD) != 1:
        sys.exit("backend_commands.cpp: guard policy not found")
    path.unlink()  # may be a hard link into the toolkit
    path.write_text(text.replace(GUARD_POLICY_OLD, GUARD_POLICY_NEW, 1), newline="\n")


def idle_before_unmapping():
    # This game's scene changes free memory blocks outside any guard window. Unmapping one with the
    # GPU still running is what the guard's own wait exists to prevent, so it now always waits.
    path = WS / "switch/deko/memory.cpp"
    text = path.read_text()
    old = '    if (R.synchronous && (!s.retired.empty() || !s.retiredBlocks.empty())) dkQueueWaitIdle(R.queue);\n'
    new = '    if (!s.retiredBlocks.empty() || (R.synchronous && !s.retired.empty())) dkQueueWaitIdle(R.queue);\n'
    if text.count(old) != 1:
        sys.exit("memory.cpp: idle wait not found")
    path.unlink()  # may be a hard link into the toolkit
    path.write_text(text.replace(old, new, 1), newline="\n")


def hold_joycons_upright():
    # The toolkit holds single Joy-Cons sideways, a Wii Remote is upright. HID rotates buttons and
    # sensors with this setting, so it must not change under wsports_wiimote.cpp.
    path = WS / "switch/src/input_switch.cpp"
    text = path.read_text()
    old = "hidSetNpadJoyHoldType(HidNpadJoyHoldType_Horizontal);"
    if text.count(old) != 1:
        sys.exit("input_switch.cpp: hold type not found")
    path.unlink()  # may be a hard link into the toolkit
    path.write_text(text.replace(old, "hidSetNpadJoyHoldType(HidNpadJoyHoldType_Vertical);"), newline="\n")


ICON_CROP_OLD = "  // (MKW's DOF chain), so keep those full-target. Exact copies have a closed, crop-safe footprint.\n  if (samplingPlan.needsConversion ||\n      samplingPlan.needsShaderSampling ||\n      targetSize.width == 0"
ICON_CROP_NEW = '  // (MKW\'s DOF chain), so keep those full-target. Exact copies have a closed, crop-safe footprint.\n  // Wii Sports\' 128x128 copies are converted but read nothing else, and they come by the hundred:\n  // a full 939x528 snapshot for each is what the failing bursts are made of.\n  static const bool cropIcons = !kartpad_opt || kartpad_opt("wsports_icon_crop", 1) != 0;\n  const bool iconCopy = cropIcons && targetSize.width != 0 && targetSize.height != 0 &&\n      std::abs(sourceRect.z() * 640.0f / static_cast<float>(targetSize.width) - 128.0f) < 1.0f &&\n      std::abs(sourceRect.w() * 528.0f / static_cast<float>(targetSize.height) - 128.0f) < 1.0f;\n  if ((!iconCopy && (samplingPlan.needsConversion || samplingPlan.needsShaderSampling)) ||\n      targetSize.width == 0'


def crop_icon_snapshots():
    path = WS / "build/wiicompiled-fpscr/aurora-main/lib/gfx/common.cpp"
    text = path.read_bytes().decode("utf8", "surrogateescape")
    crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")
    if text.count(ICON_CROP_OLD) != 1:
        sys.exit("common.cpp: snapshot rectangle not found")
    text = text.replace(ICON_CROP_OLD, ICON_CROP_NEW, 1)
    declaration = 'extern "C" int kartpad_opt(const char* key, int fallback) __attribute__((weak));\n\n'
    text = text.replace("namespace aurora::gfx {\n", declaration + "namespace aurora::gfx {\n", 1)
    path.unlink()  # may be a hard link into the toolkit
    path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf8", "surrogateescape"))


SUBMIT_RETRY_EDITS = [('#include <switch/result.h>\n', '#include <switch/result.h>\nextern \"C\" {\n#include <switch/kernel/svc.h>\n}\n'), ('extern "C" Result __wrap_nvGpuChannelAppendEntry(', '// 2348-0006 is a timeout on the submission, not a reported channel fault (error_info has nothing).\n// libnx keeps the entries when it fails, so waiting for the GPU to drain and trying again is safe;\n// a channel that is really dead keeps failing and reaches the abort as before.\ntemplate <typename Submit>\nstatic Result retry_while_busy(Submit submit) {\n    constexpr Result kTimeout = MAKERESULT(348, 6);\n    Result result = submit();\n    int tries = 0;\n    for (; result == kTimeout && tries < 400; ++tries) {\n        svcSleepThread(5\'000\'000);\n        result = submit();\n    }\n    if (tries != 0) std::fprintf(stderr, "[gpu-submit] retried %d times: rc=0x%08x\\n", tries, result);\n    return result;\n}\n\nextern "C" Result __wrap_nvGpuChannelAppendEntry('), ('    const Result result = __real_nvGpuChannelAppendEntry(channel, address, words, flags, threshold);\n    if (R_FAILED(result)) report_failure("append", channel, result, address, words, flags, threshold);\n', '    const Result result = retry_while_busy([&] {\n        return __real_nvGpuChannelAppendEntry(channel, address, words, flags, threshold);\n    });\n    if (R_FAILED(result)) report_failure("append", channel, result, address, words, flags, threshold);\n'), ('    const Result result = __real_nvGpuChannelKickoff(channel);\n    if (R_FAILED(result)) report_failure("kickoff", channel, result);\n', '    const Result result = retry_while_busy([&] { return __real_nvGpuChannelKickoff(channel); });\n    if (R_FAILED(result)) report_failure("kickoff", channel, result);\n')]


def retry_timed_out_submissions():
    path = WS / "switch/src/gpu_submit_diagnostics.cpp"
    raw = path.read_bytes().decode("utf8", "surrogateescape")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for old, new in SUBMIT_RETRY_EDITS:
        if text.count(old) != 1:
            sys.exit("gpu_submit_diagnostics.cpp: expected text not found")
        text = text.replace(old, new, 1)
    path.unlink()  # may be a hard link into the toolkit
    path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf8", "surrogateescape"))


def enable_pass_capture():
    # deko-capture.flag on the card: dump every render pass of the frames kartpad_capture_arm() picks,
    # with the textures each pass reads. Without the flag nothing runs.
    path = WS / "switch/deko/device.cpp"
    text = path.read_text()
    text, count = re.subn(r"bool capture_frame\(\) \{\n#ifndef COS_DK_DEBUG_LIB.*?#endif\n\}\n", """\
static std::atomic<uint64_t> g_captureAt{0};
static bool capture_enabled() {
    static const bool enabled = [] {
        FILE* flag = fopen("sdmc:/switch/wiisports/deko-capture.flag", "rb");
        if (!flag) return false;
        fclose(flag);
        mkdir("sdmc:/switch/wiisports/Logs", 0777);
        mkdir("sdmc:/switch/wiisports/Logs/deko-capture", 0777);
        dklog("pixel capture armed by the game's own copies");
        return true;
    }();
    return enabled;
}
bool capture_frame() { return capture_enabled() && R.frame + 1 == g_captureAt.load(std::memory_order_relaxed); }
extern "C" void kartpad_capture_arm() {
    if (capture_enabled()) g_captureAt.store(R.frame + 3, std::memory_order_relaxed);
}
""", text, count=1, flags=re.S)
    if not count:
        sys.exit("device.cpp: capture_frame not found")
    for old, new in (("if (count >= 12 && !finalImage) return;", "if (count >= 96 && !finalImage) return;"),
                     ("(width + 319) / 320", "(width + 639) / 640"),
                     ('#include <cstdio>\n', '#include <atomic>\n#include <cstdio>\n')):
        if old not in text:
            sys.exit(f"device.cpp: {old!r} not found")
        text = text.replace(old, new, 1)
    path.unlink()  # may be a hard link into the toolkit
    path.write_text(text, newline="\n")


def log_copy_misses():
    # Lab: a screen-sized texture that finds no EFB copy, with the copies that exist at that moment.
    path = WS / "build/wiicompiled-fpscr/aurora-main/lib/gx/gx.cpp"
    text = path.read_text()
    old = "  // A guest allocation can be recycled while an old GPU-only EFB copy still exists.\n  return nullptr;\n"
    new = """  {
    static int reported = 0;
    if (obj.width() >= 150 && obj.height() >= 100 && obj.height() != 112 && reported < 40) {
      ++reported;
      std::fprintf(stderr, "[copy-miss] data=%p %ux%u fmt=%d cached=%zu live=%zu\\n", obj.data, (unsigned)obj.width(),
                   (unsigned)obj.height(), (int)obj.format(), g_gxState.copyTextureCache.size(),
                   g_gxState.copyTextures.size());
      int shown = 0;
      for (const auto& [dest, ref] : g_gxState.copyTextures) {
        if (ref.width >= 100 && shown++ < 8) {
          std::fprintf(stderr, "[copy-miss]   live %p %ux%u fmt=%d\\n", dest, ref.width, ref.height, (int)ref.format);
        }
      }
    }
  }
""" + old
    if old not in text:
        sys.exit("gx.cpp: copy lookup not found")
    text = text.replace(old, new, 1)
    head = "void evict_copy_texture(const void* dest) noexcept {"
    if head not in text:
        sys.exit("gx.cpp: evict_copy_texture not found")
    text = text.replace(head, head + r"""
  {
    static int evicted = 0;
    if (evicted < 60 && g_gxState.copyTextures.contains(dest)) {
      ++evicted;
      const auto& ev = g_gxState.copyTextures.find(dest)->second;
      std::fprintf(stderr, "[copy-evict] %p %ux%u fmt=%d\n", dest, ev.width, ev.height, (int)ev.format);
    }
  }""", 1)
    path.unlink()  # may be a hard link into the toolkit
    path.write_text("#include <cstdio>\n" + text, newline="")


def refresh_changed_sources():
    # The working copy is rebuilt from hard links that keep the toolkit's old dates, so a file put
    # back as it was looks older than its object and ninja skips it. Date what really changed.
    roots = ["switch/src", "switch/deko", "switch/cmake", "build/wiicompiled-fpscr/aurora-main/lib",
             "build/wiicompiled-fpscr/runtime/src", "build/wiicompiled-fpscr/runtime/include"]
    record = ROOT / "work/switch/stage-hashes.json"
    old = json.loads(record.read_text()) if record.exists() else {}
    new = {}
    for root in roots:
        for path in (WS / root).rglob("*"):
            if path.is_file():
                new[path.relative_to(WS).as_posix()] = hashlib.sha1(path.read_bytes()).hexdigest()
    changed = [name for name, digest in new.items() if old.get(name) != digest] if old else []
    for name in changed:
        os.utime(WS / name)
    record.write_text(json.dumps(new))
    print(f"{len(changed)} sources changed")


def native_shader_modules():
    # KartPadNX a251f53 (Kawaii): WGSL modules and render pipelines are the deko3d backend's own
    # handles, no Dawn objects (Dawn's WGSL parse cost ~3 ms per module here, run65). Same base as
    # our toolkit (014cd11); this game's only compute pipeline, depth peek, is compiled out under deko.
    if "kd::modules[h]" in (WS / "switch/deko/backend_pipelines.cpp").read_text(encoding="utf8"):
        print("native shader modules: already in this toolkit")
        return
    import subprocess
    for name in ("backend_internal.h", "backend_objects.cpp", "backend_pipelines.cpp"):
        path = WS / "switch/deko" / name
        data = path.read_bytes()
        path.unlink()  # may be a hard link into the toolkit
        path.write_bytes(data)
    subprocess.run(["patch", "-p1", "--forward", "-i", str(ROOT / "scripts/deko_native_modules.patch")],
                   cwd=WS, check=True)


def live_core_split():
    import subprocess
    subprocess.run([sys.executable, str(ROOT / "scripts/live_core_split.py"), str(WS / "switch/src/perf_switch.cpp")],
                   check=True)


def wsports_disc_gate():
    import subprocess
    subprocess.run([sys.executable, str(ROOT / "scripts/wsports_disc_gate.py"), str(WS), str(ROOT)], check=True)


def banner_diag():
    # perf.cfg wsports_banner_diag 1: where the boxing banners are lost (scripts/banner_diag_edits.py).
    from banner_diag_edits import AURORA_EDITS, apply
    apply(WS / "build/wiicompiled-fpscr/aurora-main/lib/gx/gx.cpp", AURORA_EDITS, "gx.cpp")


fit_fullapp()
fit_link()
own_transition_guard()
enable_pass_capture()
log_copy_misses()
guard_policy_between_frames()
idle_before_unmapping()
hold_joycons_upright()
crop_icon_snapshots()
retry_timed_out_submissions()
native_shader_modules()
live_core_split()
wsports_disc_gate()
banner_diag()
own_sd_folder()
write_manifest()
refresh_changed_sources()
print("toolkit fitted")
