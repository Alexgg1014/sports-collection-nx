#!/usr/bin/env python3
"""Adapt the freshly re-keyed runtime to Wii Sports Resort. Run once, right after rekey.py.

Template: Wii Sports-NX's post_rekey.py, with its addresses moved to this game by scripts/port_from_ws.py.
ResortCompiled's hooks are PAL (RZTP01); scripts/pal_to_pack.py gives the pack's.

Every edit must match: a change upstream or in rekey.py stops the build here instead of
silently leaving Mario Kart behaviour in the game.
"""
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = Path(os.environ.get("WSPORTS_RUNTIME", ROOT / "runtime/wsports"))
SRC = RUNTIME / "src"
WSNX = Path(os.environ.get("WSNX", "D:/XboxGames/Switch/WiiSports-NX"))  # read only
RC_PATCHES = WSNX / "external/resortcompiled/patches/runtime-wsr"
DOL = (ROOT / "work/extracted/sys/main.dol").read_bytes()

R13 = 0x806FA6C0
SWITCH = os.environ.get("WSPORTS_TARGET") == "switch"
TITLE_CODE_RESORT = "0x525A5450"  # what rekey.py writes in place of RMCP
TITLE_CODE_PACK = "0x53503245"  # SP2E: the pack disc. For a PAL disc ResortCompiled's RZTP is already right.


def word(addr):
    offs = struct.unpack(">18I", DOL[:0x48])
    addrs = struct.unpack(">18I", DOL[0x48:0x90])
    sizes = struct.unpack(">18I", DOL[0x90:0xD8])
    for i in range(7):
        if sizes[i] and addrs[i] <= addr < addrs[i] + sizes[i]:
            return struct.unpack(">I", DOL[offs[i] + addr - addrs[i]:offs[i] + addr - addrs[i] + 4])[0]
    raise ValueError(f"{addr:#x} is not code")


def edit(path, *pairs):
    """Replace (old, new) pairs in a source file, failing if any old text is missing."""
    p = SRC / path
    text = p.read_text(errors="surrogateescape")
    for old, new in pairs:
        if old not in text:
            sys.exit(f"{path}: expected text not found: {old!r}")
        text = text.replace(old, new)
    p.write_text(text, errors="surrogateescape", newline="")


def edit_re(path, pattern, new, flags=re.M):
    p = SRC / path
    text, count = re.subn(pattern, new, p.read_text(errors="surrogateescape"), flags=flags)
    if not count:
        sys.exit(f"{path}: pattern not found: {pattern!r}")
    p.write_text(text, errors="surrogateescape", newline="")


def apply_resort_patches():
    """ResortCompiled fixes whose context survives re-keying for another game."""
    tool = shutil.which("patch") or r"C:\Program Files\Git\usr\bin\patch.exe"
    # KartPadNX rewrote gx_dl.cpp and gx_texture.cpp, so 0020 and the texture half of 0012 are
    # ported by hand: port_resort_gx_fixes().
    # 0004: Resort asks whether the MotionPlus movie was watched and would exec sys/mpls_movie/player.dol.
    numbers = ("0001", "0003", "0004", "0006", "0007", "0012", "0021") if SWITCH else ("0001", "0003", "0004", "0006", "0007", "0012", "0020", "0021")
    skipped = ("a/tests/", "a/src/hle/gx/gx_texture.cpp") if SWITCH else ("a/tests/",)
    for number in numbers:
        patch = next(RC_PATCHES.glob(f"{number}-*.patch"))
        text = patch.read_text(errors="surrogateescape")
        sections = re.split(r"(?m)^(?=(?:diff [^\n]*\n)?--- )", text)
        kept = "".join(x for x in sections if not any(s in "".join(x.splitlines(True)[:2]) for s in skipped))
        result = subprocess.run([tool, "-p1", "--forward", "--no-backup-if-mismatch", "-r", "-"], input=kept,
                                cwd=RUNTIME, capture_output=True, text=True, errors="surrogateescape")
        if result.returncode != 0:
            sys.exit(f"{patch.name} did not apply:\n{result.stdout}{result.stderr}")


def adapt_addresses():
    # Hooks ResortCompiled wrote with Resort addresses.
    edit("resort_ipl_rom.cpp", ("PPC_NATIVE_OVERRIDE(8004D4A0, OSReadROM_HLE", "PPC_NATIVE_OVERRIDE(80053EB0, OSReadROM_HLE"))
    edit("resort_sensor_bar.cpp", ("PPC_NATIVE_OVERRIDE(80022F30, WPADSetSensorBarPower_HLE",
                                   "PPC_NATIVE_OVERRIDE(80022FE0, WPADSetSensorBarPower_HLE"))
    # SCFindBoolItem(0x24) and OSExec of the movie player (pack: same code, checked with dolpeek.py).
    edit("resort_wsr_boot.cpp", ("PPC_NATIVE_OVERRIDE(80054320, SCGetMplsMovieWatched_HLE", "PPC_NATIVE_OVERRIDE(8005AD30, SCGetMplsMovieWatched_HLE"),
         ("PPC_NATIVE_OVERRIDE_VOID(80048DF0, OSLaunchDol_HLE", "PPC_NATIVE_OVERRIDE_VOID(8004F800, OSLaunchDol_HLE"))

    # OSInit: lis 0x807F / addi -13320 (Wii Sports: lis 0x8051 / addi 0x1118).
    edit("system_bridge.cpp", ("kMem1ArenaLoDefault = 0x80399180u", "kMem1ArenaLoDefault = 0x807ecbf8u"))

    # The disc's TMD asks for IOS56. OSInit compares both low-memory copies, so only agreement matters.
    edit("system_bridge.cpp",
         ("boots under IOS55 (TMD system version 0x0000000100000037)", "boots under IOS56 (TMD system version 0x0000000100000038)"),
         ("0x0037161Fu;  // name kept for the MKW code below: IOS55 v5663", "0x0038161Eu;  // name kept for the MKW code below: IOS56"))

    # EGG::TaskThread in this DOL keeps the current job at +0x4C and the done queue at +0x58
    # (801C2D68: stw r30,0x4C(r29) / lwz r3,0x58(r29)); Mario Kart's, which task_thread.cpp mirrors,
    # has them at +0x48 / +0x54. With MKW's offsets the first scene's boot task replied to queue 0x40,
    # the scene waited for that reply forever and the console showed black at 60 FPS (runs 2-4).
    edit("hle/task_thread.cpp",
         ("constexpr uint32_t kTaskCurrentJobOffset = 0x48u;", "constexpr uint32_t kTaskCurrentJobOffset = 0x4Cu;"),
         ("constexpr uint32_t kTaskDoneQueueOffset = 0x54u;", "constexpr uint32_t kTaskDoneQueueOffset = 0x58u;"))

    for path in list(SRC.rglob("*.cpp")) + list(SRC.rglob("*.h")):
        text = path.read_text(errors="surrogateescape")
        if TITLE_CODE_RESORT in text:
            path.write_text(text.replace(TITLE_CODE_RESORT, TITLE_CODE_PACK), errors="surrogateescape", newline="")


