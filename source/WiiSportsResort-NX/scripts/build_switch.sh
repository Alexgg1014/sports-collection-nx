#!/usr/bin/env bash
# Build the Wii Sports Resort NRO without Docker, on top of KartPadNX's prebuilt toolkit.
# Template: Wii Sports-NX's build_switch.sh. Its tools are read, never written (WSNX in config.env).
#   scripts/build_switch.sh [stage|translate|configure|compile]   runs from that step to the end
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck disable=SC1091
source config.env
WSNX="$(cygpath -u "${WSNX:-D:/XboxGames/Switch/WiiSports-NX}")"
TK="$ROOT/tools/kartpad-toolkit"
HT="$WSNX/tools/kartpad-tools"  # LLVM, CMake, Ninja: read only
WS="$ROOT/work/switch/ws"
RT="$ROOT/work/switch/runtime"
TR="$WS/private/self-build/translation"
BUILD="$WS/build/switch-fullapp"
PY="$(py -3 -c 'import sys; print(sys.executable)' | tr -d '\r')"
m() { cygpath -m "$1"; }

export DEVKITPRO="$(m "$ROOT/work/switch/dkp")"
export PATH="$HT/llvm/bin:$HT/cmake/bin:$HT/ninja:$WSNX/tools/dotnet:/d/XboxGames/Switch/devkitPro/devkitA64/bin:/d/XboxGames/Switch/devkitPro/tools/bin:/c/Windows/System32:/usr/bin:/mingw64/bin"
export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 DOTNET_ROLL_FORWARD=Major

# Wii Sports-NX's build made the extra LLVM names; nothing here writes into its tree.
for name in clang++.exe ld.lld.exe llvm-ranlib.exe llvm-strip.exe; do
  [[ -e "$HT/llvm/bin/$name" ]] || { echo "missing $HT/llvm/bin/$name: build Wii Sports-NX once first"; exit 1; }
done
# Own copy of the toolkit (cp -r from Wii Sports-NX once): the working tree below hard-links into it.
[[ -d "$TK/build/wiicompiled-fpscr" ]] || { echo "missing $TK: copy $WSNX/tools/kartpad-toolkit to tools/"; exit 1; }

STEP="${1:-stage}"
order() { case "$1" in stage) echo 0;; translate) echo 1;; configure) echo 2;; compile) echo 3;; esac; }
want() { [[ $(order "$STEP") -le $(order "$1") ]]; }

if want stage; then
  # Keep the build tree: only what really changed gets recompiled.
  if [[ -d "$BUILD" ]]; then mv "$BUILD" "$ROOT/work/switch/build-keep"; fi
  rm -rf "$RT" "$WS"
  mkdir -p "$RT"
  # VI reads with no HLE become li 0 (Wii Sports-NX's patch_dol.py); recomp.yml then names main_patched.dol.
  "$PY" scripts/patch_dol.py
  WSPORTS_WIICOMPILED="$(m "$TK/build/wiicompiled-fpscr")" \
  WSPORTS_MKW_MAP="$(m "$TK/ref/upstream/Wiicompiled/projects/mkwii/MAP.txt")" \
    "$PY" scripts/rekey.py --target-dol work/extracted/sys/main.dol --out "$(m "$RT")" > work/logs/switch-rekey.log 2>&1
  WSPORTS_TARGET=switch WSPORTS_RUNTIME="$(m "$RT")" "$PY" scripts/post_rekey.py

  # A working copy of the toolkit with our runtime in place of Mario Kart's. Hard links: no extra disk.
  cp -al "$TK" "$WS"
  rm -rf "$WS/build/wiicompiled-fpscr/runtime/src" "$WS/build/wiicompiled-fpscr/runtime/include"
  cp -r "$RT/src" "$RT/include" "$WS/build/wiicompiled-fpscr/runtime/"
  cp --remove-destination "$RT/CMakeLists.txt" "$WS/build/wiicompiled-fpscr/runtime/CMakeLists.txt"
  "$PY" scripts/stage_switch.py "$(m "$WS")"

  # The toolkit's translator lacks ResortCompiled's fixes, one of which finds switch tables whose
  # index is shifted. It needs its own copy: a rebuild must not write through into the toolkit.
  rm -rf "$WS/build/wiicompiled-fpscr/translator"
  cp -r "$TK/build/wiicompiled-fpscr/translator" "$WS/build/wiicompiled-fpscr/translator"
  for number in 0001 0002; do
    (cd "$WS/build/wiicompiled-fpscr" && patch -p1 -N --ignore-whitespace --no-backup-if-mismatch -r - \
      -i "$(m "$WSNX"/external/resortcompiled/patches/wiicompiled/$number-*.patch)")
  done
  # Its list of natives that break the EABI holds Mario Kart's addresses: OSLoadContext, IOS_Open's body.
  sed -i 's/{ 0x801A1F58u, 0x801938FCu }/{ 0x8004D350u, 0x80041244u }/' \
    "$WS/build/wiicompiled-fpscr/translator/src/Translator.Core/Analysis/GuestNonvolatilePreservationAnalyzer.cs"
  grep -q '0x8004D350u, 0x80041244u' "$WS/build/wiicompiled-fpscr/translator/src/Translator.Core/Analysis/GuestNonvolatilePreservationAnalyzer.cs"
  dotnet build "$(m "$WS/build/wiicompiled-fpscr/translator/src/Translator.Cli/Translator.Cli.csproj")" -c Release --nologo -v quiet \
    > work/logs/switch-translator.log 2>&1 || { tail -5 work/logs/switch-translator.log | cut -c1-170; exit 1; }
  if [[ -d "$ROOT/work/switch/build-keep" ]]; then mv "$ROOT/work/switch/build-keep" "$BUILD"; fi
