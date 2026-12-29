#!/usr/bin/env python3
"""Build the YUNG's Extras portion of mydatapack.

Extras places its NBT templates through custom feature types, which a datapack
cannot register. Each feature family is therefore converted into a small
vanilla jigsaw structure (single template per placement, anchored to the
heightmap) with a structure set whose frequency matches the mod's
rarity_filter chances:

  * templates are padded so their content sits in the middle of the placement
    chunk (the mod centers templates on a random in-chunk position)
  * feature processors are baked (desert well archaeology, swamp pillar decay)
  * vanilla desert wells are disabled

The mod repo is expected at upstream/YUNGs-Extras (override with the
YUNGS_EXTRAS_SRC environment variable).
"""

import glob
import json
import os
import random
import shutil
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nbt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EX_REPO = os.environ.get(
    "YUNGS_EXTRAS_SRC", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "upstream", "YUNGs-Extras"))
SRC = os.path.join(EX_REPO, "Common/src/main/resources/data/yungsextras")
OUT = os.path.join(ROOT, "mydatapack")
OUT_DATA = os.path.join(OUT, "data/yungsextras")

STRUCT_SRC = os.path.join(SRC, "structure")
LOOT_SRC = os.path.join(SRC, "loot_table")

DESERT_BIOMES = "#yungsextras:has_structure/desert_decorations"
SWAMP_BIOMES = "#yungsextras:has_structure/swamp_structures"

# family -> dict(templates, weights, start_height, biomes, processor, frequency)
FAMILIES = {
    "desert_wells": {
        "templates": [
            "desert/wells/well_sm", "desert/wells/well_md",
            "desert/wells/well_lg", "desert/wells/dry_well_sm",
            "desert/wells/dry_well_md", "desert/wells/dry_well_lg",
            "desert/wells/wishing_well_sm", "desert/wells/wishing_well_md",
            "desert/wells/wishing_well_lg",
        ],
        "start_height": -6,
        "biomes": DESERT_BIOMES,
        "processor": "well",
        "frequency": 9 / 1200,
    },
    "desert_obelisks": {
        "templates": [
            "desert/obelisk/obelisk", "desert/obelisk/obelisk_creeper",
            "desert/obelisk/obelisk_ruined", "desert/obelisk/obelisk_rare",
        ],
        "weights": [30, 30, 30, 7],
        "start_height": 1,
        "biomes": DESERT_BIOMES,
        "processor": None,
        "frequency": 3 / 700 + 1 / 3000,
    },
    "desert_chillzones": {
        "templates": ["desert/misc/chillzone"],
        "start_height": 1,
        "biomes": DESERT_BIOMES,
        "processor": None,
        "frequency": 1 / 1000,
    },
    "desert_giant_torches": {
        "templates": ["desert/misc/giant_torch"],
        "start_height": 1,
        "biomes": DESERT_BIOMES,
        "processor": None,
        "frequency": 1 / 700,
    },
    "desert_ruins": {
        "templates": ["desert/misc/ruins_0"],
        "start_height": 0,
        "biomes": DESERT_BIOMES,
        "processor": None,
        "frequency": 1 / 1000,
    },
    "swamp_arches": {
        "templates": ["swamp/arch/swamp_arch_%d" % i for i in range(11)],
        "start_height": 0,
        "biomes": SWAMP_BIOMES,
        "processor": "swamp",
        "frequency": 11 / 2400,
    },
    "swamp_double_arches": {
        "templates": ["swamp/double_arch/swamp_double_arch_%d" % i
                      for i in range(22)],
        "start_height": 0,
        "biomes": SWAMP_BIOMES,
        "processor": "swamp",
        "frequency": 22 / 2400,
    },
    "swamp_cubbies": {
        "templates": ["swamp/cubby/swamp_cubby_%d" % i for i in range(8)],
        "start_height": 0,
        "biomes": SWAMP_BIOMES,
        "processor": "swamp",
        "frequency": 8 / 2000,
    },
    "swamp_churches": {
        "templates": ["swamp/misc/swamp_church"],
        "start_height": 0,
        "biomes": SWAMP_BIOMES,
        "processor": "swamp",
        "frequency": 1 / 3000,
    },
    "swamp_ogres": {
        "templates": ["swamp/misc/swamp_ogre_0"],
        "start_height": 0,
        "biomes": SWAMP_BIOMES,
        "processor": "swamp",
        "frequency": 1 / 3000,
    },
    "swamp_pillars": {
        "templates": ["swamp/pillar/swamp_pillar_%d" % i for i in range(3)],
        "start_height": 0,
        "biomes": SWAMP_BIOMES,
        "processor": "swamp",
        "frequency": 3 / 1400,
    },
}