def adapt_rfl():
    # RFLiGetWorking: lwz rX,sda(r13) ... lwz r3,flag(rX). Its offset depends on the library version.
    code = [word(0x800FF930 + i * 4) for i in range(7)]
    first = next(w for w in code if w >> 26 == 32 and (w >> 16) & 31 == 13)
    reg = (first >> 21) & 31
    second = next(w for w in code if w >> 26 == 32 and (w >> 16) & 31 == reg and w != first)
    sda = first & 0xFFFF
    sda = sda - 0x10000 if sda & 0x8000 else sda
    edit_re("hle/os/os_alarm.cpp", r"kWorkingFlagOffset = 0x[0-9a-f]+u", f"kWorkingFlagOffset = {second & 0xFFFF:#x}u")
    edit_re("hle/os/os_alarm.cpp", r"kRflManagerPtrAddr = 0x[0-9A-F]+u", f"kRflManagerPtrAddr = 0x{R13 + sda:08X}u")


def disable_mario_kart_features():
    # Music ducking needs C++/WinRT and reads Mario Kart's sound manager.
    edit("music_attenuation.cpp", ("#if defined(_WIN32)", "#if 0"),
         ("void TickGuest() noexcept {\n", "void TickGuest() noexcept {\n    return;\n"))

    # Screen records and node lists at Mario Kart addresses.
    edit("dynamic_aspect.cpp",
         ("void ApplyEggScreenRecords(uint32_t surfaceWidth, uint32_t surfaceHeight) {\n",
          "void ApplyEggScreenRecords(uint32_t surfaceWidth, uint32_t surfaceHeight) {\n"
          "    (void)surfaceWidth; (void)surfaceHeight;\n    return;\n"),
         ("void AssertMkwOffscreenScreenBypass() {\n", "void AssertMkwOffscreenScreenBypass() {\n    return;\n"))

    # The startup cover waits for Mario Kart's strap scene; this game draws its own.
    edit("settings_overlay.cpp",
         ("g_strapInputAccepted.store(false, std::memory_order_relaxed);", "g_strapInputAccepted.store(true, std::memory_order_relaxed);"),
         ("g_startupDismissFrame.store(UINT64_MAX, std::memory_order_relaxed);", "g_startupDismissFrame.store(0, std::memory_order_relaxed);"))


def adapt_gx():
    # EGG::ProcessMeter arms a breakpoint each frame; Aurora has no GP FIFO, so it never fires.
    edit_re("hle/gx/gx_fatal_stubs.cpp", r"^GX_FATAL_STUB\((?:800395e0|80039630|800396d0|8003ee90),.*\n", "")
    (SRC / "wsports_gx_breakpt.cpp").write_text("""\
// Wii Sports: GX FIFO breakpoints. Aurora has no GP FIFO, so the callback simply never fires.
#include <cstdint>

#include "hle_stubs.h"
#include "ppc_runtime.h"

extern "C" void GXEnableBreakPt_HLE(uint32_t) {}
PPC_NATIVE_OVERRIDE_VOID(80039630, GXEnableBreakPt_HLE, (uint32_t fifoPtr), (fifoPtr));

extern "C" void GXDisableBreakPt_HLE() {}
PPC_NATIVE_OVERRIDE_VOID(800396D0, GXDisableBreakPt_HLE, (), ());
""", newline="\n")

    # Copied GXTexObj without a host object yet (ResortCompiled 0013; its hunks name Resort addresses).
    if not SWITCH:
        edit("hle/gx/gx_texture.cpp",
             ("GXTexObj* obj = GetHostTexObj(oa); TexObjMeta& meta", "GXTexObj* obj = TryGetHostTexObj(oa); TexObjMeta& meta"),
             ("    GXInitTexObjLOD(obj, (GXTexFilter)mif", "    if (obj) GXInitTexObjLOD(obj, (GXTexFilter)mif"),
             ("    GXInitTexObjWrapMode(obj,", "    if (obj) GXInitTexObjWrapMode(obj,"),
             ("    GXInitTexObjTlut(obj, tl);", "    if (obj) GXInitTexObjTlut(obj, tl);"))

    # GX_VA_NBT aliases GX_VA_NRM: publishing it overwrites the normal's format.
    edit("hle/gx/gx_fifo.cpp", ("AuroraVtxPublishOptions{/*includeNbt=*/true,", "AuroraVtxPublishOptions{/*includeNbt=*/false,"))


