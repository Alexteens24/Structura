#!/usr/bin/env python3
"""Build the Better Witch Huts portion of mydatapack.

The mod ships plain jigsaw templates, so this is a close 1:1 port:
  * custom processors are baked into the templates (legs, witch-circle decay,
    potted plants, brewing stand contents)
  * yungsapi structure type -> vanilla jigsaw, structure sets copied as-is
  * vanilla witch huts (swamp huts) are disabled via an empty biome tag

The mod repo is expected at upstream/YUNGs-Better-Witch-Huts (override with the
WITCH_HUTS_SRC environment variable).
"""

import glob
import json
import os
import random
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nbt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WH_REPO = os.environ.get(
    "WITCH_HUTS_SRC", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "upstream", "YUNGs-Better-Witch-Huts"))
SRC = os.path.join(WH_REPO, "Common/src/main/resources/data/betterwitchhuts")
OUT = os.path.join(ROOT, "mydatapack")
OUT_DATA = os.path.join(OUT, "data/betterwitchhuts")

STRUCT_SRC = os.path.join(SRC, "structure")
POOL_SRC = os.path.join(SRC, "worldgen/template_pool")
STRUCTURE_SRC = os.path.join(SRC, "worldgen/structure")
SET_SRC = os.path.join(SRC, "worldgen/structure_set")
LOOT_SRC = os.path.join(SRC, "loot_table")

STRUCTURES = ["witch_hut", "witch_circle"]

PROCESSOR_LIST = "betterwitchhuts:main"

# processor randomizers (default block, [(block, probability)], preserve props)
BRICKS_RANDOMIZER = ("minecraft:stone_bricks", [
    ("minecraft:mossy_stone_bricks", 0.6),
    ("minecraft:cracked_stone_bricks", 0.1),
])
STONE_RANDOMIZER = ("minecraft:cobblestone", [
    ("minecraft:mossy_cobblestone", 0.6),
    ("minecraft:coarse_dirt", 0.1),
])
STAIRS_RANDOMIZER = ("minecraft:stone_brick_stairs", [
    ("minecraft:mossy_stone_brick_stairs", 0.6),
])
POTTED_RANDOMIZER = ("minecraft:potted_red_mushroom", [
    ("minecraft:potted_brown_mushroom", 0.2),
    ("minecraft:potted_cornflower", 0.1),
    ("minecraft:potted_cactus", 0.1),
    ("minecraft:potted_dead_bush", 0.1),
    ("minecraft:potted_fern", 0.1),
    ("minecraft:potted_azalea", 0.1),
])

