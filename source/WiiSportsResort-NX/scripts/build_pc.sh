#!/usr/bin/env bash
# PC build of the Switch runtime and translation, to reproduce boot problems without the console.
# Uses what build_switch.sh left: work/switch/runtime (re-keyed, adapted) and the translation in
# work/switch/ws/private/self-build/translation. Only the libnx files are swapped for platform/pc.
# Wii Sports-NX's LLVM-MinGW, CMake, Ninja and .NET are read, never written.
#   scripts/build_pc.sh [tree|configure|compile]
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck disable=SC1091
source config.env
WSNX="$(cygpath -u "${WSNX:-D:/XboxGames/Switch/WiiSports-NX}")"
T="$WSNX/tools"
LLVM="$T/llvm-mingw-20260922-ucrt-x86_64/bin"
export PATH="$LLVM:$T/cmake-4.4.5-windows-x86_64/bin:$T/ninja:$T/dotnet:/c/Windows/System32:/mingw64/bin:/usr/bin"
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 DOTNET_ROLL_FORWARD=Major PYTHONUTF8=1
m() { cygpath -m "$1"; }

RT="$ROOT/work/switch/runtime"
WS="$ROOT/work/switch/ws"
TR="$WS/private/self-build/translation"
TK="$ROOT/tools/kartpad-toolkit/build/wiicompiled-fpscr"
PC="$ROOT/work/pc"
TREE="$PC/tree"
BUILD="$PC/build"
STEP="${1:-tree}"
order() { case "$1" in tree) echo 0;; configure) echo 1;; compile) echo 2;; esac; }
want() { [[ $(order "$STEP") -le $(order "$1") ]]; }
mkdir -p "$PC" work/logs

if want tree; then
  rm -rf "$TREE/runtime" "$TREE/generated"
  mkdir -p "$TREE/runtime"
  cp -r "$RT/src" "$RT/include" "$RT/cmake" "$TREE/runtime/"
  cp "$RT/CMakeLists.txt" "$TREE/runtime/"
  cp -r "$TK/runtime/third_party" "$TK/runtime/assets" "$TREE/runtime/"
  # Header-only PowerPC semantics the translated code includes (KartPadNX keeps them in switch/include).
  cp -r "$WS/switch/include/kartpad" "$TREE/runtime/include/"
  # KartPadNX helpers its runtime edits include; the Switch-only parts are behind __SWITCH__.
  for h in aarch64_fiber.h dvd_directory_index.h prof_control.h scalar_fp_cold.h; do cp "$WS/switch/src/$h" "$TREE/runtime/include/"; done
  cp "$WS/switch/src/scalar_fp_cold.cpp" "$TREE/runtime/src/"
  # libnx files out, PC stand-ins in (same natives, so the Switch translation fits).
  rm -f "$TREE/runtime/src/wsports_wiimote.cpp" "$TREE/runtime/src/wsports_miis.cpp"
  cp platform/pc/resort_pc_input.cpp platform/pc/resort_pc_trace.cpp platform/switch/wsports_gpu_guard.cpp "$TREE/runtime/src/"
  [[ -d "$TREE/aurora-main" ]] || cp -r "$WS/build/wiicompiled-fpscr/aurora-main" "$TREE/aurora-main"
  # The translation, then shards re-emitted against this runtime's natives.
  mkdir -p "$TREE/generated"
  for item in "$TR"/*; do
    [[ "$(basename "$item")" == build_shards ]] && continue
    cp -al "$item" "$TREE/generated/"
  done
  DLL="$(m "$WS/build/wiicompiled-fpscr/translator/src/Translator.Cli/bin/Release/net8.0/Translator.Cli.dll")"
  G="$(m "$TREE/generated")"
  (cd "$WS" && dotnet "$DLL" emit-build-shards --project "$(m "$WS/build/wsr.yml")" \
    --base-metadata "$G/base_translation_output.json" --base-functions-dir "$G/functions" \
    --native-source-dir "$(m "$TREE/runtime/src")" --out "$G/build_shards") > work/logs/pc-shards.log 2>&1 \
    || { tail -5 work/logs/pc-shards.log; exit 1; }
  tail -1 work/logs/pc-shards.log | cut -c1-160
fi

if want configure; then
  rm -rf "$BUILD"
  W="$(m "$TREE")"; L="$(m "$LLVM")"
  # Aurora declares these without a URL; the toolkit ships their sources (as build_switch.sh passes).
  deps=(); for d in fmt imgui sqlite3 tracy xxhash zstd; do deps+=("-DFETCHCONTENT_SOURCE_DIR_$(echo "$d" | tr a-z A-Z)=$(m "$WS")/aio-prebuilt/deps/$d-src"); done
  cmake -S "$W/runtime" -B "$(m "$BUILD")" -G Ninja "${deps[@]}" \
    -DCMAKE_MAKE_PROGRAM="$(m "$T/ninja/ninja.exe")" \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_SYSTEM_PROCESSOR=x86_64 \
    -DCMAKE_C_COMPILER="$L/clang.exe" -DCMAKE_CXX_COMPILER="$L/clang++.exe" -DCMAKE_ASM_COMPILER="$L/clang.exe" \
    -DCMAKE_RC_COMPILER="$L/llvm-rc.exe" "-DCMAKE_EXE_LINKER_FLAGS=-fuse-ld=lld -Wl,--wrap=func_80016EE8,--wrap=func_80017134,--wrap=func_8009A6D0,--wrap=func_8009A350,--wrap=func_8009A940,--wrap=func_801C2B68,--wrap=func_801C2E40" \
    -DAURORA_DAWN_PROVIDER=package -DAURORA_SDL3_PROVIDER=vendor -DCMAKE_POLICY_DEFAULT_CMP0168=NEW -DAWK:FILEPATH= \
    -DMKW_TRANSLATED_COMPILE_JOBS=8 -DMKW_TRANSLATED_SHARD_MANIFEST="$W/generated/build_shards/shards.cmake" \
    > work/logs/pc-configure.log 2>&1 || { tail -15 work/logs/pc-configure.log | cut -c1-200; exit 1; }
  echo CONFIGURE_OK
fi

if want compile; then
  "$T/ninja/ninja.exe" -C "$(m "$BUILD")" -k 0 -j 14 WiiCompiled > work/logs/pc-build.log 2>&1 && rc=0 || rc=$?
  echo "PC_BUILD_EXIT $rc"
  grep -m 30 -E 'error:|undefined symbol' work/logs/pc-build.log | cut -c1-220 || true
  [[ $rc -eq 0 ]] || exit $rc
  cp -f "$BUILD"/WiiCompiled.exe "$BUILD"/*.dll out/
  cp -f "$BUILD"/dsp_coef.bin out/ 2>/dev/null || true
  cp -rf "$BUILD/wii_bootstrap" out/ 2>/dev/null || true
fi
