// Pictures for the players menu (wsports_menu_ui.cpp), read from the player's own disc files on the SD card.
//
// Nothing of the game is in this repository: the menu names the archive and the texture it wants, and this
// file unpacks them at run time the way the game does (LZ77, LZ11 or Yaz0 over U8, then TPL). The decoding
// runs on a thread of its own the first time the menu asks, so the frame never waits for it; until a
// picture is ready, or if the disc files are missing, the menu draws plain shapes instead.
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include <switch.h>

#include "wsports_menu.h"

namespace {

#if defined(WSPORTS_MENU_RESORT)
constexpr const char* kRoot = "sdmc:/switch/wiisportsresort/data/files/";
#else
constexpr const char* kRoot = "sdmc:/switch/wiisports/data/files/";
#endif

struct ArtSpec {
  const char* key;
  const char* archive;  // under kRoot
  const char* inner;    // an archive inside it, or nullptr
  const char* texture;  // the TPL inside
};

// Entries of one archive stay together: it is unpacked once for all of them.
#if defined(WSPORTS_MENU_RESORT)
constexpr ArtSpec kArt[] = {
    {"remote", "LayoutCommon/SeqScene2/common.carc", "WS2_number_select.arc", "timg/WS2_tt_remocon_only_mini.tpl"},
    {"nunchuk", "LayoutCommon/SeqScene2/common.carc", "WS2_number_select.arc", "timg/WS2_tt_nunchaku_mini.tpl"},
    {"logo", "LayoutCommon/SeqScene2/common.carc", "WS2_number_select.arc", "timg/tt_Resort_TM_nashi_FIX_mini.tpl"},
    {"sport0", "LayoutCommon/SeqScene1/common.carc", "WS2_startScene.arc", "timg/os_glf_icon_00.tpl"},
    {"sport1", "LayoutCommon/SeqScene1/common.carc", "WS2_startScene.arc", "timg/os_can_icon_00.tpl"},
    {"sport2", "LayoutCommon/SeqScene1/common.carc", "WS2_startScene.arc", "timg/os_pln_icon_00.tpl"},
    {"sport3", "LayoutCommon/SeqScene1/common.carc", "WS2_startScene.arc", "timg/os_arc_icon_00.tpl"},
    {"sport4", "LayoutCommon/SeqScene1/common.carc", "WS2_startScene.arc", "timg/os_wkb_icon_00.tpl"},
};
#else
constexpr ArtSpec kArt[] = {
    {"remote", "US/RPCommon/local.carc", "rimoconEntry.arc", "timg/ist_rimocon_00.tpl"},
    {"logo", "US/RPSportsTitle/local.carc", "SpTitle.arc", "timg/stm_titleENG_00.tpl"},
    {"sport0", "US/RPSportsCommon/local.carc", "sportsTop.arc", "timg/ist_tnsImage169_00.tpl"},
    {"sport1", "US/RPSportsCommon/local.carc", "sportsTop.arc", "timg/ist_baseImage169_00.tpl"},
    {"sport2", "US/RPSportsCommon/local.carc", "sportsTop.arc", "timg/ist_bowImage169_00.tpl"},
    {"sport3", "US/RPSportsCommon/local.carc", "sportsTop.arc", "timg/ist_golfImage169_00.tpl"},
    {"sport4", "US/RPSportsCommon/local.carc", "sportsTop.arc", "timg/ist_boxImage169_00.tpl"},
};
#endif
constexpr int kArtCount = sizeof(kArt) / sizeof(kArt[0]);

struct Picture {
  std::vector<uint8_t> rgba;
  int width = 0, height = 0;
  std::atomic<bool> ready{false};
};
Picture g_pictures[kArtCount];
std::atomic<int> g_state{0};  // 0 not started, 1 loading, 2 done

using Bytes = std::vector<uint8_t>;

uint32_t Be32(const uint8_t* p) { return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3]; }
uint16_t Be16(const uint8_t* p) { return uint16_t((p[0] << 8) | p[1]); }

bool ReadFile(const std::string& path, Bytes& out) {
  std::FILE* f = std::fopen(path.c_str(), "rb");
  if (!f) return false;
  std::fseek(f, 0, SEEK_END);
  const long size = std::ftell(f);
  std::fseek(f, 0, SEEK_SET);
  out.resize(size > 0 ? size_t(size) : 0);
  const bool ok = size > 0 && std::fread(out.data(), 1, out.size(), f) == out.size();
  std::fclose(f);
  return ok;
}