def adapt_input():
    # Joy-Cons as Wii Remotes instead of KartPadNX's Classic Controllers.
    shutil.copy(ROOT / "platform/switch/wsports_wiimote.cpp", SRC / "wsports_wiimote.cpp")
    # Native sqrt through the link wrap (stage_switch.py fit_link names the symbols).
    shutil.copy(ROOT / "platform/switch/wsports_natives.cpp", SRC / "wsports_natives.cpp")
    edit("hle/input/wpad.cpp",
         # WPADInfo: dpd, speaker, attach, lowBat, nearempty (u32), then battery and led (u8).
         # Left at zero the game reads an empty battery and warns the player. Every remote has its
         # MotionPlus attached (ResortCompiled reports attach 1 and LED 1 the same way).
         ("    (void)infoPtr;\n",
          "    if (infoPtr != 0) {\n"
          "        for (uint32_t offset = 0; offset < 0x18; offset += 4) Memory::Write32(infoPtr + offset, 0);\n"
          "        Memory::Write32(infoPtr, 1);\n"
          "        Memory::Write32(infoPtr + 0x08, 1);\n"
          "        Memory::Write8(infoPtr + 0x14, 4);\n"
          "        Memory::Write8(infoPtr + 0x15, 1);\n"
          "    }\n"),
         ("    if (KartPadMobileIsControllerConnected(chan)) return CompleteWpadRequest(chan, callback, kStatusOk);\n",
          "    uint32_t deviceType = 0;\n    if (WsportsProbe(chan, &deviceType)) return CompleteWpadRequest(chan, callback, kStatusOk);\n"),
         ("extern \"C\" int32_t WPADGetInfoAsync_HLE(uint32_t chan, uint32_t infoPtr, uint32_t callback)\n",
          "extern \"C\" bool WsportsProbe(uint32_t chan, uint32_t* type);\nextern \"C\" int32_t WPADGetInfoAsync_HLE(uint32_t chan, uint32_t infoPtr, uint32_t callback)\n"),
         ("    if (KartPadMobileIsControllerConnected(chan)) {\n        if (typePtr != 0) Memory::Write32(typePtr, 2); // WPAD_DEV_CLASSIC\n",
          "    uint32_t deviceType = 0;\n    if (WsportsProbe(chan, &deviceType)) {\n        if (typePtr != 0) Memory::Write32(typePtr, deviceType);\n"),
         ('extern "C" int32_t WPADProbe_HLE(uint32_t chan, uint32_t typePtr)\n',
          'extern "C" bool WsportsProbe(uint32_t chan, uint32_t* type);\nextern "C" int32_t WPADProbe_HLE(uint32_t chan, uint32_t typePtr)\n'))


HOST_ALIAS_OLD = '    if (uint8_t* const flatBase = GuestFlat::LiveFlatGuestBase();\n        flatBase != nullptr && Memory::Contains(addr, length)) {\n        return flatBase + addr;\n    }\n'
HOST_ALIAS_NEW = '    if (uint8_t* const flatBase = GuestFlat::LiveFlatGuestBase();\n        flatBase != nullptr && Memory::Contains(addr, length)) {\n        // A range that crosses a page misses the fast path. It must still get the host alias the\n        // fast path gives: Aurora identifies EFB copies by this pointer, so a large texture read\n        // through the flat view never found its copy and sampled RAM instead.\n        uint8_t* const host = GuestFlat::HostPointer(addr);\n        if (host != nullptr && GuestFlat::HostPointer(addr + static_cast<uint32_t>(length - 1)) == host + (length - 1)) {\n            return host;\n        }\n        return flatBase + addr;\n    }\n'


DRAW_DONE_EDITS = [('extern "C" int kartpad_opt(const char* key, int fallback) __attribute__((weak));\nextern "C" void aurora_gx_worker_sync(void) __attribute__((weak));\n', '#include "guest_interrupt_context.h"\n\n// GXSetDrawDoneCallback keeps it at r13-25468.\nstatic constexpr uint32_t kGxDrawDoneCallbackAddr = 0x806F658Cu;\n\nextern "C" int kartpad_opt(const char* key, int fallback) __attribute__((weak));\nextern "C" void aurora_gx_worker_sync(void) __attribute__((weak));\n'), ('    GX__FinishInterruptHandler_8003b470();\n}\nPPC_NATIVE_OVERRIDE_VOID(8003b0f0, GX__DrawDone_8003b0f0, (), ());\n', "    GX__FinishInterruptHandler_8003b470();\n    // The finish interrupt's other half. EGG::AsyncDisplay rotates its XFBs here; without it the\n    // game finds no free XFB, drops the frame and clears the EFB, which reached the screen as black.\n    uint32_t callback = 0;\n    if (Memory::TryRead32(kGxDrawDoneCallbackAddr, callback) && callback != 0) {\n        GuestInterruptCallbackContext interrupt;\n        InvokeIndirectCpu(callback, interrupt.get());\n    }\n}\nPPC_NATIVE_OVERRIDE_VOID(8003b0f0, GX__DrawDone_8003b0f0, (), ());\n")] if SWITCH else [('#include "runtime_log.h"\n', '#include "runtime_log.h"\n#include "guest_interrupt_context.h"\n\n// GXSetDrawDoneCallback keeps it at r13-25468.\nstatic constexpr uint32_t kGxDrawDoneCallbackAddr = 0x806F658Cu;\n'), ('    GXDrawDone(); GX__FinishInterruptHandler_8003b470();\n', "    GXDrawDone(); GX__FinishInterruptHandler_8003b470();\n    // The finish interrupt's other half. EGG::AsyncDisplay rotates its XFBs here; without it the\n    // game finds no free XFB, drops the frame and clears the EFB, which reached the screen as black.\n    uint32_t callback = 0;\n    if (Memory::TryRead32(kGxDrawDoneCallbackAddr, callback) && callback != 0) {\n        GuestInterruptCallbackContext interrupt;\n        InvokeIndirectCpu(callback, interrupt.get());\n    }\n")]
VI_EDITS = [('static std::atomic<bool> s_presentSequenceActive{false};\n', 'static std::atomic<bool> s_presentSequenceActive{false};\nstatic Clock::time_point s_lastXfbPresent{};\n'), ('        const bool shouldPresentBlack = isBlack && frameActive;\n', '        // A game that presents through GXCopyDisp owns the screen; a retrace in the middle of its frame\n        // must not show the half-drawn EFB. VI black presents only while no copy arrives.\n        const bool copiesArriving = Clock::now() - s_lastXfbPresent < std::chrono::milliseconds(300);\n        const bool shouldPresentBlack = isBlack && frameActive && !copiesArriving;\n'), ('void VI_HLE_PresentFrame(bool presentedXfb, bool paceToRetrace) {\n', 'void VI_HLE_PresentFrame(bool presentedXfb, bool paceToRetrace) {\n    if (presentedXfb) s_lastXfbPresent = Clock::now();\n')]