fi

if want translate; then
  rm -rf "$TR"; mkdir -p "$TR"
  # Callers reload r14-r31 after every call. Skipping that was proven on Mario Kart's code, not this game's.
  export KARTPAD_RELOAD_ELISION=0
  export WSPORTS_NO_RANGES="${WSPORTS_NO_RANGES:-0}"
  DLL="$(m "$WS/build/wiicompiled-fpscr/translator/src/Translator.Cli/bin/Release/net8.0/Translator.Cli.dll")"
  Y="$(m "$WS/build/wsr.yml")"
  G="$(m "$TR")"
  cd "$WS"
  dotnet "$DLL" translate-recursive 0x80006310 --project "$Y" --threads 8 --prune-stale --output-metadata "$G/base_translation_output.json" > "$ROOT/work/logs/switch-translate.log" 2>&1
  dotnet "$DLL" generate-data-init --project "$Y" >> "$ROOT/work/logs/switch-translate.log" 2>&1
  dotnet "$DLL" emit-build-shards --project "$Y" --base-metadata "$G/base_translation_output.json" --base-functions-dir "$G/functions" \
    --native-source-dir "$(m "$WS/build/wiicompiled-fpscr/runtime/src")" --out "$G/build_shards" >> "$ROOT/work/logs/switch-translate.log" 2>&1
  cd "$ROOT"
  tail -2 work/logs/switch-translate.log | cut -c1-140
fi

if want configure; then
  "$PY" scripts/shadow_devkitpro.py "D:/XboxGames/Switch/devkitPro" "$DEVKITPRO"
  W="$(m "$WS")"; D="$DEVKITPRO"
  "$PY" "$W/builder/integrate-deko.py" > work/logs/switch-integrate.log 2>&1
  deps=(); for d in fmt imgui sqlite3 tracy xxhash zstd; do deps+=("-DFETCHCONTENT_SOURCE_DIR_$(echo "$d" | tr a-z A-Z)=$W/aio-prebuilt/deps/$d-src"); done
  cmake -S "$W/switch" -B "$(m "$BUILD")" -G Ninja \
    -DCMAKE_MAKE_PROGRAM="$(m "$HT/ninja/ninja.exe")" \
    -DCMAKE_TOOLCHAIN_FILE="$W/switch/cmake/SwitchClang.cmake" -DCMAKE_BUILD_TYPE=Release \
    "-DCMAKE_EXE_LINKER_FLAGS=\"-L$D/libnx/lib\" \"-L$D/portlibs/switch/lib\" -fPIE \"-specs=$D/libnx/switch.specs\"" \
    -DPython3_EXECUTABLE="$(m "$PY")" \
    -DCMAKE_AR="$(m "$HT/llvm/bin/llvm-ar.exe")" -DCMAKE_RANLIB="$(m "$HT/llvm/bin/llvm-ranlib.exe")" \
    -DCMAKE_LINKER="$(m "$HT/llvm/bin/ld.lld.exe")" -DCMAKE_STRIP="$(m "$HT/llvm/bin/llvm-strip.exe")" \
    -DDKP_NM="$(m "$HT/llvm/bin/llvm-nm.exe")" -DDKP_OBJCOPY="$(m "$HT/llvm/bin/llvm-objcopy.exe")" \
    -DKARTPAD_PROFILE=base -DKARTPAD_BUILD_GRAPHICS=ON -DKARTPAD_ENABLE_FULL_APP=ON \
    -DKARTPAD_DEKO_DEBUG=OFF -DKARTPAD_DEKO_GPU_CHECKPOINTS=OFF -DKARTPAD_DEKO_GPU_FLUSHES=ON \
    -DKARTPAD_DEKO_GPU_BREADCRUMBS=ON -DKARTPAD_DEKO_GPU_FLUSH_INTERVAL=32 \
    -DKARTPAD_SHARDS="$(m "$TR")/build_shards/shards.cmake" -DKARTPAD_TRANSLATION_DIR="$(m "$TR")" \
    -DKARTPAD_RUNTIME_SRC="$W/build/wiicompiled-fpscr/runtime" \
    -DKARTPAD_DAWN_SOURCE="$W/ref/dawn" -DKARTPAD_DAWN_BUILD="$W/build/dawn-switch-deko" \
    -DKARTPAD_SDL_SOURCE="$W/ref/SDL" -DKARTPAD_SDL_BUILD="$W/build/sdl-switch-vulkan" \
    -DKARTPAD_AURORA_SOURCE="$W/build/wiicompiled-fpscr/aurora-main" \
    -DKARTPAD_OUTLINE_SCALAR_FP=ON -DKARTPAD_THINLTO_SHARDS=OFF -DKARTPAD_THINLTO_JOBS=1 \
    -DKARTPAD_APP_NAME="Wii Sports Resort" -DKARTPAD_NRO_NAME=wiisportsresort.nro \
    -DFETCHCONTENT_FULLY_DISCONNECTED=ON -DFETCHCONTENT_QUIET=ON "${deps[@]}" > work/logs/switch-configure.log 2>&1 \
    || { tail -14 work/logs/switch-configure.log | cut -c1-170; exit 1; }
  echo CONFIGURE_OK
fi

if want compile; then
  set +e
  cmake --build "$(m "$BUILD")" --target kartpad_full_nro --parallel 12 -- -k 0 > work/logs/switch-build.log 2>&1
  rc=$?
  set -e
  echo "BUILD_EXIT $rc"
  grep -m 30 -E 'error:|undefined (symbol|reference)|FAILED:' work/logs/switch-build.log | cut -c1-200 || true
  exit $rc
fi