// LZ77 (0x10) and LZ11 (0x11) as the game's archives use them; false on a damaged stream.
bool Lz(const Bytes& in, Bytes& out) {
  if (in.size() < 4) return false;
  const int kind = in[0];
  size_t size = in[1] | (in[2] << 8) | (size_t(in[3]) << 16), pos = 4;
  if (size == 0) {
    if (in.size() < 8) return false;
    size = in[4] | (in[5] << 8) | (size_t(in[6]) << 16) | (size_t(in[7]) << 24);
    pos = 8;
  }
  out.clear();
  out.reserve(size);
  while (out.size() < size) {
    if (pos >= in.size()) return false;
    const uint8_t flags = in[pos++];
    for (int bit = 0; bit < 8 && out.size() < size; ++bit) {
      if (!(flags & (0x80 >> bit))) {
        if (pos >= in.size()) return false;
        out.push_back(in[pos++]);
        continue;
      }
      size_t length, disp;
      if (pos + 1 >= in.size()) return false;
      const uint8_t b0 = in[pos];
      if (kind == 0x10) {
        length = (b0 >> 4) + 3;
        disp = (((b0 & 0xF) << 8) | in[pos + 1]) + 1;
        pos += 2;
      } else if ((b0 >> 4) == 0) {
        if (pos + 2 >= in.size()) return false;
        length = (((b0 & 0xF) << 4) | (in[pos + 1] >> 4)) + 0x11;
        disp = (((in[pos + 1] & 0xF) << 8) | in[pos + 2]) + 1;
        pos += 3;
      } else if ((b0 >> 4) == 1) {
        if (pos + 3 >= in.size()) return false;
        length = (((b0 & 0xF) << 12) | (in[pos + 1] << 4) | (in[pos + 2] >> 4)) + 0x111;
        disp = (((in[pos + 2] & 0xF) << 8) | in[pos + 3]) + 1;
        pos += 4;
      } else {
        length = (b0 >> 4) + 1;
        disp = (((b0 & 0xF) << 8) | in[pos + 1]) + 1;
        pos += 2;
      }
      if (disp > out.size()) return false;
      for (size_t i = 0; i < length && out.size() < size; ++i) out.push_back(out[out.size() - disp]);
    }
  }
  return true;
}

bool Yaz0(const Bytes& in, Bytes& out) {
  if (in.size() < 16) return false;
  const size_t size = Be32(&in[4]);
  size_t pos = 16;
  out.clear();
  out.reserve(size);
  while (out.size() < size) {
    if (pos >= in.size()) return false;
    const uint8_t flags = in[pos++];
    for (int bit = 0; bit < 8 && out.size() < size; ++bit) {
      if (flags & (0x80 >> bit)) {
        if (pos >= in.size()) return false;
        out.push_back(in[pos++]);
        continue;
      }
      if (pos + 1 >= in.size()) return false;
      const uint8_t b0 = in[pos], b1 = in[pos + 1];
      pos += 2;
      const size_t disp = (((b0 & 0xF) << 8) | b1) + 1;
      size_t n = b0 >> 4;
      if (n == 0) {
        if (pos >= in.size()) return false;
        n = in[pos++] + 0x12;
      } else {
        n += 2;
      }
      if (disp > out.size()) return false;
      for (size_t i = 0; i < n && out.size() < size; ++i) out.push_back(out[out.size() - disp]);
    }
  }
  return true;
}

// An archive's bytes, unpacked when they are compressed.
bool Unpack(Bytes& data) {
  Bytes out;
  if (data.size() >= 4 && !std::memcmp(data.data(), "Yaz0", 4)) {
    if (!Yaz0(data, out)) return false;
    data.swap(out);
  } else if (!data.empty() && (data[0] == 0x10 || data[0] == 0x11)) {
    if (!Lz(data, out)) return false;
    data.swap(out);
  }
  return data.size() >= 16 && Be32(data.data()) == 0x55AA382Du;
}