def edit_normalised(path, pairs):
    p = SRC / path
    raw = p.read_text(errors="surrogateescape")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for old, new in pairs:
        if text.count(old) != 1:
            sys.exit(f"{path}: expected text not found: {old!r}")
        text = text.replace(old, new, 1)
    p.write_text(text.replace("\n", "\r\n") if crlf else text, errors="surrogateescape", newline="")


CONTROLLER_TOAST_EDITS = [('namespace settings_overlay {\n', '#if defined(__SWITCH__)\nextern "C" int WsportsToastLines(char (*lines)[64], int maxLines) __attribute__((weak));\n#endif\n\nnamespace settings_overlay {\n'), ('void Draw() noexcept {\n    const AuroraInputLock inputLock;\n', '#if defined(__SWITCH__)\n// Which controller is which player, for a few seconds after it changes (wsports_wiimote.cpp).\nstatic void DrawControllerToast() {\n    char lines[5][64];\n    const int count = WsportsToastLines ? WsportsToastLines(lines, 5) : 0;\n    if (count == 0) return;\n    const ImGuiIO& io = ImGui::GetIO();\n    ImGui::SetNextWindowPos(ImVec2(io.DisplaySize.x * 0.5f, 12.0f), ImGuiCond_Always, ImVec2(0.5f, 0.0f));\n    ImGui::SetNextWindowBgAlpha(0.7f);\n    constexpr ImGuiWindowFlags kFlags = ImGuiWindowFlags_AlwaysAutoResize | ImGuiWindowFlags_NoDecoration |\n                                        ImGuiWindowFlags_NoFocusOnAppearing | ImGuiWindowFlags_NoInputs |\n                                        ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoNav |\n                                        ImGuiWindowFlags_NoSavedSettings;\n    if (ImGui::Begin("Controller Toast", nullptr, kFlags)) {\n        for (int i = 0; i < count; ++i) ImGui::TextUnformatted(lines[i]);\n    }\n    ImGui::End();\n}\n#endif\n\nvoid Draw() noexcept {\n    const AuroraInputLock inputLock;\n'), ('    DrawFpsOverlay();\n#if defined(__SWITCH__)\n    DrawProfilingStatus();\n', '    DrawFpsOverlay();\n#if defined(__SWITCH__)\n    DrawControllerToast();\n    DrawProfilingStatus();\n')]


# The player menu (wsports_wiimote.cpp, OpenPlayerMenu), drawn in the middle of the screen while it is open.
CONTROLLER_TOAST_EDITS += [
    ('#if defined(__SWITCH__)\n// Which controller is which player, for a few seconds after it changes',
     '#if defined(__SWITCH__)\nextern "C" int WsportsMenuLines(char (*lines)[64], int maxLines) __attribute__((weak));\n\n'
     'static void DrawPlayerMenu() {\n'
     '    char lines[12][64];\n'
     '    const int count = WsportsMenuLines ? WsportsMenuLines(lines, 12) : 0;\n'
     '    if (count == 0) return;\n'
     '    const ImGuiIO& io = ImGui::GetIO();\n'
     '    ImGui::SetNextWindowPos(ImVec2(io.DisplaySize.x * 0.5f, io.DisplaySize.y * 0.5f), ImGuiCond_Always, ImVec2(0.5f, 0.5f));\n'
     '    ImGui::SetNextWindowBgAlpha(0.85f);\n'
     '    constexpr ImGuiWindowFlags kFlags = ImGuiWindowFlags_AlwaysAutoResize | ImGuiWindowFlags_NoDecoration |\n'
     '                                        ImGuiWindowFlags_NoFocusOnAppearing | ImGuiWindowFlags_NoInputs |\n'
     '                                        ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoNav |\n'
     '                                        ImGuiWindowFlags_NoSavedSettings;\n'
     '    if (ImGui::Begin("Player Menu", nullptr, kFlags)) {\n'
     '        ImGui::SetWindowFontScale(1.5f);\n'
     '        for (int i = 0; i < count; ++i) {\n'
     '            if (i == 0 || i >= count - 2) ImGui::TextColored(ImVec4(0.55f, 0.8f, 1.0f, 1.0f), "%s", lines[i]);\n'
     '            else ImGui::TextUnformatted(lines[i]);\n'
     '        }\n'
     '    }\n'
     '    ImGui::End();\n'
     '}\n'
     '#endif\n\n'
     '#if defined(__SWITCH__)\n// Which controller is which player, for a few seconds after it changes'),
    ('    DrawControllerToast();\n', '    DrawControllerToast();\n    DrawPlayerMenu();\n'),
]

KEEP_FLUSHED_COPIES_EDITS = [('#include <map>\n', '#include <cstdlib>\n#include <cstring>\n#include <map>\n'), ('void RememberEfbCopyDestination(uint32_t addr, uint32_t size) {\n', '// RAM under a small copy, sampled. Copies stay GPU-only, so these bytes change only if the CPU writes\n// there. The Mii icon code flushes its finished copies; retiring them on that flush left the HUD\n// sampling empty RAM.\nconstexpr uint32_t kSampledCopyBytes = 0x20000;\nstd::map<uint32_t, uint64_t> g_efbCopySamples;\n\nuint64_t SampleCopyRam(uint32_t canonical, uint32_t size) {\n    // Word by word through the guest address: a copy can straddle two host mappings (bowling\'s Mii\n    // textures cross 0x92000000), and one host pointer for the whole range faulted past the first.\n    const uint32_t guest = canonical | 0x80000000u;\n    uint64_t hash = size;\n    const uint32_t step = std::max<uint32_t>(size / 64, 4) & ~3u;\n    for (uint32_t offset = 0; offset + 4 <= size; offset += step) {\n        uint32_t word = 0;\n        if (!Memory::TryRead32(guest + offset, word)) return 0;\n        hash = (hash ^ word) * 1099511628211ull;\n    }\n    return hash;\n}\n\nvoid RememberEfbCopyDestination(uint32_t addr, uint32_t size) {\n'), ('    g_efbCopyDestinations[CanonicalizeGxMainRamAddress(addr)] = size;\n', '    g_efbCopyDestinations[CanonicalizeGxMainRamAddress(addr)] = size;\n    if (size <= kSampledCopyBytes) {\n        g_efbCopySamples[CanonicalizeGxMainRamAddress(addr)] = SampleCopyRam(CanonicalizeGxMainRamAddress(addr), size);\n    }\n'), ('            retired.push_back(it->first);\n            it = g_efbCopyDestinations.erase(it);\n', '            const auto sampled = g_efbCopySamples.find(it->first);\n            if (sampled != g_efbCopySamples.end()) {\n                if (sampled->second == SampleCopyRam(it->first, it->second)) {\n                    ++it;\n                    continue;\n                }\n                g_efbCopySamples.erase(sampled);\n            }\n            retired.push_back(it->first);\n            it = g_efbCopyDestinations.erase(it);\n')]

