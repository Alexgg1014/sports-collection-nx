"""perf.cfg `wsports_banner_diag 1`: what happens on the Switch to the boxing banners (FIGHT, ROUND, KO, count).

On the PC they draw. On the Switch they do not, and the count shows a black disc. They are g3d models
(US/SportsStatic/local.carc G3D/box_*_model.brres) whose material alpha is 0: FIGHT, KO and the count
only show because a colour animation (CLR0) raises TEV register C0's alpha for about 60 frames. ROUND
uses a texture-matrix animation (SRT0) over a mask, through the post-transform matrices. Their
textures have sizes nothing else in the fight uses, so they identify the draw:

    I8 512x256 (FIGHT, KO), I8 512x277 (KO indirect), I8 256x256 (count), I8 32x512 (ROUND mask),
    I4 512x128 (ROUND text)

A menu draw also has an I8 512x256 texture, with an IA8 64x64 one beside it; it is left out.

Logs:
  [banner] load ...   the game binds one of those textures (runtime, GXLoadTexObj)
  [banner] frame ...  a draw with one reaches Aurora's pipeline state: viewport, projection, position
                      matrix, textures, dual-texture flag and the post-transform matrices its texgens
                      use, then the full [gx_diag] DRAW dump (TEV stages, colour registers, blend)

run57 answered the first question: ROUND reaches Aurora with the file's TEV stages, an additive blend,
depth compare on and depth writes off, at ~550 units with a near plane of ~1, so its depth is close to
the far plane. perf.cfg `wsports_banner_nodepth 1` turns the depth compare off for these draws only:
if they show then, the Switch depth buffer hides them.
"""

# Runtime: hle/gx/gx_texture.cpp, GX__LoadTexObj, after the gx_diag copy report.
LOAD_EDITS = [(
    "    if (!IsReasonableTextureDimensions(meta.width, meta.height)) {\n",
    "    {\n"
    "        // perf.cfg `wsports_banner_diag 1`: the boxing banners' textures (scripts/banner_diag_edits.py).\n"
    "        static const bool bannerDiag = kartpad_opt != nullptr && kartpad_opt(\"wsports_banner_diag\", 0) != 0;\n"
    "        static uint32_t bannerLoads = 0;\n"
    "        const uint32_t w = meta.width, h = meta.height;\n"
    "        const bool banner = (meta.format == 1u && ((w == 512 && (h == 256 || h == 277)) || (w == 256 && h == 256) ||\n"
    "                                                   (w == 32 && h == 512))) ||\n"
    "                            (meta.format == 0u && w == 512 && h == 128);\n"
    "        if (bannerDiag && banner && bannerLoads < 120) {\n"
    "            ++bannerLoads;\n"
    "            std::fprintf(stderr, \"[banner] load tid=%u tex=0x%08x %ux%u fmt=%u\\n\", tid, meta.dataAddr, w, h,\n"
    "                         meta.format);\n"
    "        }\n"
    "    }\n"
    "    if (!IsReasonableTextureDimensions(meta.width, meta.height)) {\n",
)]

