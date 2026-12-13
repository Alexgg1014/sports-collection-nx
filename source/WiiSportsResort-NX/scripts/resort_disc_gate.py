# Disc extraction for Wii Sports Resort (copied from Wii Sports-NX scripts/wsports_disc_gate.py), applied to the staged KartPadNX extractor (switch/src/runtime) and
# runtime host. KartPadNX's extractor only takes Mario Kart Wii PAL (RMCP01) and writes the whole
# partition. This port runs the Resort of the "Wii Sports + Wii Sports Resort" pack (SP2E01), laid
# out as scripts/prepare_disc.py does: US/sys/resort/* at the root, plus banner.tpl, opening.bnr,
# Layout/, sys/mpls_movie/, and the Home Menu files under both HomeButton2/ and HomeMenu/.
# Usage: resort_disc_gate.py <staged ws dir> <repo root>
import shutil
import sys
from pathlib import Path

H_OLD = "    bool skipExisting = false;\n};\n"
H_NEW = """    bool skipExisting = false;
    // This game: the disc id to accept (null keeps the Mario Kart PAL rev0 check) and a path map.
    // remap gets the FST path without its leading '/' and fills the output paths under files/;
    // none skips the file.
    const char* expectedId = nullptr;
    void (*remap)(const std::string& path, std::vector<std::string>& out) = nullptr;
};
"""
H_INC_OLD = "#include <string>\n\n#include \"wii_crypto.h\""
H_INC_NEW = "#include <string>\n#include <vector>\n\n#include \"wii_crypto.h\""

VALIDATE_OLD = """    ValidationResult v = disc.validateIsMarioKartWiiPalRev0();
    if (!v.ok) {
        return fail("Not a supported dump: " + v.message);
    }
"""
VALIDATE_NEW = """    if (opts.expectedId != nullptr) {
        DiscId id{};
        if (!disc.readDiscId(id)) return fail("Cannot read the disc id: " + disc.error());
        if (!id.wiiMagic) return fail("Not a Wii disc.");
        if (std::strcmp(id.id, opts.expectedId) != 0)
            return fail(std::string("Wrong game: found ") + id.id + ", this port needs " + opts.expectedId + ".");
    } else {
        ValidationResult v = disc.validateIsMarioKartWiiPalRev0();
        if (!v.ok) {
            return fail("Not a supported dump: " + v.message);
        }
    }
"""

TALLY_OLD = """    for (const FstNode& n : nodes) {
        if (!n.isDir) {
            ++filesTotal;
            bytesTotal += n.size;
        }
    }
"""
TALLY_NEW = """    std::vector<std::string> outs;
    for (const FstNode& n : nodes) {
        if (!n.isDir) {
            if (opts.remap) {
                outs.clear();
                opts.remap(n.path.empty() || n.path[0] != '/' ? n.path : n.path.substr(1), outs);
                if (outs.empty()) continue;
            }
            ++filesTotal;
            bytesTotal += n.size;
        }
    }
"""

LOOP_OLD = """        const std::string rel = n.path.empty() || n.path[0] != '/' ? n.path : n.path.substr(1);
        const std::string outPath = filesDir + "/" + rel;
        if (n.isDir) {
"""
LOOP_NEW = """        const std::string rel = n.path.empty() || n.path[0] != '/' ? n.path : n.path.substr(1);
        std::string outPath = filesDir + "/" + rel;
        std::string extraPath;  // a second copy (Home Menu files go to HomeButton2/ and HomeMenu/)
        if (opts.remap) {
            if (n.isDir) continue;  // parents are created per file
            outs.clear();
            opts.remap(rel, outs);
            if (outs.empty()) continue;
            outPath = filesDir + "/" + outs[0];
            if (outs.size() > 1) extraPath = filesDir + "/" + outs[1];
        }
        if (n.isDir) {
"""

COPY_OLD = """        completedManifest.push_back({n.size, actualHash});
        ++r.filesExtracted;
"""
COPY_NEW = """        if (!extraPath.empty()) {
            const std::string extraParent = parentDir(extraPath);
            if (!extraParent.empty() && !makeDirs(extraParent))
                return fail("Cannot create directory " + extraParent + ".");
            std::uint64_t extraBytes = 0, extraHash = 0;
            if (!writeLogicalRange(src, n.offset, n.size, extraPath, stagingDir, extraBytes,
                                   extraHash, opts, nullptr, aborted)) {
                return fail(aborted ? "Aborted by user." :
                            "Failed to write " + extraPath + ": " + src.error());
            }
        }
        completedManifest.push_back({n.size, actualHash});
        ++r.filesExtracted;
"""


def patch(path: Path, pairs, marker: str) -> None:
    text = path.read_text()
    if marker in text:
        return
    for old, new in pairs:
        if text.count(old) != 1:
            sys.exit(f"{path.name}: anchor not found: {old.strip()[:70]}")
        text = text.replace(old, new, 1)
    path.unlink()  # may be a hard link into the toolkit
    path.write_text(text, newline="\n")


def main(ws: Path, root: Path) -> None:
    rt = ws / "switch/src/runtime"
    patch(rt / "disc_extractor.h", [(H_INC_OLD, H_INC_NEW), (H_OLD, H_NEW)], "expectedId")
    patch(rt / "disc_extractor.cpp", [(VALIDATE_OLD, VALIDATE_NEW), (TALLY_OLD, TALLY_NEW),
                                      (LOOP_OLD, LOOP_NEW), (COPY_OLD, COPY_NEW)], "opts.expectedId")
    host = ws / "switch/src/runtime_host_switch.cpp"
    host.unlink()
    shutil.copy(root / "platform/switch/resort_runtime_host.cpp", host)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
