#!/usr/bin/env bash
# Translate, compile and boot-test the PC build. --no-translate keeps work/generated.
set -uo pipefail
P="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
T="$P/tools"
LLVM="$T/llvm-mingw-20260922-ucrt-x86_64/bin"
export PATH="$LLVM:$T/cmake-4.4.5-windows-x86_64/bin:$T/ninja:/c/Windows/System32:/mingw64/bin:/usr/bin"
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
TREE="$P/work/tree"
BUILD="$P/work/build"
WC="$P/external/wiicompiled"

if [[ "${1:-}" != "--no-translate" ]]; then
  M="$(cygpath -m "$P/projects/wsports/recomp.yml")"
  TR="$(cygpath -m "$WC/translator/src/Translator.Cli/bin/Release/net8.0/Translator.Cli.dll")"
  D="$T/dotnet/dotnet.exe"
  G="$(cygpath -m "$P/work/generated")"
  N="$(cygpath -m "$P/runtime/wsports/src")"
  rm -rf "$P/work/generated"; mkdir -p "$P/work/generated"
  pushd "$WC" >/dev/null
  "$D" "$TR" translate-recursive 0x80006310 --project "$M" --output-metadata "$G/base_translation_output.json" > "$P/work/logs/translate.log" 2>&1 || { echo TRANSLATE_FAILED; exit 1; }
  "$D" "$TR" generate-data-init --project "$M" >> "$P/work/logs/translate.log" 2>&1 || { echo DATA_FAILED; exit 1; }
  "$D" "$TR" emit-build-shards --project "$M" --base-metadata "$G/base_translation_output.json" --base-functions-dir "$G/functions" --native-source-dir "$N" --out "$G/build_shards" >> "$P/work/logs/translate.log" 2>&1 || { echo SHARDS_FAILED; exit 1; }
  popd >/dev/null
fi

# WiiCompiled's CMake expects <root>/{runtime,generated,aurora-main}. Copies, not links: Windows
# needs special rights for symlinks. Replacing src and include drops files removed upstream.
mkdir -p "$TREE/runtime"
rm -rf "$TREE/runtime/src" "$TREE/runtime/include" "$TREE/runtime/cmake"
cp -rp "$P/runtime/wsports/src" "$P/runtime/wsports/include" "$P/runtime/wsports/cmake" "$TREE/runtime/"
cp -p "$P/runtime/wsports/CMakeLists.txt" "$TREE/runtime/"
[[ -d "$TREE/runtime/third_party" ]] || cp -r "$WC/runtime/third_party" "$WC/runtime/assets" "$TREE/runtime/"
[[ -d "$TREE/aurora-main" ]] || cp -r "$WC/aurora-main" "$TREE/aurora-main"
if [[ "${1:-}" != "--no-translate" || ! -d "$TREE/generated" ]]; then
  rm -rf "$TREE/generated"; cp -rp "$P/work/generated" "$TREE/generated"
fi

if [[ ! -f "$BUILD/build.ninja" ]]; then
  W="$(cygpath -m "$TREE")"
  L="$(cygpath -m "$LLVM")"
  cmake -S "$W/runtime" -B "$(cygpath -m "$BUILD")" -G Ninja \
    -DCMAKE_MAKE_PROGRAM="$(cygpath -m "$T/ninja/ninja.exe")" \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_SYSTEM_PROCESSOR=x86_64 \
    -DCMAKE_C_COMPILER="$L/clang.exe" -DCMAKE_CXX_COMPILER="$L/clang++.exe" -DCMAKE_ASM_COMPILER="$L/clang.exe" \
    -DCMAKE_RC_COMPILER="$L/llvm-rc.exe" -DCMAKE_EXE_LINKER_FLAGS=-fuse-ld=lld \
    -DAURORA_DAWN_PROVIDER=package -DAURORA_SDL3_PROVIDER=vendor -DCMAKE_POLICY_DEFAULT_CMP0168=NEW -DAWK:FILEPATH= \
    -DMKW_TRANSLATED_COMPILE_JOBS=8 -DMKW_TRANSLATED_SHARD_MANIFEST="$W/generated/build_shards/shards.cmake" \
    > "$P/work/logs/configure.log" 2>&1 || { echo CONFIGURE_FAILED; exit 1; }
fi

"$T/ninja/ninja.exe" -C "$(cygpath -m "$BUILD")" -k 0 -j 14 WiiCompiled > "$P/work/logs/build.log" 2>&1
rc=$?
echo "BUILD_EXIT $rc"
grep -m 20 -E 'error:|undefined symbol' "$P/work/logs/build.log" | cut -c1-220
[[ $rc -eq 0 ]] || exit $rc

cp -f "$BUILD"/WiiCompiled.exe "$BUILD"/*.dll "$BUILD"/dsp_coef.bin "$BUILD"/initial_pipeline_cache.db "$P/out/"
cp -rf "$BUILD/wii_bootstrap" "$P/out/"

# Boot test. A fatal error waits in a dialog until the timeout, so the exit code alone means nothing:
# the run passes only if the game was still alive and left no crash report.
cd "$P/out"
mkdir -p UserData/Logs
MARK="$P/work/logs/boot.start"
touch "$MARK"
/usr/bin/timeout "${BOOT_SECONDS:-30}" ./WiiCompiled.exe > run.out 2> run.err
run=$?
crashes="$(/usr/bin/find UserData/Logs -name 'crash_*.txt' -newer "$MARK")"
if [[ $run -ne 124 || -n "$crashes" ]]; then
  echo "BOOT_FAILED exit=$run"
  [[ -z "$crashes" ]] || sed -n 1,5p $crashes | cut -c1-200
  exit 1
fi
echo "BOOT_OK alive for ${BOOT_SECONDS:-30} s"
