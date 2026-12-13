// Game-data gate for Wii Sports on Switch. Replaces KartPadNX's switch/src/runtime_host_switch.cpp at
// staging (scripts/wsports_disc_gate.py), which took only a Mario Kart Wii PAL dump.
//
// This port runs the Wii Sports of the "Wii Sports + Wii Sports Resort" pack (SP2E01, USA). The game
// reads sdmc:/switch/wiisports/data laid out as scripts/prepare_disc.py does:
//   sys/   boot.bin, bi2.bin, fst.bin of the pack's DATA partition
//   files/ US/sys/sports/* at the root, plus banner.tpl, opening.bnr, Layout/, and the Home Menu
//          files (HomeButton2/ and US/HomeButton2/) under both HomeButton2/ and HomeMenu/
// Three ways in, tried in this order on every launch until the tree is ready:
//   1. a tree already laid out (the completion marker, or files/Stage + sys/fst.bin of SP2E01);
//   2. the pack extracted with Dolphin ("Extract Entire Disc"), copied whole into data/ or as
//      data/DATA/: moved into place with renames;
//   3. any .wbfs or .iso of the pack in sdmc:/switch/wiisports: extracted after a prompt.
// The Mii parts (NAND FaceLib/RFL_Res.dat) are not on this disc. They are taken from a KartPadNX
// Mario Kart extraction when there is one; otherwise the player is told where the file goes.

#include "kartpad_mobile_runtime_host.h"

#include <switch.h>
#include <unistd.h>
#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "runtime/disc_extractor.h"
#include "runtime/wii_crypto.h"

namespace fs = std::filesystem;

