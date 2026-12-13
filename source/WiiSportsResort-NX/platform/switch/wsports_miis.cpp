// The Switch's own Miis in the Wii's Mii database, refreshed at boot.
//
// The conversion and the RFL_DB.dat format come from KartPadNX's launcher (KawaiiBunga, GPL-3.0, used
// with permission), copied beside this file at build time. A Mii synced earlier keeps its slot, Miis
// made elsewhere are left alone, and a database that cannot be read is never replaced.
#include <cstdio>
#include <optional>
#include <string>
#include <vector>

#include "kartpad_mii/data/mii_record.h"
#include "kartpad_mii/data/mii_template.h"
#include "kartpad_mii/data/switch_mii.h"
#include "kartpad_mii/data/text_utf16.h"
#include "kartpad_mii/wiinand/miidb.h"

namespace {

constexpr const char* kPath = "sdmc:/switch/wiisportsresort/NAND/shared2/menu/FaceLib/RFL_DB.dat";
constexpr std::uint32_t kSystemId = 0x57535058u;  // one value for every Mii synced here

std::optional<std::vector<std::uint8_t>> ReadFile() {
  std::FILE* f = std::fopen(kPath, "rb");
  if (!f) return std::nullopt;
  std::fseek(f, 0, SEEK_END);
  std::vector<std::uint8_t> bytes(static_cast<std::size_t>(std::ftell(f)));
  std::fseek(f, 0, SEEK_SET);
  const bool complete = std::fread(bytes.data(), 1, bytes.size(), f) == bytes.size();
  std::fclose(f);
  if (!complete) bytes.clear();
  return bytes;
}

// Through a ".part" file, so a failed write leaves the old database in place.
bool WriteFile(const std::vector<std::uint8_t>& bytes) {
  const std::string part = std::string(kPath) + ".part";
  std::FILE* f = std::fopen(part.c_str(), "wb");
  if (!f) return false;
  const bool wrote = std::fwrite(bytes.data(), 1, bytes.size(), f) == bytes.size();
  if (std::fclose(f) != 0 || !wrote) {
    std::remove(part.c_str());
    return false;
  }
  std::remove(kPath);
  return std::rename(part.c_str(), kPath) == 0;
}

std::optional<std::size_t> SlotOf(const wiinand::MiiDatabase& db, std::uint32_t id) {
  const auto& slots = db.Slots();
  for (std::size_t i = 0; i < slots.size(); ++i)
    if (slots[i].Used() && mkw::text::Read32(slots[i].raw.data() + mkw::mii_template::kMiiId) == id) return i;
  return std::nullopt;
}

}  // namespace

extern "C" void WsportsSyncMiis() {
  std::vector<mkw::switch_mii::SwitchMii> miis;
  std::string error;
  if (!mkw::switch_mii::ReadSystemMiis(&miis, &error)) {
    std::fprintf(stderr, "[miis] %s\n", error.c_str());
    return;
  }
  const auto existing = ReadFile();
  std::optional<wiinand::MiiDatabase> db;
  if (existing) {
    db = wiinand::MiiDatabase::Parse(*existing, nullptr, nullptr);
    if (!db) {
      std::fprintf(stderr, "[miis] %s is damaged; left as it is\n", kPath);
      return;
    }
  } else {
    db = wiinand::MiiDatabase::Empty();
  }
  int changed = 0;
  for (const auto& s : miis) {
    const std::uint32_t id = mkw::switch_mii::WiiMiiId(s);
    auto entry = mkw::switch_mii::ToWii(s);
    std::uint8_t probe[20] = {};
    if (!mkw::text::WriteName(probe, 10, entry.name)) entry.name = "Mii";  // characters the Wii cannot store
    std::optional<std::size_t> slot = SlotOf(*db, id);
    const bool known = slot.has_value();
    if (!known) slot = db->FirstFree();
    if (!slot) {
      std::fprintf(stderr, "[miis] the database is full; some Switch Miis were not copied\n");
      break;
    }
    wiinand::Mii mii = known ? db->Slots()[*slot] : wiinand::Mii{};
    const auto before = mii.raw;
    mkw::record::EncodeFields(entry, mii.raw.data());
    mkw::record::SetIdentity(mii.raw.data(), id, kSystemId, entry.creator);
    if (known && mii.raw == before) continue;
    db->Put(*slot, mii);
    ++changed;
  }
  if (changed != 0 || !existing) {
    if (!WriteFile(db->Build())) {
      std::fprintf(stderr, "[miis] could not write %s\n", kPath);
      return;
    }
  }
  std::fprintf(stderr, "[miis] %zu Switch Miis, %d written, %zu in the database\n", miis.size(), changed, db->Count());
}