// A file of a U8 archive by its path ("timg/x.tpl"); empty when it is not there.
bool U8File(const Bytes& data, const char* wanted, Bytes& out) {
  const uint32_t root = Be32(&data[4]);
  if (root + 12 > data.size()) return false;
  const uint32_t count = Be32(&data[root + 8]);
  const size_t names = root + size_t(count) * 12;
  if (names > data.size()) return false;
  std::vector<std::pair<std::string, uint32_t>> dirs;  // path so far, index where it ends
  std::string path;
  for (uint32_t i = 0; i < count; ++i) {
    const uint8_t* node = &data[root + i * 12];
    const bool dir = node[0] != 0;
    const uint32_t nameOff = Be32(node) & 0xFFFFFF, off = Be32(node + 4), size = Be32(node + 8);
    while (!dirs.empty() && i >= dirs.back().second) {
      dirs.pop_back();
      path = dirs.empty() ? "" : dirs.back().first;
    }
    if (names + nameOff >= data.size()) return false;
    const char* name = reinterpret_cast<const char*>(&data[names + nameOff]);
    if (dir) {
      if (i != 0) {
        path += name;
        path += '/';
        dirs.emplace_back(path, size);
      }
      continue;
    }
    if (path + name == wanted) {
      if (size_t(off) + size > data.size()) return false;
      out.assign(data.begin() + off, data.begin() + off + size);
      return true;
    }
  }
  return false;
}

void Rgb565(uint16_t v, uint8_t* c) {
  c[0] = uint8_t(((v >> 11) & 31) * 255 / 31);
  c[1] = uint8_t(((v >> 5) & 63) * 255 / 63);
  c[2] = uint8_t((v & 31) * 255 / 31);
  c[3] = 255;
}

void Rgb5a3(uint16_t v, uint8_t* c) {
  if (v & 0x8000) {
    c[0] = uint8_t(((v >> 10) & 31) * 255 / 31);
    c[1] = uint8_t(((v >> 5) & 31) * 255 / 31);
    c[2] = uint8_t((v & 31) * 255 / 31);
    c[3] = 255;
  } else {
    c[0] = uint8_t(((v >> 8) & 15) * 17);
    c[1] = uint8_t(((v >> 4) & 15) * 17);
    c[2] = uint8_t((v & 15) * 17);
    c[3] = uint8_t(((v >> 12) & 7) * 255 / 7);
  }
}

// The first picture of a TPL, as RGBA8. I4, I8, IA4, IA8, RGB565, RGB5A3, RGBA8 and CMPR.
bool DecodeTpl(const Bytes& d, Picture& p) {
  if (d.size() < 12 || Be32(d.data()) != 0x0020AF30u) return false;
  const uint32_t table = Be32(&d[8]);
  if (table + 8 > d.size()) return false;
  const uint32_t header = Be32(&d[table]);
  if (header + 12 > d.size()) return false;
  const int h = Be16(&d[header]), w = Be16(&d[header + 2]);
  const uint32_t fmt = Be32(&d[header + 4]);
  size_t pos = Be32(&d[header + 8]);
  int bw, bh, bpp;
  switch (fmt) {
    case 0: bw = 8; bh = 8; bpp = 4; break;
    case 1: case 2: bw = 8; bh = 4; bpp = 8; break;
    case 3: case 4: case 5: bw = 4; bh = 4; bpp = 16; break;
    case 6: bw = 4; bh = 4; bpp = 32; break;
    case 14: bw = 8; bh = 8; bpp = 4; break;
    default: return false;
  }
  if (w <= 0 || h <= 0 || w > 1024 || h > 1024) return false;
  const size_t blocks = size_t((w + bw - 1) / bw) * ((h + bh - 1) / bh);
  if (pos + blocks * bw * bh * bpp / 8 > d.size()) return false;
  p.rgba.assign(size_t(w) * h * 4, 0);
  p.width = w;
  p.height = h;
  const auto put = [&](int x, int y, const uint8_t* c) {
    if (x < w && y < h) std::memcpy(&p.rgba[(size_t(y) * w + x) * 4], c, 4);
  };
  uint8_t c[4];
  for (int by = 0; by < h; by += bh) {
    for (int bx = 0; bx < w; bx += bw) {
      if (fmt == 14) {
        for (int sub = 0; sub < 4; ++sub) {
          const int sx = bx + (sub & 1) * 4, sy = by + (sub >> 1) * 4;
          const uint16_t c0 = Be16(&d[pos]), c1 = Be16(&d[pos + 2]);
          const uint32_t bits = Be32(&d[pos + 4]);
          pos += 8;
          uint8_t pal[4][4];
          Rgb565(c0, pal[0]);
          Rgb565(c1, pal[1]);
          for (int i = 0; i < 3; ++i) {
            if (c0 > c1) {
              pal[2][i] = uint8_t((2 * pal[0][i] + pal[1][i]) / 3);
              pal[3][i] = uint8_t((pal[0][i] + 2 * pal[1][i]) / 3);
            } else {
              pal[2][i] = uint8_t((pal[0][i] + pal[1][i]) / 2);
              pal[3][i] = 0;
            }
          }
          pal[2][3] = 255;
          pal[3][3] = c0 > c1 ? 255 : 0;
          for (int i = 0; i < 16; ++i) put(sx + i % 4, sy + i / 4, pal[(bits >> (30 - 2 * i)) & 3]);
        }
      } else if (fmt == 6) {
        for (int i = 0; i < 16; ++i) {
          c[3] = d[pos + i * 2];
          c[0] = d[pos + i * 2 + 1];
          c[1] = d[pos + 32 + i * 2];
          c[2] = d[pos + 32 + i * 2 + 1];
          put(bx + i % 4, by + i / 4, c);
        }
        pos += 64;
      } else {
        for (int y = 0; y < bh; ++y) {
          for (int x = 0; x < bw; ++x) {
            const int i = y * bw + x;
            switch (fmt) {
              case 0: {
                const uint8_t v = d[pos + i / 2], n = (x % 2 == 0) ? (v >> 4) : (v & 15);
                c[0] = c[1] = c[2] = uint8_t(n * 17);
                c[3] = 255;
                break;
              }
              case 1: c[0] = c[1] = c[2] = d[pos + i]; c[3] = 255; break;
              case 2: c[0] = c[1] = c[2] = uint8_t((d[pos + i] & 15) * 17); c[3] = uint8_t((d[pos + i] >> 4) * 17); break;
              case 3: c[3] = d[pos + i * 2]; c[0] = c[1] = c[2] = d[pos + i * 2 + 1]; break;
              case 4: Rgb565(Be16(&d[pos + i * 2]), c); break;
              default: Rgb5a3(Be16(&d[pos + i * 2]), c); break;
            }
            put(bx + x, by + y, c);
          }
        }
        pos += size_t(bw) * bh * bpp / 8;
      }
    }
  }
  return true;
}