namespace {

constexpr const char* kRoot = "sdmc:/switch/wiisports";
constexpr const char* kDataDir = "sdmc:/switch/wiisports/data";
constexpr const char* kCommonKeyPath = "sdmc:/switch/wiisports/common-key.bin";
constexpr const char* kFaceLib = "sdmc:/switch/wiisports/NAND/shared2/menu/FaceLib/RFL_Res.dat";
constexpr const char* kCompletionManifest = ".kartpad-extraction-complete";
constexpr const char* kManifestMagic = "KARTPAD-DVD-EXTRACT-V1";
constexpr const char* kPackId = "SP2E01";
constexpr const char* kSportsPrefix = "US/sys/sports/";
const char* kRflArchives[] = {
    // Split so stage_switch.py own_sd_folder() does not turn it into this game's folder.
    "sdmc:/switch/" "kartpad/data/files/contents/RFLRes01.arc",
    "sdmc:/switch/wiisports/RFLRes01.arc",
};
std::string g_selected_profile = "base";

PadState gPad;
bool gPadReady = false;
bool gCancelled = false;

void EnsurePad() {
  if (gPadReady) return;
  padConfigureInput(1, HidNpadStyleSet_NpadStandard);
  padInitializeDefault(&gPad);
  gPadReady = true;
}

// Waits for A (true) or + (false).
bool AskA() {
  EnsurePad();
  consoleUpdate(nullptr);
  while (appletMainLoop()) {
    padUpdate(&gPad);
    const u64 down = padGetButtonsDown(&gPad);
    if (down & HidNpadButton_Plus) return false;
    if (down & HidNpadButton_A) return true;
    consoleUpdate(nullptr);
  }
  return false;
}

bool StartsWith(const std::string& s, const char* prefix) { return s.rfind(prefix, 0) == 0; }

// The pack path -> where this port wants it, as prepare_disc.py game_path()/home_paths().
void RemapPack(const std::string& path, std::vector<std::string>& out) {
  if (StartsWith(path, kSportsPrefix)) {
    out.push_back(path.substr(std::strlen(kSportsPrefix)));
  } else if (path == "banner.tpl" || path == "opening.bnr" || StartsWith(path, "Layout/")) {
    out.push_back(path);
  } else {
    for (const char* prefix : {"US/HomeButton2/", "HomeButton2/"}) {
      if (StartsWith(path, prefix)) {
        const std::string rest = path.substr(std::strlen(prefix));
        out.push_back("HomeButton2/" + rest);
        out.push_back("HomeMenu/" + rest);
        return;
      }
    }
  }
}

std::string BootId(const fs::path& bootBin) {
  char id[7] = {};
  if (FILE* f = std::fopen(bootBin.string().c_str(), "rb")) {
    if (std::fread(id, 1, 6, f) != 6) id[0] = 0;
    std::fclose(f);
  }
  return id;
}

bool WriteManifest(const fs::path& root) {
  std::ofstream m((root / kCompletionManifest).string(), std::ios::binary | std::ios::trunc);
  m << kManifestMagic << "\n";
  return static_cast<bool>(m);
}

bool HasManifest(const fs::path& root) {
  std::ifstream manifest((root / kCompletionManifest).string(), std::ios::binary);
  if (!manifest) return false;
  std::string firstLine;
  std::getline(manifest, firstLine);
  if (!firstLine.empty() && firstLine.back() == '\r') firstLine.pop_back();
  return firstLine == kManifestMagic;
}

// What the game itself needs: the FST it parses and the sports' own folders at the root.
bool TreeLaidOut(const fs::path& root) {
  std::error_code ec;
  return fs::is_regular_file(root / "sys/fst.bin", ec) && fs::is_directory(root / "files/Stage", ec) &&
         fs::is_directory(root / "files/Common", ec);
}

// Moves src into dst. A directory merges into an existing one; an existing file is kept.
void MoveInto(const fs::path& src, const fs::path& dst) {
  std::error_code ec;
  if (fs::is_directory(src, ec)) {
    fs::create_directories(dst, ec);
    for (const auto& e : fs::directory_iterator(src, ec)) MoveInto(e.path(), dst / e.path().filename());
    fs::remove(src, ec);
    return;
  }
  if (fs::exists(dst, ec)) return;
  fs::create_directories(dst.parent_path(), ec);
  fs::rename(src, dst, ec);
  if (ec) {
    ec.clear();
    fs::copy_file(src, dst, ec);
    if (!ec) fs::remove(src, ec);
  }
}

void CopyTree(const fs::path& src, const fs::path& dst) {
  std::error_code ec;
  fs::create_directories(dst, ec);
  fs::copy(src, dst, fs::copy_options::recursive | fs::copy_options::skip_existing, ec);
}

// A Dolphin extraction of the pack: data/DATA/{files,sys} or data/{files,sys} with the pack's own
// paths. Rearranged in place; everything the game does not read goes to data/pack-other/.
bool RelayoutDolphinTree(const fs::path& root) {
  std::error_code ec;
  for (const char* nested : {"DATA", "P-SP2E"}) {
    const fs::path inner = root / nested;
    if (fs::is_directory(inner / "files", ec) && !fs::exists(root / "files", ec)) {
      std::printf("Found a nested %s folder: moving it up.\n", nested);
      consoleUpdate(nullptr);
      MoveInto(inner / "files", root / "files");
      MoveInto(inner / "sys", root / "sys");
      fs::remove(inner, ec);  // empty now unless it held more than files/ and sys/
    }
  }
  const fs::path files = root / "files";
  if (!fs::is_directory(files / "US/sys/sports", ec)) return false;
  if (BootId(root / "sys/boot.bin") != kPackId) return false;
  std::printf("Arranging the Dolphin extraction for Wii Sports...\n");
  consoleUpdate(nullptr);

  const fs::path other = root / "pack-other";
  fs::create_directories(other, ec);
  // The pack's root folders that collide with the sports' own (Sound) or are not read.
  for (const auto& e : fs::directory_iterator(files, ec)) {
    const std::string name = e.path().filename().string();
    if (name == "US" || name == "HomeButton2" || name == "Layout" || name == "banner.tpl" ||
        name == "opening.bnr")
      continue;
    MoveInto(e.path(), other / name);
  }
  MoveInto(files / "US/HomeButton2", files / "HomeButton2");
  // The sports' own tree has a US/ folder too: take it out first, park the rest of the pack's US/
  // (Resort, the launcher), then put the sports' folders at the root.
  const fs::path sports = root / "sports-tmp";
  MoveInto(files / "US/sys/sports", sports);
  MoveInto(files / "US", other / "US");
  MoveInto(sports, files);  // Common, Effect, Sound, Stage, US, ...
  CopyTree(files / "HomeButton2", files / "HomeMenu");
  return TreeLaidOut(root);
}

std::vector<std::string> FindUserDumps() {
  std::vector<std::string> dumps;
  std::error_code ec;
  for (const auto& e : fs::directory_iterator(kRoot, ec)) {
    if (!e.is_regular_file(ec)) continue;
    std::string ext = e.path().extension().string();
    std::transform(ext.begin(), ext.end(), ext.begin(), [](unsigned char c) { return std::tolower(c); });
    if (ext == ".wbfs" || ext == ".iso") dumps.push_back(e.path().string());
  }
  std::sort(dumps.begin(), dumps.end());
  return dumps;
}

bool loadCommonKeyFile(std::uint8_t out[16]) {
  FILE* file = std::fopen(kCommonKeyPath, "rb");
  if (!file) return false;
  const std::size_t bytes = std::fread(out, 1, 16, file);
  const int extra = std::fgetc(file);
  const bool exact = bytes == 16 && extra == EOF && !std::ferror(file);
  std::fclose(file);
  if (!exact) std::memset(out, 0, 16);
  return exact;
}

bool progress(const kartpad::disc::ExtractProgress& p, void*) {
  if (!appletMainLoop()) {
    gCancelled = true;
    return false;
  }
  padUpdate(&gPad);
  if (padGetButtonsDown(&gPad) & HidNpadButton_Plus) gCancelled = true;
  static u64 lastDraw = 0;
  const u64 now = armGetSystemTick();
  if (lastDraw && armTicksToNs(now - lastDraw) < 250000000ULL) return !gCancelled;
  lastDraw = now;
  std::printf("\x1b[2J\x1b[1;1H");
  std::printf("Wii Sports disc extractor\n\n%s\n", p.stage);
  if (p.filesTotal)
    std::printf("Files: %llu / %llu\n", (unsigned long long)p.filesDone, (unsigned long long)p.filesTotal);
  if (p.bytesTotal)
    std::printf("Data:  %llu / %llu MiB\n", (unsigned long long)(p.bytesDone >> 20),
                (unsigned long long)(p.bytesTotal >> 20));
  std::printf("\n+ cancels safely at the next checkpoint.\n");
  consoleUpdate(nullptr);
  return !gCancelled;
}

bool ExtractDump(const std::string& dump) {
  std::uint8_t commonKey[16] = {};
  kartpad::disc::ExtractOptions options;
  options.commonKey = loadCommonKeyFile(commonKey) ? commonKey : nullptr;
  options.progress = progress;
  options.expectedId = kPackId;
  options.remap = RemapPack;
  gCancelled = false;
  EnsurePad();
  const kartpad::disc::ExtractResult result =
      kartpad::disc::extractDataPartition(dump, kDataDir, options, kartpad::disc::platformAesCbcDecrypt());
  std::memset(commonKey, 0, sizeof(commonKey));
  if (!result.ok) {
    std::printf("\nExtraction stopped: %s\n", result.message.c_str());
    if (result.message.find("Wrong game") != std::string::npos) {
      std::printf("\nThis port needs the \"Wii Sports + Wii Sports Resort\" disc (SP2E01, USA).\n"
                  "The original Wii Sports disc (RSPE01/RSPP01) is not supported yet.\n");
    }
    return false;
  }
  return true;
}

// RFL_Res.dat out of a U8 RFLRes01.arc (Mario Kart Wii's disc carries one).
bool ExtractRflFromArc(const char* arcPath) {
  std::ifstream in(arcPath, std::ios::binary);
  if (!in) return false;
  std::vector<unsigned char> arc((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
  const auto be32 = [&](size_t at) -> uint32_t {
    return at + 4 <= arc.size() ? (uint32_t(arc[at]) << 24) | (uint32_t(arc[at + 1]) << 16) |
                                      (uint32_t(arc[at + 2]) << 8) | arc[at + 3]
                                : 0;
  };
  if (be32(0) != 0x55AA382D) return false;
  const uint32_t root = be32(4);
  const uint32_t total = be32(root + 8);
  const size_t strings = root + size_t(total) * 12;
  for (uint32_t i = 1; i < total; ++i) {
    const size_t node = root + size_t(i) * 12;
    const uint32_t w0 = be32(node), offset = be32(node + 4), size = be32(node + 8);
    const size_t nameAt = strings + (w0 & 0xFFFFFF);
    if ((w0 >> 24) != 0 || nameAt >= arc.size()) continue;
    if (std::strcmp(reinterpret_cast<const char*>(&arc[nameAt]), "RFL_Res.dat") != 0) continue;
    if (size_t(offset) + size > arc.size()) return false;
    std::error_code ec;
    fs::create_directories(fs::path(kFaceLib).parent_path(), ec);
    std::ofstream out(kFaceLib, std::ios::binary | std::ios::trunc);
    out.write(reinterpret_cast<const char*>(&arc[offset]), size);
    return static_cast<bool>(out);
  }
  return false;
}

void EnsureMiiParts() {
  std::error_code ec;
  if (fs::is_regular_file(kFaceLib, ec)) return;
  for (const char* arc : kRflArchives) {
    if (ExtractRflFromArc(arc)) {
      std::printf("Mii parts copied from %s\n", arc);
      return;
    }
  }
  std::printf(
      "\nMii parts not found (%s).\n"
      "Copy RFL_Res.dat from a Wii NAND (shared2/menu/FaceLib/), or RFLRes01.arc from\n"
      "Mario Kart Wii (files/contents/) to %s. Miis may be missing until then.\n"
      "Press A to continue.\n",
      kFaceLib, kRoot);
  AskA();
}

}  // namespace

extern "C" {

bool KartPadMobileEnsureGameDataAvailable() {
  std::error_code ec;
  const fs::path root(kDataDir);
  fs::create_directories(root, ec);

  bool ready = HasManifest(root) || TreeLaidOut(root);
  if (!ready && RelayoutDolphinTree(root)) ready = true;
  if (ready) {
    const std::string id = BootId(root / "sys/boot.bin");
    if (!id.empty() && id != kPackId) {
      std::printf(
          "[wiisports] %s holds %s.\n"
          "This port needs the \"Wii Sports + Wii Sports Resort\" disc (SP2E01, USA).\n"
          "The original Wii Sports disc (RSPE01/RSPP01) is not supported yet.\n",
          kDataDir, id.c_str());
      return false;
    }
    if (!HasManifest(root)) WriteManifest(root);
    EnsureMiiParts();
    return true;
  }

  const std::vector<std::string> dumps = FindUserDumps();
  if (dumps.empty()) {
    std::printf(
        "[wiisports] No game data in %s and no .wbfs/.iso in %s.\n\n"
        "This port needs the \"Wii Sports + Wii Sports Resort\" disc (SP2E01, USA). Either:\n"
        " - put its .wbfs or .iso in %s and launch again (it is extracted here), or\n"
        " - extract it with Dolphin (right click > Extract Entire Disc) and copy the DATA\n"
        "   folder's files/ and sys/ into %s.\n",
        kDataDir, kRoot, kRoot, kDataDir);
    return false;
  }

  for (const std::string& dump : dumps) {
    std::printf("[wiisports] Found %s.\nPress A to extract Wii Sports from it. Press + to cancel.\n",
                dump.c_str());
    if (!AskA()) return false;
    if (ExtractDump(dump) && TreeLaidOut(root)) {
      EnsureMiiParts();
      std::printf("\nExtraction complete. The .wbfs/.iso can be deleted now.\nPress A to start the game.\n");
      AskA();
      return true;
    }
    std::printf("Press A to try the next file, + to quit.\n");
    if (!AskA()) return false;
  }
  return false;
}

const char* KartPadMobileSelectedRuntimeProfile() { return g_selected_profile.c_str(); }

}  // extern "C"