# Toolkit 0.5.0 counts copy destinations per 64 KiB bucket (upstream e9fa260): same edits, new anchors.
KEEP_FLUSHED_COPIES_EDITS[2] = (
    '        it->second = size;\n    }\n',
    '        it->second = size;\n    }\n'
    '    if (size <= kSampledCopyBytes) {\n'
    '        g_efbCopySamples[canonical] = SampleCopyRam(canonical, size);\n'
    '    } else {\n'
    '        g_efbCopySamples.erase(canonical);\n'
    '    }\n')
KEEP_FLUSHED_COPIES_EDITS[3] = tuple(
    s.replace('            it = g_efbCopyDestinations.erase(it);\n',
              '            CountEfbCopyBucketsLocked(it->first, it->second, -1);\n'
              '            it = g_efbCopyDestinations.erase(it);\n')
    for s in KEEP_FLUSHED_COPIES_EDITS[3])
STALL_ABORT_EDITS = [('        nextStallLog = now + 5 * kStallLogNs;\n', "        nextStallLog = now + 5 * kStallLogNs;\n        // Stuck for good: a crash report names what every thread is waiting on, a frozen game does not.\n        if (now - start > 15'000'000'000ull) std::abort();\n")]


NO_AUX_EDITS = [('namespace {\nconstexpr uint32_t kDefaultSampleRate = 32000u;\n', 'extern "C" int kartpad_opt(const char* key, int fallback) __attribute__((weak));\n\nnamespace {\nconstexpr uint32_t kDefaultSampleRate = 32000u;\n'), ('                OsHostThread::IlScope interruptLock;\n                Memory::TryWrite32(kAICallbackBusyAddr, 1);\n', '                OsHostThread::IlScope interruptLock;\n                // Reverb is what sprays floats over guest memory in this game: its delay lines write\n                // through state that is already wrong. Without aux callbacks __AXProcessAux skips it.\n                {\n                    static const bool noAux = !kartpad_opt || kartpad_opt("wsports_no_aux", 1) != 0;\n                    if (noAux) {\n                        Memory::TryWrite32(0x806F68B8u, 0);  // AXRegisterAuxACallback\n                        Memory::TryWrite32(0x806F68B4u, 0);  // B\n                        Memory::TryWrite32(0x806F68B0u, 0);  // C\n                    }\n                }\n                Memory::TryWrite32(kAICallbackBusyAddr, 1);\n')]


THREAD_DUMP_EDITS = [('uint32_t GuestFiberManager::s_currentGuestThread = 0;\n', 'uint32_t GuestFiberManager::s_currentGuestThread = 0;\n\nvoid GuestFiberManager::DumpThreads() {\n    std::unique_lock<std::mutex> lock(s_mutex, std::try_to_lock);\n    std::fprintf(stderr, "[threads] current 0x%08x\\n", s_currentGuestThread);\n    for (const auto& [addr, fiber] : s_fibers) {\n        if (fiber.terminated || addr == 0) continue;\n        uint32_t state = 0, queue = 0, sp = fiber.cpuContext.gpr[1];\n        Memory::TryRead32(addr + 0x2C8u, state);\n        Memory::TryRead32(addr + 0x2DCu, queue);\n        char line[256];\n        int n = std::snprintf(line, sizeof(line), "[threads] 0x%08x state %u queue 0x%08x lr 0x%08x sp 0x%08x:", addr,\n                              state >> 16, queue, fiber.cpuContext.lr, sp);\n        for (int depth = 0; depth < 12 && n > 0 && n < 240; ++depth) {\n            uint32_t next = 0, ret = 0;\n            if (!Memory::TryRead32(sp, next) || next == 0 || !Memory::TryRead32(next + 4, ret)) break;\n            n += std::snprintf(line + n, sizeof(line) - n, " %08x", ret);\n            sp = next;\n        }\n        std::fprintf(stderr, "%s\\n", line);\n    }\n}\n\nextern "C" void WsportsDumpGuestThreads() { GuestFiberManager::DumpThreads(); }\n')]
THREAD_DUMP_HEADER = ('    static bool IsInitialized();\n', "    static bool IsInitialized();\n\n    // Log every guest thread with its stack's return addresses.\n    static void DumpThreads();\n")
THREAD_DUMP_VI = ('void VI_HLE_SetXfbReady(uint32_t xfbAddr) {\n', 'extern "C" int64_t WsportsMsSinceXfbPresent() {\n    return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - s_lastXfbPresent).count();\n}\n\nvoid VI_HLE_SetXfbReady(uint32_t xfbAddr) {\n')


SND_HOST_EDITS = [('    if (!MemoryInline::TryReadGuestScalar(entry, insn) || insn != kSoundThreadEntryInsn) {\n', '    // Same function, a bigger stack frame in this game. Off until tested: Mario Kart has only ever\n    // run the hosted path, and the rest of its assumptions are unproven here.\n    const bool thisGame = insn == 0u && kartpad_opt("wsports_snd_host", 0) != 0;\n    if (!MemoryInline::TryReadGuestScalar(entry, insn) ||\n        (insn != kSoundThreadEntryInsn && !(thisGame && insn == 0x9421FFE0u))) {\n')]