void LoaderMain(void*) {
  std::string openPath, openInner;
  Bytes archive, inner, tpl;
  bool archiveOk = false, innerOk = false;
  int loaded = 0;
  for (int i = 0; i < kArtCount; ++i) {
    const ArtSpec& a = kArt[i];
    if (openPath != a.archive) {
      openPath = a.archive;
      openInner.clear();
      archiveOk = ReadFile(std::string(kRoot) + a.archive, archive) && Unpack(archive);
    }
    if (!archiveOk) continue;
    const Bytes* from = &archive;
    if (a.inner) {
      if (openInner != a.inner) {
        openInner = a.inner;
        innerOk = U8File(archive, a.inner, inner) && Unpack(inner);
      }
      if (!innerOk) continue;
      from = &inner;
    }
    if (U8File(*from, a.texture, tpl) && DecodeTpl(tpl, g_pictures[i])) {
      g_pictures[i].ready.store(true, std::memory_order_release);
      ++loaded;
    }
  }
  std::fprintf(stderr, "[menu] %d of %d pictures read from the disc files\n", loaded, kArtCount);
  g_state = 2;
}

void StartLoader() {
  int expected = 0;
  if (!g_state.compare_exchange_strong(expected, 1)) return;
  static Thread thread;
  // Low priority, and any core: the game keeps its own.
  if (R_FAILED(threadCreate(&thread, LoaderMain, nullptr, nullptr, 0x20000, 0x3B, -2)) || R_FAILED(threadStart(&thread))) {
    std::fprintf(stderr, "[menu] could not start the picture loader\n");
    g_state = 2;
  }
}

}  // namespace

// The picture called `key` (see kArt), or false while it is not ready or not there. The first call
// starts reading them all. The pixels stay valid for the whole run.
extern "C" bool WsportsMenuArt(const char* key, const uint8_t** rgba, int* width, int* height) {
  StartLoader();
  for (int i = 0; i < kArtCount; ++i) {
    if (std::strcmp(kArt[i].key, key) != 0) continue;
    if (!g_pictures[i].ready.load(std::memory_order_acquire)) return false;
    *rgba = g_pictures[i].rgba.data();
    *width = g_pictures[i].width;
    *height = g_pictures[i].height;
    return true;
  }
  return false;
}