BREWING_RECIPES = [
    ("minecraft:glistering_melon_slice", "minecraft:healing"),
    ("minecraft:sugar", "minecraft:swiftness"),
    ("minecraft:pufferfish", "minecraft:water_breathing"),
    ("minecraft:golden_carrot", "minecraft:night_vision"),
    ("minecraft:phantom_membrane", "minecraft:slow_falling"),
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


def byte(value):
    return nbt.Tag(nbt.TAG_BYTE, int(value))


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


def pick_random(rng, randomizer):
    """Replicates YAPI's BlockStateRandomizer#get."""
    default, entries = randomizer
    target = rng.random()
    bottom = 0.0
    for state, probability in entries:
        if bottom <= target < bottom + probability:
            return state
        bottom += probability
    return default


def item_entry(slot, item_id, count, components=None):
    d = {"Slot": byte(slot), "id": s(item_id), "count": i(count)}
    if components:
        d["components"] = comp(components)
    return comp(d)


def brewing_items(rng):
    input_item, potion = BREWING_RECIPES[rng.randrange(5)]
    items = [
        item_entry(3, input_item, rng.randint(2, 5)),
        item_entry(1, "minecraft:potion", 1, {
            "minecraft:potion_contents": comp({"potion": s(potion)}),
        }),
    ]
    if rng.random() < 0.5:
        bonus_slot = 0 if rng.random() < 0.5 else 2
        items.append(item_entry(bonus_slot, "minecraft:potion", 1, {
            "minecraft:potion_contents": comp({"potion": s(potion)}),
        }))
    return items


# ---------------------------------------------------------------------------
# Baking
# ---------------------------------------------------------------------------

class TemplateBaker:
    def __init__(self, rel_path, list_key):
        self.rel_path = rel_path
        self.list_key = list_key
        self.rng = random.Random("betterwitchhuts|" + rel_path + "|" + list_key)
        root_name, tag = nbt.load(os.path.join(STRUCT_SRC, rel_path + ".nbt"))
        self.root_name = root_name
        self.tag = tag
        self.d = tag.value
        self.palette = self.d["palette"].value
        self.blocks = self.d["blocks"].value
        self.state_cache = {}

    def add_state(self, name, props=None):
        key = (name, tuple(sorted((props or {}).items())))
        idx = self.state_cache.get(key)
        if idx is None:
            self.palette.append(state_entry(name, props))
            idx = len(self.palette) - 1
            self.state_cache[key] = idx
        return idx

    def set_state(self, bv, name, props=None, keep_nbt=True):
        bv["state"] = i(self.add_state(name, props))
        if not keep_nbt:
            bv.pop("nbt", None)

    def process(self, bv):
        entry = self.palette[bv["state"].value]
        name = entry_name(entry)
        props = entry_props(entry)

        if name == "minecraft:brown_stained_glass":
            # LegProcessor: marker becomes an oak log leg (extension skipped).
            self.set_state(bv, "minecraft:oak_log", {"axis": "y"}, keep_nbt=False)
            return
        if name == "minecraft:crimson_fence":
            # FenceLegProcessor: marker becomes an oak fence (extension skipped).
            self.set_state(bv, "minecraft:oak_fence", props)
            return
        if name == "minecraft:stone_bricks":
            self.set_state(bv, pick_random(self.rng, BRICKS_RANDOMIZER), None)
            return
        if name == "minecraft:mossy_cobblestone":
            self.set_state(bv, pick_random(self.rng, STONE_RANDOMIZER), None)
            return
        if name == "minecraft:stone_brick_stairs":
            self.set_state(bv, pick_random(self.rng, STAIRS_RANDOMIZER), props)
            return
        if name == "minecraft:gray_stained_glass":
            self.set_state(bv, pick_random(self.rng, BRICKS_RANDOMIZER), None)
            return
        if name == "minecraft:potted_red_mushroom":
            self.set_state(bv, pick_random(self.rng, POTTED_RANDOMIZER), None,
                           keep_nbt=False)
            return
        if name == "minecraft:brewing_stand":
            if bv.get("nbt") is None or bv["nbt"].type != nbt.TAG_COMPOUND:
                bv["nbt"] = comp({})
            bv["nbt"].value["Items"] = lst(
                nbt.TAG_COMPOUND, brewing_items(self.rng))
            return

    def strip_foreign_attributes(self):
        entities = self.d.get("entities")
        if entities is None:
            return
        for entity in entities.value:
            nbt_tag = entity.value.get("nbt")
            if nbt_tag is None:
                continue
            attributes = nbt_tag.value.get("attributes")
            if attributes is None:
                continue
            attributes.value = [
                a for a in attributes.value
                if (nbt.get(a.value, "id") or "").startswith("minecraft:")
            ]

    def bake(self):
        for btag in self.blocks:
            self.process(btag.value)
        self.strip_foreign_attributes()
        return self.root_name, self.tag


# ---------------------------------------------------------------------------
# Datapack generation
# ---------------------------------------------------------------------------

def collect_pools():
    pools = {}
    for path in glob.glob(POOL_SRC + "/*.json"):
        name = os.path.basename(path)[:-5]
        pools["betterwitchhuts:" + name] = load_json(path)
    return pools


def bake_variants(pools):
    pairs = set()
    for pool in pools.values():
        for element in pool.get("elements", []):
            el = element["element"]
            loc = el["location"]
            proc = el.get("processors", "minecraft:empty")
            if proc not in (PROCESSOR_LIST, "minecraft:empty"):
                raise ValueError("unknown processor list " + proc)
            pairs.add((loc, proc))

    variants = {}
    bake_stats = 0
    for loc, proc in sorted(pairs):
        rel = loc.split(":", 1)[1]
        key = "empty" if proc == "minecraft:empty" else proc.split(":", 1)[1]
        src_path = os.path.join(STRUCT_SRC, rel + ".nbt")
        if not os.path.exists(src_path):
            raise FileNotFoundError("missing template " + loc)
        baker = TemplateBaker(rel, key)
        root_name, tag = baker.bake()
        out_path = os.path.join(
            OUT_DATA, "structure/baked", rel + "__" + key + ".nbt")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        nbt.save(out_path, tag, root_name)
        variants[(loc, proc)] = "betterwitchhuts:baked/" + rel + "__" + key
        bake_stats += 1
    return variants, bake_stats


def write_pools(pools, variants):
    for pool_id, pool in pools.items():
        new_pool = {
            "name": pool.get("name", pool_id),
            "fallback": pool.get("fallback", "minecraft:empty"),
        }
        elements = []
        for element in pool.get("elements", []):
            el = dict(element["element"])
            loc = el["location"]
            proc = el.get("processors", "minecraft:empty")
            if (loc, proc) not in variants:
                raise ValueError("no baked variant for %r %r" % (loc, proc))
            el["location"] = variants[(loc, proc)]
            # every processor is baked into the template
            el["processors"] = "minecraft:empty"
            el["element_type"] = "minecraft:single_pool_element"
            el.pop("name", None)
            el.pop("max_count", None)
            new_element = dict(element)
            new_element["element"] = el
            elements.append(new_element)
        new_pool["elements"] = elements
        write_json(os.path.join(
            OUT_DATA, "worldgen/template_pool", pool_id.split(":", 1)[1] + ".json"),
            new_pool)


def write_structures():
    for name in STRUCTURES:
        data = load_json(os.path.join(STRUCTURE_SRC, name + ".json"))
        data["type"] = "minecraft:jigsaw"
        data.pop("enhanced_terrain_adaptation", None)
        data.pop("adapt_noise", None)
        data.setdefault("use_expansion_hack", False)
        data.setdefault("terrain_adaptation", "none")
        write_json(os.path.join(
            OUT_DATA, "worldgen/structure", name + ".json"), data)


def write_sets():
    for path in glob.glob(SET_SRC + "/*.json"):
        name = os.path.basename(path)
        write_json(os.path.join(OUT_DATA, "worldgen/structure_set", name),
                   load_json(path))


def write_loot_tables():
    for path in glob.glob(LOOT_SRC + "/**/*.json", recursive=True):
        rel = os.path.relpath(path, LOOT_SRC)
        dest = os.path.join(OUT_DATA, "loot_table", rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy(path, dest)


def write_tags():
    for path in glob.glob(os.path.join(
            SRC, "tags/worldgen/biome/has_structure/*.json")):
        dest = os.path.join(OUT_DATA, "tags/worldgen/biome/has_structure",
                            os.path.basename(path))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy(path, dest)

    for name in ("cats_spawn_in", "cats_spawn_as_black"):
        src_path = os.path.join(
            os.path.dirname(SRC), "minecraft/tags/worldgen/structure", name + ".json")
        write_json(os.path.join(
            OUT, "data/minecraft/tags/worldgen/structure", name + ".json"),
            load_json(src_path))

    # Disable vanilla swamp huts (the mod removes them via mixin).
    write_json(os.path.join(
        OUT, "data/minecraft/tags/worldgen/biome/has_structure/swamp_hut.json"), {
        "replace": True,
        "values": [],
    })


def validate():
    written_pools = set()
    for path in glob.glob(os.path.join(
            OUT_DATA, "worldgen/template_pool/**/*.json"), recursive=True):
        rel = os.path.relpath(path, os.path.join(
            OUT_DATA, "worldgen/template_pool"))
        pool_id = "betterwitchhuts:" + rel[:-5]
        written_pools.add(pool_id)
        data = load_json(path)
        for element in data["elements"]:
            el = element["element"]
            loc = el["location"]
            tmpl = os.path.join(OUT_DATA, "structure",
                                loc.split(":", 1)[1] + ".nbt")
            if not os.path.exists(tmpl):
                raise FileNotFoundError("pool %s references missing template %s"
                                        % (pool_id, loc))

    for path in glob.glob(os.path.join(
            OUT_DATA, "structure/baked/**/*.nbt"), recursive=True):
        _, tag = nbt.load(path)
        d = tag.value
        names = [entry_name(p) for p in d["palette"].value]
        for block in d["blocks"].value:
            bv = block.value
            if names[bv["state"].value] != "minecraft:jigsaw":
                continue
            nbt_tag = bv.get("nbt")
            if nbt_tag is None:
                continue
            pool = nbt.get(nbt_tag.value, "pool")
            if pool and pool != "minecraft:empty" and pool not in written_pools:
                raise FileNotFoundError("jigsaw in %s references missing pool %s"
                                        % (path, pool))

    for name in STRUCTURES:
        structure = load_json(os.path.join(
            OUT_DATA, "worldgen/structure", name + ".json"))
        if structure["start_pool"] not in written_pools:
            raise FileNotFoundError("structure %s start_pool missing %s"
                                    % (name, structure["start_pool"]))


def build():
    if not os.path.isdir(SRC):
        raise FileNotFoundError(
            "Better Witch Huts sources not found at %s. Clone "
            "https://github.com/YUNG-GANG/YUNGs-Better-Witch-Huts there or set "
            "WITCH_HUTS_SRC to its "
            "Common/src/main/resources/data/betterwitchhuts" % SRC)

    shutil.rmtree(OUT_DATA, ignore_errors=True)
    for path in (
        os.path.join(OUT, "data/minecraft/tags/worldgen/biome/has_structure/swamp_hut.json"),
        os.path.join(OUT, "data/minecraft/tags/worldgen/structure/cats_spawn_in.json"),
        os.path.join(OUT, "data/minecraft/tags/worldgen/structure/cats_spawn_as_black.json"),
    ):
        if os.path.exists(path):
            os.remove(path)

    pools = collect_pools()
    variants, baked = bake_variants(pools)
    write_pools(pools, variants)
    write_structures()
    write_sets()
    write_loot_tables()
    write_tags()
    validate()

    print("baked %d witch hut template variants" % baked)
    print("output:", OUT)


if __name__ == "__main__":
    build()