FIBER_EE_EDITS = [('    // Switch to the target fiber (the target fiber will load its own context)\n    SwitchHostFiber(fiberHandle);\n', '    // MSR[EE] belongs to the guest thread, but the flag lives in one host thread shared by every\n    // fiber. Without this a thread resumes with the EE of whoever ran last, and an interrupt can\n    // land inside its critical section.\n    const bool savedEe = OsHostThread::t_eeEnabled;\n    SwitchHostFiber(fiberHandle);\n    if (!OsHostThread::g_ilEnabled.load(std::memory_order_relaxed)) OsHostThread::t_eeEnabled = savedEe;\n')]


GUEST_ONLY_AUDIO_EDITS = [('void Audio_HLE_PollDeferred()\n{\n', 'extern "C" bool WsportsOnGuestThread();\n\nvoid Audio_HLE_PollDeferred()\n{\n    // Aurora calls this from its own threads while it waits for a pipeline or a frame. Mario Kart hosts\n    // its audio ticks, so there this did nothing; here it ran guest interrupt code on the frame worker,\n    // beside the guest thread and on its stack.\n    if (!WsportsOnGuestThread()) return;\n')]
GUEST_ONLY_MAIN_EDITS = [('namespace {\n\n// Defined below, beside the fatal-log machinery.\n', 'extern "C" bool WsportsOnGuestThread();\n\nnamespace {\n\n// Defined below, beside the fatal-log machinery.\n'), ('void ServiceGuestTimingDuringAuroraFrameWait() {\n', 'void ServiceGuestTimingDuringAuroraFrameWait() {\n    // Aurora calls this from its own threads while it waits for a pipeline or a frame. Mario Kart hosts\n    // its audio ticks, so there this did nothing; here it ran guest interrupt code on the frame worker,\n    // beside the guest thread and on its stack.\n    if (!WsportsOnGuestThread()) return;\n')]


def present_by_copy_disp():
    # EGG::AsyncDisplay's XFB rotation hangs on the draw-done callback (see the code comment).
    edit_normalised("hle/gx/gx_stubs.cpp", DRAW_DONE_EDITS)
    edit_normalised("hle/vi.cpp", VI_EDITS)
    if SWITCH:
        edit_normalised("settings_overlay.cpp", CONTROLLER_TOAST_EDITS)
        edit_normalised("hle/gx/gx_copy.cpp", KEEP_FLUSHED_COPIES_EDITS)
        from banner_diag_edits import LOAD_EDITS as BANNER_LOAD_EDITS
        edit_normalised("hle/gx/gx_texture.cpp", BANNER_LOAD_EDITS)
        from prof_trigger_edits import EDITS as PROF_TRIGGER_EDITS
        edit_normalised("perf_diag.cpp", PROF_TRIGGER_EDITS)
        edit_normalised("hle/audio/audio.cpp", NO_AUX_EDITS)
        edit_normalised("hle/audio/audio.cpp", GUEST_ONLY_AUDIO_EDITS)
        edit_normalised("main.cpp", GUEST_ONLY_MAIN_EDITS)
        edit_normalised("hle/os/os_host_thread.cpp", SND_HOST_EDITS)
        edit_normalised("fiber_manager.cpp", THREAD_DUMP_EDITS)
        edit_normalised("fiber_manager.cpp", FIBER_EE_EDITS)
        edit_normalised("hle/vi.cpp", [THREAD_DUMP_VI])
        edit_normalised("../include/fiber_manager.h", [THREAD_DUMP_HEADER])
        edit_normalised("hle/gx/gx_hle_thread.cpp", STALL_ABORT_EDITS)