# Aurora: lib/gx/gx.cpp, where the pipeline state of a draw is built (the gx_diag DRAW dump).
AURORA_EDITS = [
    ("#include <cstdio>\n#include \"gx.hpp\"\n",
     "#include <cstdio>\n#include \"gx.hpp\"\n"
     "extern \"C\" int kartpad_opt(const char* key, int fallback) __attribute__((weak));\n"),
    ("  // gx_diag: one-shot dump of the full draw state, armed by the runtime (EFB-copy bind diagnostics).\n"
     "  if (aurora_diag_dump_draws.load(std::memory_order_relaxed) > 0) {\n"
     "    aurora_diag_dump_draws.fetch_sub(1, std::memory_order_relaxed);\n",
     "  // Wii Sports' boxing banners (scripts/banner_diag_edits.py): perf.cfg `wsports_banner_diag 1` dumps\n"
     "  // a draw of one at most every 10 frames and 160 times; `wsports_banner_nodepth 1` turns its depth\n"
     "  // compare off.\n"
     "  bool bannerDraw = false;\n"
     "  {\n"
     "    static const bool bannerDiag = kartpad_opt != nullptr && kartpad_opt(\"wsports_banner_diag\", 0) != 0;\n"
     "    static const bool bannerNoDepth = kartpad_opt != nullptr && kartpad_opt(\"wsports_banner_nodepth\", 0) != 0;\n"
     "    static uint32_t bannerDumps = 0;\n"
     "    static uint32_t bannerFrame = 0;\n"
     "    if (bannerDiag || bannerNoDepth) {\n"
     "      // The materials' exact texture sets: FIGHT and KO (I8 512x256) and the count (I8 256x256) with\n"
     "      // box_env (I8 64x64) as texture 1; ROUND with its I8 32x512 mask as texture 0. A menu draw and an\n"
     "      // offscreen 256x256 pass have look-alike first textures (run57, run59).\n"
     "      const auto& m0 = g_gxState.loadedTextures[0];\n"
     "      const auto& m1 = g_gxState.loadedTextures[1];\n"
     "      const bool envBeside = m1.width() == 64 && m1.height() == 64 && m1.format() == GX_TF_I8;\n"
     "      const bool banner = (envBeside && m0.format() == GX_TF_I8 &&\n"
     "                           ((m0.width() == 512 && m0.height() == 256) || (m0.width() == 256 && m0.height() == 256))) ||\n"
     "                          (m0.format() == GX_TF_I8 && m0.width() == 32 && m0.height() == 512);\n"
     "      if (banner && bannerNoDepth) {\n"
     "        config.depthCompare = false;\n"
     "      }\n"
     "      const uint32_t frame = gfx::current_frame();\n"
     "      if (banner && bannerDiag && bannerDumps < 160 && (bannerDumps == 0 || frame - bannerFrame >= 10)) {\n"
     "        bannerDraw = true;\n"
     "        bannerFrame = frame;\n"
     "        ++bannerDumps;\n"
     "        const auto& vp = g_gxState.logicalViewport;\n"
     "        const auto& sc = g_gxState.logicalScissor;\n"
     "        std::fprintf(stderr, \"[banner] frame=%u prim=%d vp=%.0f,%.0f,%.0f,%.0f z=%.3f,%.3f sc=%d,%d,%d,%d cull=%d \"\n"
     "                     \"proj=%d p00=%.3f p11=%.3f p22=%.6f p23=%.3f dualTex=%u nodepth=%d\\n\",\n"
     "                     frame, (int)primitive, vp.left, vp.top, vp.width, vp.height, vp.znear, vp.zfar, sc.x, sc.y,\n"
     "                     sc.width, sc.height, (int)g_gxState.cullMode, (int)g_gxState.projType, g_gxState.proj.m0.x(),\n"
     "                     g_gxState.proj.m1.y(), g_gxState.proj.m2.z(), g_gxState.proj.m2.w(), g_gxState.dualTex,\n"
     "                     bannerNoDepth ? 1 : 0);\n"
     "        if (g_gxState.currentPnMtx < g_gxState.pnMtx.size()) {\n"
     "          const auto& m = g_gxState.pnMtx[g_gxState.currentPnMtx].pos;\n"
     "          std::fprintf(stderr, \"[banner]  pnmtx%u row0=%.3f,%.3f,%.3f,%.3f row1=%.3f,%.3f,%.3f,%.3f row2=%.3f,%.3f,%.3f,%.3f\\n\",\n"
     "                       g_gxState.currentPnMtx, m.m0.x(), m.m0.y(), m.m0.z(), m.m0.w(), m.m1.x(), m.m1.y(), m.m1.z(),\n"
     "                       m.m1.w(), m.m2.x(), m.m2.y(), m.m2.z(), m.m2.w());\n"
     "        }\n"
     "        for (u32 i = 0; i < g_gxState.numTexGens && i < 3; ++i) {\n"
     "          const u32 post = static_cast<u32>(g_gxState.tcgs[i].postMtx);\n"
     "          if (post >= GX_PTTEXMTX0 && post < GX_PTIDENTITY) {\n"
     "            const u32 idx = (post - GX_PTTEXMTX0) / 3;\n"
     "            if (idx < g_gxState.ptTexMtxs.size()) {\n"
     "              const auto& m = g_gxState.ptTexMtxs[idx];\n"
     "              std::fprintf(stderr, \"[banner]  tcg%u post%u row0=%.3f,%.3f,%.3f,%.3f row1=%.3f,%.3f,%.3f,%.3f row2=%.3f,%.3f,%.3f,%.3f\\n\",\n"
     "                           i, idx, m.m0.x(), m.m0.y(), m.m0.z(), m.m0.w(), m.m1.x(), m.m1.y(), m.m1.z(), m.m1.w(),\n"
     "                           m.m2.x(), m.m2.y(), m.m2.z(), m.m2.w());\n"
     "            }\n"
     "          }\n"
     "        }\n"
     "        for (u32 i = 0; i < 3; ++i) {\n"
     "          const auto& o = g_gxState.loadedTextures[i];\n"
     "          std::fprintf(stderr, \"[banner]  map%u %ux%u fmt=%d data=%p copy=%d\\n\", i, (unsigned)o.width(),\n"
     "                       (unsigned)o.height(), (int)o.format(), o.data, find_copy_texture_for_texobj(o) != nullptr ? 1 : 0);\n"
     "        }\n"
     "      }\n"
     "    }\n"
     "  }\n"
     "  // gx_diag: one-shot dump of the full draw state, armed by the runtime (EFB-copy bind diagnostics).\n"
     "  if (bannerDraw || aurora_diag_dump_draws.load(std::memory_order_relaxed) > 0) {\n"
     "    if (!bannerDraw) aurora_diag_dump_draws.fetch_sub(1, std::memory_order_relaxed);\n"),
]


def apply(path, pairs, label):
    """Edit one file in place (LF or CRLF kept); unlink first, since the toolkit copy is hard-linked."""
    import sys
    raw = path.read_bytes().decode("utf8", "surrogateescape")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for old, new in pairs:
        if text.count(old) != 1:
            sys.exit(f"{label}: expected text not found: {old[:80]!r}")
        text = text.replace(old, new, 1)
    path.unlink()
    path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf8", "surrogateescape"))
