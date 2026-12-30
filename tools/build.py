#!/usr/bin/env python3
"""Build the structure ports for Minecraft Java 26.2 through 26.4.1."""

import argparse
import os
import shutil
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_dungeons
import build_ocean
import build_mineshafts
import build_witch_huts
import build_jungle_temples
import build_desert_temple
import build_extras
import build_expansions
import difficulty
import structure_overrides
import modern
from pathlib import Path
from verify import verify

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "mydatapack")

ZIP_PATH = os.path.join(ROOT, "mydatapack.zip")

# 26.1.2 = [101, 1], 26.2 = [107, 1]
PACK_FORMAT_MAJOR = 107
PACK_FORMAT_MINOR = 1

DESCRIPTION = [
    "Dungeons",
    "Ocean Monuments",
    "Mineshafts",
    "Witch Huts",
    "Jungle & Desert Temples",
    "Extras",
    "Strongholds",
    "Nether Fortresses",
    "Bridges",
    "End Ruins",
]


def write_pack_mcmeta():
    build_dungeons.write_json(os.path.join(OUT, "pack.mcmeta"), {
        "pack": {
            "description": "Structura - YUNG's Port (unofficial) • " + ", ".join(DESCRIPTION),
            "min_format": [PACK_FORMAT_MAJOR, PACK_FORMAT_MINOR],
            "max_format": modern.OVERLAY["max_format"],
        },
        "overlays": {"entries": [modern.OVERLAY]},
    })


def package_zip():
    # Preserve the previous release if validation fails.
    target = Path(ZIP_PATH)
    pending = target.with_suffix(".pending.zip")
    try:
        with zipfile.ZipFile(pending, "w") as archive:
            for path in sorted(Path(OUT).rglob("*")):
                if path.is_file():
                    entry = zipfile.ZipInfo(path.relative_to(OUT).as_posix())
                    entry.external_attr = 0o100644 << 16
                    archive.writestr(entry, path.read_bytes(), zipfile.ZIP_DEFLATED)
        verify(pending)
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)


def build(*, boost_difficulty=True):
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    build_dungeons.build()
    build_ocean.build()
    build_mineshafts.build()
    build_witch_huts.build()
    build_jungle_temples.build()
    build_desert_temple.build()
    build_extras.build()
    build_expansions.build(OUT)
    structure_overrides.apply(OUT)
    if boost_difficulty:
        difficulty.apply(OUT)
    else:
        print("difficulty: keeping converted spawner, mob and spawn group values")
    modern.apply(OUT)
    write_pack_mcmeta()
    for name in ("LICENSE", "COPYING", "NOTICE.txt"):
        shutil.copyfile(os.path.join(ROOT, name), os.path.join(OUT, name))
    package_zip()
    print("packaged:", ZIP_PATH)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-difficulty-boost", action="store_true",
        help="Skip Structura's extra spawner, mob attribute and spawn group boosts.",
    )
    build(boost_difficulty=not parser.parse_args().no_difficulty_boost)