def port_resort_gx_fixes():
    # ResortCompiled 0012: a GXTexObj the game copied out of a resource reaches GXInitTexObjLOD and
    # the like before any GXInitTexObj. The host object created there has no image and draws black.
    edit("hle/gx/gx_texture.cpp",
         ("(GXBool)m); MarkHostTexObjConstructed(oa);", "(GXBool)m); MarkHostTexObjConstructed(oa); MarkHostTexObjImageBound(oa);"),
         ("(GXBool)m, tl); MarkHostTexObjConstructed(oa);", "(GXBool)m, tl); MarkHostTexObjConstructed(oa); MarkHostTexObjImageBound(oa);"),
         ("    bool needsInit = (obj == nullptr);\n", "    bool needsInit = (obj == nullptr) || !HostTexObjHasImage(oa);\n"),
         ("            MarkHostTexObjConstructed(oa);\n            // Write through GetTexObjMeta",
          "            MarkHostTexObjConstructed(oa);\n            if (dp) MarkHostTexObjImageBound(oa);\n            // Write through GetTexObjMeta"))

    # ResortCompiled 0020: register state set by a display list must reach the HLE mirror, and a raw
    # list does not prove what the encoder holds. Mario Kart got away with both shortcuts.
    edit("hle/gx/gx_dl.cpp",
         ("    bool OnCpReg(const uint8_t*, uint8_t reg, uint32_t) { return !(reg >= 0xA0 && reg <= 0xBF); }\n"
          "    bool OnXfReg(const uint8_t*, uint32_t) { return true; }\n"
          "    bool OnIndexedXf(const uint8_t*, uint8_t, uint32_t) { return true; }\n",
          "    bool OnCpReg(const uint8_t*, uint8_t, uint32_t) { return false; }\n"
          "    bool OnXfReg(const uint8_t*, uint32_t) { return true; }\n"
          "    bool OnIndexedXf(const uint8_t*, uint8_t, uint32_t) { return false; }\n"),
         ("    bool OnCallDisplayList(uint32_t addr, uint32_t size, int depth) {\n"
          "        sawNested = true;\n"
          "        if (addr == 0 || size == 0) return true;\n"
          "        const uint8_t* nested = static_cast<const uint8_t*>(GuestToHostPtr(addr, size));\n"
          "        if (!nested) return false;\n"
          "        DlMayContainDrawVisitor child;\n"
          "        return WalkDisplayList(nested, size, child, depth + 1);\n",
          "    bool OnCallDisplayList(uint32_t, uint32_t, int) {\n"
          "        sawNested = true;\n"
          "        return false;  // Aurora cannot follow guest addresses: scan and flatten instead\n"),
         ("static bool s_appliedVtxAttrFmtValid = false;\n",
          "static bool s_appliedVtxAttrFmtValid = false;\nstatic uint32_t s_appliedVtxRowsValid = 0;  // one bit per VAT row\n"),
         ("static void InvalidateAppliedAuroraState() {\n    s_appliedVtxDescValid = false;\n",
          "static void InvalidateAppliedAuroraState() {\n    s_appliedVtxRowsValid = 0;\n    s_appliedVtxDescValid = false;\n"),
         ("    const bool hadValidState = s_appliedVtxAttrFmtValid;\n",
          "    const bool hadValidState = ((s_appliedVtxRowsValid >> fmt) & 1u) != 0;\n"),
         ("sizeof(s_appliedVtxAttrFmt[fmt]));\n    s_appliedVtxAttrFmtValid = true;\n",
          "sizeof(s_appliedVtxAttrFmt[fmt]));\n    s_appliedVtxAttrFmtValid = true;\n    s_appliedVtxRowsValid |= 1u << fmt;\n"),
         ("static void CaptureAppliedIndexedDesc() {\n", "[[maybe_unused]] static void CaptureAppliedIndexedDesc() {\n"))
    edit_re("hle/gx/gx_dl.cpp",
            r"static void SyncAppliedVtxStateFromHleReal\(\) \{\n    // skip the republish.*?\n    CaptureAppliedIndexedDesc\(\);\n\}\n",
            "static void SyncAppliedVtxStateFromHleReal() {\n"
            "    // HLE state is what the guest wants, not proof of what the encoder holds: an immediate draw\n"
            "    // expands indexed attributes, and a list publishes only its own VAT row. Reconcile at the\n"
            "    // next submission. This leaves s_appliedVtxStateMatchesHle false, which turns off every\n"
            "    // fast path that trusted the mirror.\n"
            "    s_appliedVtxDescValid = false;\n"
            "    s_appliedVtxAttrFmtValid = false;\n"
            "    s_appliedVtxRowsValid = 0;\n"
            "    s_appliedVtxStateMatchesHle = false;\n"
            "}\n", flags=re.M | re.S)
    present_by_copy_disp()
    # One guest address, one host pointer, whatever the length asked for.
    memory = SRC / "memory.cpp"
    text = memory.read_text(errors="surrogateescape")
    crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")
    if text.count(HOST_ALIAS_OLD) != 1:
        sys.exit("memory.cpp: flat fallback not found")
    text = text.replace(HOST_ALIAS_OLD, HOST_ALIAS_NEW, 1)
    memory.write_text(text.replace("\n", "\r\n") if crlf else text, errors="surrogateescape", newline="")
    # Pass capture: one stable frame each of the main menu, the Mii screens and a match. The copies
    # that identify them come from a trace of the PC build.
    signature = 'extern "C" void GX__CopyTex_8003c500(uint32_t da, uint32_t c) { GX_HLE_DEFER(GX__CopyTex_8003c500, da, c);\n'
    edit("hle/gx/gx_copy.cpp",
         (signature,
          'extern "C" void WsportsNoteEfbCopy(uint32_t width, uint32_t height);\n'
          'extern "C" void kartpad_capture_arm() __attribute__((weak));\n' + signature +
          "    WsportsNoteEfbCopy(g_texCopyState.srcWidth, g_texCopyState.srcHeight);\n"
          "    {\n"
          "        static uint32_t menu = 0, mii = 0, match = 0;\n"
          "        const uint32_t srcW = g_texCopyState.srcWidth, fmt = g_texCopyState.dstFormat;\n"
          "        const bool arm = (srcW == 640 && fmt == 0x16 && ++menu == 600) ||\n"
          "                         (srcW == 564 && fmt == 0x16 && ++mii == 180) ||\n"
          "                         (srcW == 160 && (c & 1) && ++match == 120);\n"
          "        if (arm && kartpad_capture_arm) kartpad_capture_arm();\n"
          "    }\n"))
    # The guest-side stride shadow classifies lists the same way.
    edit("hle/gx/gx_vertex.cpp",
         ("            const uint8_t reg = data[pos];\n            if (reg >= 0xA0 && reg <= 0xBF) return false;\n            pos += 5u;\n            continue;\n",
          "            return false;  // same rule as DlMayContainDrawVisitor\n"))


def copy_kartpad_mii_code():
    # The launcher's Mii conversion and database format, with its include paths made relative.
    launcher = WSNX / "external/kartpadnx/launcher"
    files = {"data/mii_record.cpp": "source/data/mii_record.cpp", "data/mii_record.h": "source/data/mii_record.h",
             "data/mii_template.h": "source/data/mii_template.h", "data/switch_mii.cpp": "source/data/switch_mii.cpp",
             "data/switch_mii.h": "source/data/switch_mii.h", "data/text_utf16.h": "source/data/text_utf16.h",
             "wiinand/miidb.cpp": "source/data/wiinand/miidb.cpp", "wiinand/miidb.h": "include/wiinand/miidb.h",
             "mkw/data.h": "include/mkw/data.h", "mkw/services.h": "include/mkw/services.h"}
    for name, source in files.items():
        text = (launcher / source).read_text()
        text = text.replace('#include "data/', '#include "../data/').replace('#include "wiinand/', '#include "../wiinand/')
        text = text.replace('#include "mkw/', '#include "../mkw/')
        target = SRC / "kartpad_mii" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, newline="\n")
    shutil.copy(ROOT / "platform/switch/wsports_miis.cpp", SRC / "wsports_miis.cpp")
    # The game reads the database right after NANDInit.
    edit("hle/storage/nand_api.cpp",
         ('extern "C" int32_t NANDInit_HLE(void) {\n',
          'extern "C" void WsportsSyncMiis();\nextern "C" int32_t NANDInit_HLE(void) {\n    WsportsSyncMiis();\n'))