CANDLE_BLOCKS = [
    "minecraft:candle", "minecraft:white_candle", "minecraft:gray_candle",
    "minecraft:light_gray_candle", "minecraft:brown_candle",
    "minecraft:green_candle", "minecraft:purple_candle",
    "minecraft:black_candle",
]


# ---------------------------------------------------------------------------
# NBT helpers
# ---------------------------------------------------------------------------

def comp(d):
    return nbt.Tag(nbt.TAG_COMPOUND, d)


def s(value):
    return nbt.Tag(nbt.TAG_STRING, value)


def i(value):
    return nbt.Tag(nbt.TAG_INT, int(value))


def dbl(value):
    return nbt.Tag(nbt.TAG_DOUBLE, float(value))


def lst(type_, items):
    return nbt.Tag(nbt.TAG_LIST, [
        item if isinstance(item, nbt.Tag) else nbt.Tag(type_, item) for item in items
    ])


def state_entry(name, props=None):
    d = {"Name": s(name)}
    if props:
        d["Properties"] = comp({k: s(str(v)) for k, v in props.items()})
    return comp(d)


def entry_name(entry):
    return nbt.get(entry.value, "Name")


def entry_props(entry):
    props = entry.value.get("Properties")
    if not props:
        return {}
    return {k: v.value for k, v in props.value.items()}


def block_pos(bv):
    return tuple(t.value for t in bv["pos"].value)


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def pick(rng, default, entries):
    target = rng.random()
    bottom = 0.0
    for value, probability in entries:
        if bottom <= target < bottom + probability:
            return value
        bottom += probability
    return default


STONE_BRICKS = ("minecraft:stone_bricks", [
    ("minecraft:mossy_stone_bricks", 0.45),
    ("minecraft:cracked_stone_bricks", 0.45)])
STONE_BRICK_STAIRS = ("minecraft:stone_brick_stairs", [
    ("minecraft:mossy_stone_brick_stairs", 0.6)])


# ---------------------------------------------------------------------------
# Baking
# ---------------------------------------------------------------------------

