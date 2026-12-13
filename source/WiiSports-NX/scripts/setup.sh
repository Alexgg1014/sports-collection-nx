#!/usr/bin/env bash
# Fetch the pinned toolchains and sources. Safe to run again.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXT="$ROOT/external"
T="$ROOT/tools"
mkdir -p "$EXT" "$T/dl"

# dest_dir repo tag asset sha256
tool() {
  [[ -e "$T/$1" ]] && return
  local zip="$T/dl/$4"
  gh release download "$3" --repo "$2" --pattern "$4" --dir "$T/dl" --clobber
  echo "$5  $zip" | sha256sum -c -
  case "$4" in
    *.zip) unzip -q -o "$zip" -d "$T/${6:-}"; rm -f "$zip" ;;
    *) mkdir -p "$T/$1"; mv "$zip" "$T/$1/" ;;
  esac
}

tool dtk/dtk-windows-x86_64.exe encounter/decomp-toolkit v1.8.4 dtk-windows-x86_64.exe \
  6a693e95aa4d30acccc673343302a4abdfa3146bd0fb15cb1a2bce924cbc782a
[[ -e "$T/dtk/dtk-windows-x86_64.exe" ]] || mv "$T/dtk/dtk-windows-x86_64.exe/dtk-windows-x86_64.exe" "$T/dtk/"
tool llvm-mingw-20260922-ucrt-x86_64 mstorsjo/llvm-mingw 20260922 llvm-mingw-20260922-ucrt-x86_64.zip \
  e3ad77d117a4bea19a7a3b333341824d79a5a371004a10e25b8504e7b3047666
tool cmake-4.4.5-windows-x86_64 Kitware/CMake v4.4.5 cmake-4.4.5-windows-x86_64.zip \
  326c826486d46a23cf9d5a1c9ee3a567d427bdd02c4a34071937a2a675cff004
tool ninja ninja-build/ninja v1.13.2 ninja-win.zip \
  07fc8261b42b20e71d1720b39068c2e14ffcee6396b76fb7a795fb460b78dc65 ninja
if [[ ! -x "$T/dotnet/dotnet.exe" ]]; then
  curl -fsSL https://dot.net/v1/dotnet-install.ps1 -o "$T/dl/dotnet-install.ps1"
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "$T/dl/dotnet-install.ps1")" \
    -Channel 8.0 -InstallDir "$(cygpath -w "$T/dotnet")" -NoPath
fi

# name url commit
pin() {
  [[ -d "$EXT/$1" ]] || git -c core.longpaths=true clone --quiet "$2" "$EXT/$1"
  git -C "$EXT/$1" config core.longpaths true
  [[ "$(git -C "$EXT/$1" rev-parse HEAD)" == "$3" ]] || git -C "$EXT/$1" checkout --quiet --force "$3"
}

pin wiicompiled https://github.com/patchzyy/Wiicompiled.git 1912292c804ff9b1b79938de89369ec4496f9fff
pin resortcompiled https://github.com/redluigi323/ResortCompiled.git 604878918c5384cbc0b3928c6bc58877ff3c3128
pin kartpadnx https://github.com/KawaiiBunga/KartPadNX.git 014cd11c83f740c8b5e38728a31356a1974432ea

# The marker is written only after every patch applied, so an interrupted run starts over.
MARK="$EXT/.wiicompiled-patched"
cd "$EXT/wiicompiled"
if [[ ! -f "$MARK" ]]; then
  git checkout --quiet --force .
  for p in "$EXT"/resortcompiled/patches/wiicompiled/*.patch; do
    patch -p1 --no-backup-if-mismatch -r - -i "$p"
  done
  touch "$MARK"
fi
DOTNET_CLI_TELEMETRY_OPTOUT=1 "$T/dotnet/dotnet.exe" build translator/src/Translator.Cli/Translator.Cli.csproj -c Release --nologo -v quiet