def adapt_pc_harness():
    # Lets the PC build reach any screen from a script, for checks that need no console.
    shutil.copy(ROOT / "platform/pc/wsports_script.cpp", SRC / "wsports_script.cpp")
    declaration = 'extern "C" bool WsportsProbe(uint32_t chan, uint32_t* type);\n'
    edit("hle/input/wpad.cpp",
         ("    (void)infoPtr;\n    return CompleteWpadRequest(chan, callback, WpadContract::kErrorNoController);\n",
          "    uint32_t deviceType = 0;\n"
          "    if (WsportsProbe(chan, &deviceType)) {\n"
          "        for (uint32_t offset = 0; offset < 0x18; offset += 4) Memory::Write32(infoPtr + offset, 0);\n"
          "        Memory::Write32(infoPtr, 1);\n"
          "        Memory::Write8(infoPtr + 0x14, 4);\n"
          "        return CompleteWpadRequest(chan, callback, 0);\n"
          "    }\n"
          "    return CompleteWpadRequest(chan, callback, WpadContract::kErrorNoController);\n"),
         ("    if (typePtr != 0) {\n        Memory::Write32(typePtr, WpadContract::kExtensionCore);\n    }\n"
          "    return WpadContract::kErrorNoController;\n",
          "    if (typePtr != 0) {\n        Memory::Write32(typePtr, WpadContract::kExtensionCore);\n    }\n"
          "    uint32_t deviceType = 0;\n"
          "    return WsportsProbe(chan, &deviceType) ? 0 : WpadContract::kErrorNoController;\n"),
         ('extern "C" int32_t WPADProbe_HLE(uint32_t chan, uint32_t typePtr)\n', declaration + 'extern "C" int32_t WPADProbe_HLE(uint32_t chan, uint32_t typePtr)\n'),
         ('extern "C" int32_t WPADGetInfoAsync_HLE(uint32_t chan, uint32_t infoPtr, uint32_t callback)\n', declaration + 'extern "C" int32_t WPADGetInfoAsync_HLE(uint32_t chan, uint32_t infoPtr, uint32_t callback)\n'))


def adapt_switch_runtime():
    # Scene loads make the renderer complete each GPU operation (wsports_gpu_guard.cpp).
    signature = 'extern "C" int32_t DVDReadPrio_8009AA80(uint32_t fileInfoPtr, uint32_t bufferPtr, int32_t length, int32_t offset, int32_t prio)\n{\n'
    edit("hle/storage/dvd.cpp",
         (signature, 'extern "C" void WsportsNoteDiscRead(int64_t bytes);\n' + signature + "    WsportsNoteDiscRead(length);\n"))
    # Which sport is loading, for the heading of the MotionPlus (wsports_wiimote.cpp).
    edit("hle/storage/dvd.cpp",
         ("    CopyToGuestAsDma(bufferPtr, tempBuf.data(), uLength);\n",
          "    WsportsNoteDiscFile(entry.dvdPath.c_str());\n    CopyToGuestAsDma(bufferPtr, tempBuf.data(), uLength);\n"),
         ('extern "C" void WsportsNoteDiscRead(int64_t bytes);\n',
          'extern "C" void WsportsNoteDiscRead(int64_t bytes);\nextern "C" void WsportsNoteDiscFile(const char* path);\n'))
    # The OS font code caches the font encoding at r13-0x7E68 (0x806F2858), 0xFFFF in the DOL. While
    # it is unknown and the TV format at 0x800000CC is 0 (NTSC: this USA disc) it reads the VI DTV
    # register 0xCC00206E, which has no HLE: first console run crashed there right after the shader
    # preparation (func_8010E1E0 -> 80050880). ANSI (0) is what a non-Japanese console reads.
    # ResortCompiled, on the PAL disc, sets the TV format to 5 instead; that would change the video
    # mode code paths of a USA disc.
    edit("system_bridge.cpp",
         ("    InitializeDataSections();\n",
          "    InitializeDataSections();\n"
          "    Memory::Write16(0x806F2858u, 0);  // OS font encoding: ANSI (post_rekey.py)\n"))
    # 0021 was written for a newer consumeBytes.
    edit("hle/gx/gx_fifo.cpp", ("if (!consumeBytes(3, sink)) break;", "if (!consumeBytes(3)) break;"))
    # The game sets this callback every frame: no SD log write on the game thread for it.
    edit_re("hle/os/os_interrupt.cpp", r'^(\s*)RT_LOG\(RT_TAG_OS\) << "OSSetPowerCallback_', r'\1if (false) RT_LOG(RT_TAG_OS) << "OSSetPowerCallback_')
    # Mario Kart's native model region is not built for this game.
    calls = RUNTIME / "include/native_cpu_calls.inc"
    text, count = re.subn(r'extern "C" void __wrap_func_80183520\(CpuContext\* ctx\);\r?\n'
                          r'template <> struct TranslatedEntryOverride<0x80183520u> \{\r?\n.*?\r?\n\};\r?\n', "",
                          calls.read_text(errors="surrogateescape"), flags=re.S)
    if count != 1:
        sys.exit("native_cpu_calls.inc: model region override not found")
    calls.write_text(text, errors="surrogateescape", newline="")
    # Mario Kart never uses fnmadds, so KartPadNX has no helper for it.
    header = RUNTIME / "include/ppc_runtime.h"
    text = header.read_text(errors="surrogateescape")
    anchor = "inline bool PpcFnmsubStateInline("
    if anchor not in text:
        sys.exit("ppc_runtime.h: PpcFnmsubStateInline not found")
    helper = ("inline bool PpcFnmaddsStateInline(double& d, double a, double c, double b) {\n"
              "    double r;\n"
              "    if (!PpcFmaddsStateInline(r, a, c, b)) return false;\n"
              "    d = -r;\n"
              "    return true;\n"
              "}\n")
    header.write_text(text.replace(anchor, helper + anchor, 1), errors="surrogateescape", newline="")


def main():
    apply_resort_patches()
    adapt_addresses()
    adapt_rfl()
    disable_mario_kart_features()
    adapt_gx()
    if SWITCH:
        adapt_switch_runtime()
        adapt_input()
        port_resort_gx_fixes()
        copy_kartpad_mii_code()
    else:
        adapt_pc_harness()
    print("runtime adapted")


if __name__ == "__main__":
    main()