class TemplateBaker:
    def __init__(self, rel_path, processor):
        self.rel_path = rel_path
        self.processor = processor
        self.rng = random.Random("yungsextras|" + rel_path)
        root_name, tag = nbt.load(os.path.join(STRUCT_SRC, rel_path + ".nbt"))
        self.root_name = root_name
        self.tag = tag
        self.d = tag.value
        self.palette = self.d["palette"].value
        self.blocks = self.d["blocks"].value
        self.size = [t.value for t in self.d["size"].value]
        self.state_cache = {}

    def add_state(self, name, props=None):
        key = (name, tuple(sorted((props or {}).items())))
        idx = self.state_cache.get(key)
        if idx is None:
            self.palette.append(state_entry(name, props))
            idx = len(self.palette) - 1
            self.state_cache[key] = idx
        return idx

    def set_state(self, bv, name, props=None, drop_nbt=False):
        bv["state"] = i(self.add_state(name, props))
        if drop_nbt:
            bv.pop("nbt", None)

    def set_nbt(self, bv, data):
        if data is None:
            bv.pop("nbt", None)
        else:
            bv["nbt"] = comp(data)

    # -- processors ---------------------------------------------------------
    def set_sus_sand(self, bv, loot_table):
        self.set_state(bv, "minecraft:suspicious_sand", drop_nbt=True)
        self.set_nbt(bv, {"LootTable": s(loot_table)})

    def bake_well(self):
        brown = []
        yellow = []
        for btag in self.blocks:
            bv = btag.value
            name = entry_name(self.palette[bv["state"].value])
            if name == "minecraft:brown_stained_glass":
                brown.append(bv)
            elif name == "minecraft:yellow_stained_glass":
                yellow.append(bv)
        max_sus = self.rng.randint(2, 4)
        placed = 0
        candidates = []
        for bv in brown:
            if placed < max_sus and self.rng.random() < 0.1:
                self.set_sus_sand(bv, "minecraft:archaeology/desert_well")
                placed += 1
            else:
                self.set_state(bv, "minecraft:sand", drop_nbt=True)
                candidates.append(bv)
        for bv in candidates:
            if placed >= 2:
                break
            self.set_sus_sand(bv, "minecraft:archaeology/desert_well")
            placed += 1
        extra = self.rng.randint(2, 4)
        for bv in yellow:
            if extra > 0 and self.rng.random() < 0.4:
                self.set_sus_sand(bv, "yungsextras:desert/extra_archeology")
                extra -= 1
            else:
                self.set_state(bv, "minecraft:sand", drop_nbt=True)

    def process_swamp(self, bv, name, props):
        if name == "minecraft:gray_stained_glass":
            # dynamic fill below pillars is skipped; the marker still becomes
            # stone bricks
            out = pick(self.rng, *STONE_BRICKS)
            self.set_state(bv, out, drop_nbt=True)
            return
        if name == "minecraft:light_gray_stained_glass":
            out = pick(self.rng, *STONE_BRICK_STAIRS)
            self.set_state(bv, out, {
                "facing": self.rng.choice(["north", "south", "east", "west"])},
                drop_nbt=True)
            return
        if name == "minecraft:stone_bricks":
            out = pick(self.rng, *STONE_BRICKS)
            self.set_state(bv, out)
            return
        if name == "minecraft:stone_brick_stairs":
            out = pick(self.rng, *STONE_BRICK_STAIRS)
            self.set_state(bv, out, props)
            return
        if name == "minecraft:green_candle":
            count = self.rng.randint(1, 4)
            lit = "true" if self.rng.random() < 0.1 else "false"
            candle = self.rng.choice(CANDLE_BLOCKS)
            self.set_state(bv, candle, {
                "candles": str(count), "lit": lit, "waterlogged": "false"})
            return

    def process(self, bv):
        entry = self.palette[bv["state"].value]
        name = entry_name(entry)
        props = entry_props(entry)
        if self.processor == "swamp":
            self.process_swamp(bv, name, props)

    def pad(self):
        """Shift content so it sits in the middle of a 16x16 placement chunk."""
        dx = max(0, (16 - self.size[0]) // 2)
        dz = max(0, (16 - self.size[2]) // 2)
        if dx == 0 and dz == 0:
            return
        for btag in self.blocks:
            bv = btag.value
            pos = bv["pos"].value
            pos[0] = i(pos[0].value + dx)
            pos[2] = i(pos[2].value + dz)
        entities = self.d.get("entities")
        if entities is not None:
            for etag in entities.value:
                ev = etag.value
                pos = ev["pos"].value
                pos[0] = dbl(pos[0].value + dx)
                pos[2] = dbl(pos[2].value + dz)
                block_pos_tag = ev["blockPos"].value
                block_pos_tag[0] = i(block_pos_tag[0].value + dx)
                block_pos_tag[2] = i(block_pos_tag[2].value + dz)
        self.d["size"] = lst(nbt.TAG_INT, [
            i(self.size[0] + dx), i(self.size[1]), i(self.size[2] + dz)])

    def bake(self):
        if self.processor == "well":
            self.bake_well()
        else:
            for btag in self.blocks:
                self.process(btag.value)
        self.pad()
        return self.root_name, self.tag


# ---------------------------------------------------------------------------
# Datapack generation
# ---------------------------------------------------------------------------

def bake_variants():
    variants = {}
    names = set()
    for family, spec in FAMILIES.items():
        for template in spec["templates"]:
            src_path = os.path.join(STRUCT_SRC, template + ".nbt")
            if not os.path.exists(src_path):
                raise FileNotFoundError("missing template " + template)
            baker = TemplateBaker(template, spec.get("processor"))
            root_name, tag = baker.bake()
            out_rel = "baked/" + template
            out_path = os.path.join(OUT_DATA, "structure", out_rel + ".nbt")
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            nbt.save(out_path, tag, root_name)
            variants[template] = "yungsextras:" + out_rel
            names.add(template)
    return variants


def write_pools(variants):
    for family, spec in FAMILIES.items():
        weights = spec.get("weights") or [1] * len(spec["templates"])
        elements = []
        for template, weight in zip(spec["templates"], weights):
            elements.append({
                "weight": weight,
                "element": {
                    "element_type": "minecraft:single_pool_element",
                    "location": variants[template],
                    "processors": "minecraft:empty",
                    "projection": "rigid",
                },
            })
        write_json(os.path.join(
            OUT_DATA, "worldgen/template_pool", family + ".json"), {
            "name": "yungsextras:" + family,
            "fallback": "minecraft:empty",
            "elements": elements,
        })


def write_structures():
    for family, spec in FAMILIES.items():
        write_json(os.path.join(
            OUT_DATA, "worldgen/structure", family + ".json"), {
            "type": "minecraft:jigsaw",
            "biomes": spec["biomes"],
            "step": "surface_structures",
            "spawn_overrides": {},
            "start_pool": "yungsextras:" + family,
            "size": 1,
            "start_height": {"absolute": spec["start_height"]},
            "project_start_to_heightmap": "WORLD_SURFACE_WG",
            "use_expansion_hack": False,
            "max_distance_from_center": 80,
            "liquid_settings": "ignore_waterlogging",
            "terrain_adaptation": "none",
        })
        write_json(os.path.join(
            OUT_DATA, "worldgen/structure_set", family + ".json"), {
            "structures": [{"structure": "yungsextras:" + family, "weight": 1}],
            "placement": {
                "type": "minecraft:random_spread",
                "salt": 700000 + zlib.crc32(family.encode()) % 100000,
                "spacing": 1,
                "separation": 0,
                "frequency_reduction_method": "legacy_type_3",
                "frequency": round(spec["frequency"], 6),
            },
        })


def copy_data():
    for path in glob.glob(os.path.join(
            SRC, "tags/worldgen/biome/has_structure/*.json")):
        dest = os.path.join(OUT_DATA, "tags/worldgen/biome/has_structure",
                            os.path.basename(path))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy(path, dest)

    for path in glob.glob(os.path.join(LOOT_SRC, "**/*.json"), recursive=True):
        rel = os.path.relpath(path, LOOT_SRC)
        dest = os.path.join(OUT_DATA, "loot_table", rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy(path, dest)

    # Disable vanilla desert wells (the mod removes them via biome modifier).
    write_json(os.path.join(
        OUT, "data/minecraft/worldgen/placed_feature/desert_well.json"), {
        "feature": "minecraft:desert_well",
        "placement": [{"type": "minecraft:count", "count": 0}],
    })


def validate(variants):
    for family, spec in FAMILIES.items():
        path = os.path.join(
            OUT_DATA, "worldgen/template_pool", family + ".json")
        data = load_json(path)
        for element in data["elements"]:
            loc = element["element"]["location"]
            tmpl = os.path.join(OUT_DATA, "structure",
                                loc.split(":", 1)[1] + ".nbt")
            if not os.path.exists(tmpl):
                raise FileNotFoundError(
                    "pool %s references missing template %s" % (family, loc))
        structure = load_json(os.path.join(
            OUT_DATA, "worldgen/structure", family + ".json"))
        if structure["start_pool"] != "yungsextras:" + family:
            raise FileNotFoundError("bad start pool for " + family)


def build():
    if not os.path.isdir(SRC):
        raise FileNotFoundError(
            "YUNG's Extras sources not found at %s. Clone "
            "https://github.com/YUNG-GANG/YUNGs-Extras there or set "
            "YUNGS_EXTRAS_SRC to its "
            "Common/src/main/resources/data/yungsextras" % SRC)

    shutil.rmtree(OUT_DATA, ignore_errors=True)
    disable_path = os.path.join(
        OUT, "data/minecraft/worldgen/placed_feature/desert_well.json")
    if os.path.exists(disable_path):
        os.remove(disable_path)

    variants = bake_variants()
    write_pools(variants)
    write_structures()
    copy_data()
    validate(variants)

    print("baked %d extras templates across %d families"
          % (len(variants), len(FAMILIES)))
    print("output:", OUT)


if __name__ == "__main__":
    build()
