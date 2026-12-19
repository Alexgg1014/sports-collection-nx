#!/usr/bin/env python3
"""Version 1.1 edits to the staged toolkit that both games need. Run by extra_edits.py; each edit is
skipped when its text is already there, so this file can also be run again on a staged tree:
    python edits_11.py <staged tree, e.g. build/ws-wsr>
"""
import sys
from pathlib import Path

WS = Path(sys.argv[1])
AURORA = "build/wiicompiled-fpscr/aurora-main/lib/"


def edit(rel, marker, *pairs):
    path = WS / rel
    text = path.read_bytes().decode("utf8")
    if marker in text:
        return
    crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")
    for old, new in pairs:
        if text.count(old) != 1:
            sys.exit(f"{rel}: expected once, found {text.count(old)}: {old[:80]!r}")
        text = text.replace(old, new)
    path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf8"))


# Swordplay's Speed Slice closed after a minute of play (console, 1.0; reproduced on the PC test build): the
# frame's vertex arrays go to a fixed 8 MiB storage buffer, and when a frame needed more the buffer called
# abort(). The game invalidates the vertex cache before every object, so each draw uploaded all its arrays
# again, and the sliced pieces made that grow through the round (1 MiB to 7.4 MiB per frame, then the abort).
edit(AURORA + "gfx/common.cpp", "storage_fits",
     ("  mapBuffer(g_storage, StorageBufferSize);\n",
      "  mapBuffer(g_storage, StorageBufferSize);\n  ++g_storageFrame;\n"),
     ("Range push_storage(const uint8_t* data, size_t length) {\n",
      "// Whether this frame's storage still holds `length` bytes: past the end, push_storage aborts.\n"
      "bool storage_fits(size_t length) {\n"
      "  const size_t align = g_cachedLimits.minStorageBufferOffsetAlignment;\n"
      "  return g_storage.size() + length + align <= StorageBufferSize;\n"
      "}\n"
      "uint64_t storage_frame() { return g_storageFrame; }\n"
      "Range push_storage(const uint8_t* data, size_t length) {\n"),
     ('static Module Log("aurora::gfx");\n',
      'static Module Log("aurora::gfx");\nstatic uint64_t g_storageFrame = 0;  // counts the mappings of g_storage, one a frame\n'))

edit(AURORA + "gfx/common.hpp", "storage_fits",
     ("Range push_storage(const uint8_t* data, size_t length);\n",
      "Range push_storage(const uint8_t* data, size_t length);\n"
      "bool storage_fits(size_t length);\n"
      "uint64_t storage_frame();\n"))

edit(AURORA + "gx/command_processor.cpp", "push_array_once",
     ("""    auto& array = g_gxState.arrays[i];
    if (array.cachedRange.size > 0) {
      ranges.vaRanges[i - GX_VA_POS] = array.cachedRange;
    } else {
      const auto range = gfx::push_storage(static_cast<const uint8_t*>(array.data), array.size);
      ranges.vaRanges[i - GX_VA_POS] = range;
      array.cachedRange = range;
    }
  }
""", """    auto& array = g_gxState.arrays[i];
    if (array.cachedRange.size > 0) {
      ranges.vaRanges[i - GX_VA_POS] = array.cachedRange;
    } else {
      const auto range = push_array_once(array.data, array.size);
      if (range.size == 0) {
        return;  // the frame's storage is full: this draw is left out, not the game
      }
      ranges.vaRanges[i - GX_VA_POS] = range;
      array.cachedRange = range;
    }
  }
"""),
     ("static const CachedIndexTemplate& cached_index_template(GXPrimitive prim, u16 vtxCount) {\n",
      """// A vertex array goes to the frame's storage once, however often the game invalidates the vertex cache:
// the same bytes are found again by address, size and a hash of the contents (the CPU may rewrite an array
// between two draws). If the storage is full anyway the draw is skipped instead of aborting.
struct ArrayUploadKey {
  const void* data;
  u32 size;
  HashType hash;
  bool operator==(const ArrayUploadKey& o) const { return data == o.data && size == o.size && hash == o.hash; }
};
struct ArrayUploadKeyHash {
  size_t operator()(const ArrayUploadKey& k) const {
    return static_cast<size_t>(k.hash ^ (reinterpret_cast<uintptr_t>(k.data) * 0x9E3779B97F4A7C15ull) ^ k.size);
  }
};

static gfx::Range push_array_once(const void* data, u32 size) {
  static absl::flat_hash_map<ArrayUploadKey, gfx::Range, ArrayUploadKeyHash> uploaded;
  static uint64_t frame = ~0ull;
  if (frame != gfx::storage_frame()) {
    frame = gfx::storage_frame();
    uploaded.clear();
  }
  // Hashing costs the GX worker time on every upload, so it starts only once half the storage is used.
  if (gfx::storage_fits(size_t{size} + (4u << 20))) {
    return gfx::push_storage(static_cast<const uint8_t*>(data), size);
  }
  const ArrayUploadKey key{data, size, xxh3_hash_s(data, size)};
  if (const auto it = uploaded.find(key); it != uploaded.end()) {
    return it->second;
  }
  if (!gfx::storage_fits(size)) {
    static uint32_t warned = 0;
    if (warned++ < 5) {
      std::fprintf(stderr, "[gx] vertex storage full this frame: draw skipped (%u bytes)\\n", size);
    }
    return {};
  }
  const auto range = gfx::push_storage(static_cast<const uint8_t*>(data), size);
  uploaded.emplace(key, range);
  return range;
}

static const CachedIndexTemplate& cached_index_template(GXPrimitive prim, u16 vtxCount) {\n"""))
