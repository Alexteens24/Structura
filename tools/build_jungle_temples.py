#!/usr/bin/env python3
"""Build the Better Jungle Temples portion of mydatapack.

Close 1:1 port of the mod's jigsaw data:
  * every custom processor is baked into the templates using the mod's own
    processor list JSONs as the conversion spec (block randomizers, torch
    decay, dispenser contents, cave vine decorations, pillars, ...)
  * yungsapi pool elements become vanilla single_pool_elements; elements that
    require other mods (Create/Supplementaries/Alex's Mobs) are dropped
  * the custom jungle temple placement becomes vanilla random_spread
  * vanilla jungle temples are disabled via an empty biome tag

The mod repo is expected at upstream/YUNGs-Better-Jungle-Temples (override with
the JUNGLE_TEMPLES_SRC environment variable).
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
JT_REPO = os.environ.get(
    "JUNGLE_TEMPLES_SRC", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "upstream", "YUNGs-Better-Jungle-Temples"))
SRC = os.path.join(
    JT_REPO, "Common/src/main/resources/data/betterjungletemples")
OUT = os.path.join(ROOT, "mydatapack")
OUT_DATA = os.path.join(OUT, "data/betterjungletemples")

STRUCT_SRC = os.path.join(SRC, "structure")
POOL_SRC = os.path.join(SRC, "worldgen/template_pool")
PROC_SRC = os.path.join(SRC, "worldgen/processor_list")
STRUCTURE_SRC = os.path.join(SRC, "worldgen/structure")
SET_SRC = os.path.join(SRC, "worldgen/structure_set")
LOOT_SRC = os.path.join(SRC, "loot_table")

STRUCTURE = "jungle_temple"
PROCESSOR_KEYS = ("main", "main_waterlog")

# properties copied from the input marker by copy_input_properties, per
# output block family
COPY_PROPS = {
    "_stairs": ["facing", "half", "shape"],
    "_slab": ["type"],
    "_wall": ["north", "east", "south", "west", "up"],
    "_trapdoor": ["facing", "half", "open", "powered"],
    "_fence_gate": ["facing", "open", "powered", "in_wall"],
    "_fence": ["north", "east", "south", "west"],
    "_wall_torch": ["facing"],
}

BREWING_UNUSED = None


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
    target = rng.random()
    bottom = 0.0
    for entry in randomizer.get("entries", []):
        if bottom <= target < bottom + entry["probability"]:
            return entry["blockState"]
        bottom += entry["probability"]
    return randomizer["defaultBlockState"]


def state_name(block_state):
    return block_state["Name"]


def state_props(block_state):
    return dict(block_state.get("Properties") or {})


# ---------------------------------------------------------------------------
# Processor spec parsing
# ---------------------------------------------------------------------------

def parse_processor_lists():
    specs = {}
    for key in PROCESSOR_KEYS:
        path = os.path.join(PROC_SRC, key + ".json")
        specs[key] = load_json(path)["processors"]
    return specs


# ---------------------------------------------------------------------------
# Baking
# ---------------------------------------------------------------------------

class TemplateBaker:
    def __init__(self, rel_path, list_key, specs):
        self.rel_path = rel_path
        self.list_key = list_key
        self.specs = specs
        self.rng = random.Random("betterjungletemples|" + rel_path + "|" + list_key)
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

    def set_state(self, bv, name, props=None, drop_nbt=False):
        bv["state"] = i(self.add_state(name, props))
        if drop_nbt:
            bv.pop("nbt", None)

    def copied_props(self, out_name, in_props, block_replace):
        props = {}
        for suffix, names in COPY_PROPS.items():
            if out_name.endswith(suffix):
                for prop in names:
                    if prop in in_props:
                        props[prop] = in_props[prop]
                break
        if block_replace.get("preserve_waterlog") and in_props.get("waterlogged") == "true":
            if out_name.endswith(("_stairs", "_slab", "_wall", "_fence", "_trapdoor")):
                props["waterlogged"] = "true"
        return props

    def apply_block_replace(self, bv, name, props, spec):
        output = pick_random(self.rng, spec["output"])
        out_name = state_name(output)
        new_props = state_props(output)
        if spec.get("copy_input_properties"):
            copied = self.copied_props(out_name, props, spec)
            new_props.update(copied)
        if spec.get("randomize_facing"):
            if out_name.endswith("_stairs"):
                new_props["facing"] = self.rng.choice(
                    ["north", "south", "east", "west"])
        if spec.get("randomize_half"):
            if out_name.endswith("_stairs"):
                new_props["half"] = self.rng.choice(["top", "bottom"])
            elif out_name.endswith("_slab"):
                new_props["type"] = self.rng.choice(["top", "bottom"])
        self.set_state(bv, out_name, new_props or None)
        return True

    def process(self, bv):
        entry = self.palette[bv["state"].value]
        name = entry_name(entry)
        props = entry_props(entry)

        for spec in self.specs:
            ptype = spec["processor_type"].split(":", 1)[1]

            if ptype == "block_replace_processor":
                if name == state_name(spec["target_block"]):
                    return self.apply_block_replace(bv, name, props, spec)

            elif ptype == "pillar_processor":
                if name == state_name(spec["target_block"]):
                    # dynamic pillar extension is skipped; the marker itself
                    # becomes a random pillar block
                    output = pick_random(self.rng, spec["target_block_output"])
                    self.set_state(bv, state_name(output), state_props(output) or None)
                    return

            elif ptype == "torch_processor":
                if name in ("minecraft:wall_torch", "minecraft:torch"):
                    if self.rng.random() < 0.9:
                        self.set_state(bv, "minecraft:air")
                    return

            elif ptype == "empty_dispenser_processor":
                if name == "minecraft:dispenser":
                    items = bv.get("nbt").value.get("Items") if bv.get("nbt") else None
                    if items is None or not items.value:
                        if bv.get("nbt") is None or bv["nbt"].type != nbt.TAG_COMPOUND:
                            bv["nbt"] = comp({})
                        bv["nbt"].value["Items"] = lst(
                            nbt.TAG_COMPOUND, self.arrow_items())
                    return

            elif ptype == "fireball_dispenser_processor":
                if name == "minecraft:orange_concrete":
                    if bv.get("nbt") is None or bv["nbt"].type != nbt.TAG_COMPOUND:
                        bv["nbt"] = comp({})
                    bv["nbt"].value["Items"] = lst(
                        nbt.TAG_COMPOUND, self.fireball_items())
                    self.set_state(bv, "minecraft:dispenser", {"facing": "up"})
                    return

            elif ptype == "cave_vine_decoration_processor":
                if name == "minecraft:green_stained_glass":
                    self.apply_cave_vine(bv)
                    return

            elif ptype == "blast_furnace_processor":
                if name == "minecraft:blast_furnace":
                    roll = self.rng.random()
                    if roll < 0.4:
                        out_name = "minecraft:dropper"
                    elif roll < 0.6:
                        out_name = "minecraft:observer"
                    else:
                        out_name = "minecraft:dispenser"
                    new_props = {"facing": props.get("facing", "north")}
                    self.set_state(bv, out_name, new_props, drop_nbt=True)
                    return

            elif ptype == "item_frame_processor":
                continue

            elif ptype == "rule":
                # kept for runtime
                continue

            else:
                raise ValueError("unhandled jungle processor " + ptype)
        return False

    def arrow_items(self):
        items = []
        for slot in range(9):
            roll = self.rng.random()
            if roll < 0.2:
                items.append(comp({"Slot": byte(slot), "id": s("minecraft:arrow"),
                                   "count": i(1)}))
            elif roll < 0.3:
                items.append(comp({
                    "Slot": byte(slot),
                    "id": s("minecraft:tipped_arrow"),
                    "count": i(1),
                    "components": comp({
                        "minecraft:potion_contents": comp({
                            "potion": s("minecraft:poison"),
                        }),
                    }),
                }))
        return items

    def fireball_items(self):
        items = []
        for slot in range(9):
            if slot == 4 or self.rng.random() < 0.1:
                items.append(comp({"Slot": byte(slot),
                                   "id": s("minecraft:fire_charge"),
                                   "count": i(1)}))
        return items

    def apply_cave_vine(self, bv):
        roll = self.rng.random()
        if roll < 0.05:
            self.set_state(bv, "minecraft:cobblestone_slab", {"type": "top"})
        elif roll < 0.10:
            self.set_state(bv, "minecraft:mossy_cobblestone_slab",
                           {"type": "top"})
        elif roll < 0.12:
            age = self.rng.randint(0, 25)
            berries = "true" if self.rng.random() < 0.25 else "false"
            self.set_state(bv, "minecraft:cave_vines",
                           {"age": str(age), "berries": berries})
        elif roll < 0.14:
            self.set_state(bv, "minecraft:hanging_roots",
                           {"waterlogged": "false"})
        else:
            self.set_state(bv, "minecraft:air")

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
        pools["betterjungletemples:" + name] = load_json(path)
    return pools


def usable_elements(pool):
    """Drop mod-integration elements (yungsapi mod_loaded conditions)."""
    elements = []
    for element in pool.get("elements", []):
        if element.get("element", {}).get("condition"):
            continue
        elements.append(element)
    return elements


def bake_variants(pools, specs):
    pairs = set()
    for pool in pools.values():
        for element in usable_elements(pool):
            el = element["element"]
            loc = el["location"]
            proc = el.get("processors", "minecraft:empty")
            key = "empty" if proc == "minecraft:empty" else proc.split(":", 1)[1]
            if key != "empty" and key not in specs:
                raise ValueError("unknown processor list " + proc)
            pairs.add((loc, key))

    variants = {}
    for loc, key in sorted(pairs):
        rel = loc.split(":", 1)[1]
        src_path = os.path.join(STRUCT_SRC, rel + ".nbt")
        if not os.path.exists(src_path):
            raise FileNotFoundError("missing template " + loc)
        baker = TemplateBaker(rel, key, specs.get(key, []))
        root_name, tag = baker.bake()
        out_path = os.path.join(
            OUT_DATA, "structure/baked", rel + "__" + key + ".nbt")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        nbt.save(out_path, tag, root_name)
        variants[(loc, key)] = "betterjungletemples:baked/" + rel + "__" + key
    return variants


def write_pools(pools, variants):
    for pool_id, pool in pools.items():
        new_pool = {
            "name": pool.get("name", pool_id),
            "fallback": pool.get("fallback", "minecraft:empty"),
        }
        elements = []
        for element in usable_elements(pool):
            el = dict(element["element"])
            loc = el["location"]
            proc = el.get("processors", "minecraft:empty")
            key = "empty" if proc == "minecraft:empty" else proc.split(":", 1)[1]
            if (loc, key) not in variants:
                raise ValueError("no baked variant for %r %r" % (loc, key))
            el["location"] = variants[(loc, key)]
            el["processors"] = "minecraft:empty"
            el["element_type"] = "minecraft:single_pool_element"
            el.pop("name", None)
            el.pop("max_count", None)
            el.pop("condition", None)
            new_element = dict(element)
            new_element["element"] = el
            elements.append(new_element)
        if not elements:
            raise ValueError("pool ended up empty: " + pool_id)
        new_pool["elements"] = elements
        write_json(os.path.join(
            OUT_DATA, "worldgen/template_pool", pool_id.split(":", 1)[1] + ".json"),
            new_pool)


def write_structure():
    data = load_json(os.path.join(STRUCTURE_SRC, STRUCTURE + ".json"))
    data["type"] = "minecraft:jigsaw"
    data.pop("enhanced_terrain_adaptation", None)
    data.pop("adapt_noise", None)
    data.setdefault("use_expansion_hack", False)
    data.setdefault("terrain_adaptation", "none")
    write_json(os.path.join(
        OUT_DATA, "worldgen/structure", STRUCTURE + ".json"), data)


def write_structure_set():
    data = load_json(os.path.join(SET_SRC, "jungle_temples.json"))
    placement = data["placement"]
    # custom placement -> vanilla random_spread (enhanced zone maps onto a
    # normal exclusion zone; its ocean/river proximity check is dropped)
    new_placement = {
        "type": "minecraft:random_spread",
        "salt": placement["salt"],
        "spacing": placement["spacing"],
        "separation": placement["separation"],
        "exclusion_zone": {
            "chunk_count": 4,
            "other_set": "minecraft:jungle_temples",
        },
    }
    write_json(os.path.join(
        OUT_DATA, "worldgen/structure_set/jungle_temples.json"), {
        "structures": data["structures"],
        "placement": new_placement,
    })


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

    dest = os.path.join(OUT_DATA, "tags/worldgen/structure",
                        "better_jungle_temples.json")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy(os.path.join(
        SRC, "tags/worldgen/structure/better_jungle_temples.json"), dest)

    # Disable vanilla jungle pyramids (the mod removes them via mixin) by
    # pointing the vanilla structure at an empty biome tag. The vanilla
    # has_structure/jungle_temple tag is left intact because the mod's own
    # biome tag references it.
    write_json(os.path.join(
        OUT_DATA, "tags/worldgen/biome/disabled.json"), {
        "replace": True,
        "values": [],
    })
    write_json(os.path.join(
        OUT, "data/minecraft/worldgen/structure/jungle_pyramid.json"), {
        "type": "minecraft:jungle_temple",
        "biomes": "#betterjungletemples:disabled",
        "spawn_overrides": {},
        "step": "surface_structures",
    })


def validate():
    template_names = set()
    for path in glob.glob(os.path.join(
            OUT_DATA, "structure/baked/**/*.nbt"), recursive=True):
        rel = os.path.relpath(path, os.path.join(OUT_DATA, "structure"))
        template_names.add(rel[:-4])

    for path in glob.glob(os.path.join(
            OUT_DATA, "worldgen/template_pool/**/*.json"), recursive=True):
        data = load_json(path)
        for element in data["elements"]:
            el = element["element"]
            rel = el["location"].split(":", 1)[1]
            if rel not in template_names:
                raise FileNotFoundError("pool %s references missing template %s"
                                        % (path, el["location"]))

    structure = load_json(os.path.join(
        OUT_DATA, "worldgen/structure", STRUCTURE + ".json"))
    pools = set()
    for path in glob.glob(os.path.join(
            OUT_DATA, "worldgen/template_pool/**/*.json"), recursive=True):
        rel = os.path.relpath(path, os.path.join(
            OUT_DATA, "worldgen/template_pool"))
        pools.add("betterjungletemples:" + rel[:-5])
    if structure["start_pool"] not in pools:
        raise FileNotFoundError("structure start_pool missing "
                                + structure["start_pool"])


def build():
    if not os.path.isdir(SRC):
        raise FileNotFoundError(
            "Better Jungle Temples sources not found at %s. Clone "
            "https://github.com/YUNG-GANG/YUNGs-Better-Jungle-Temples there or "
            "set JUNGLE_TEMPLES_SRC to its "
            "Common/src/main/resources/data/betterjungletemples" % SRC)

    shutil.rmtree(OUT_DATA, ignore_errors=True)
    for path in (
        os.path.join(OUT, "data/minecraft/tags/worldgen/biome/has_structure/jungle_temple.json"),
        os.path.join(OUT, "data/minecraft/worldgen/structure/jungle_pyramid.json"),
    ):
        if os.path.exists(path):
            os.remove(path)

    specs = parse_processor_lists()
    pools = collect_pools()
    variants = bake_variants(pools, specs)
    write_pools(pools, variants)
    write_structure()
    write_structure_set()
    write_loot_tables()
    write_tags()
    validate()

    print("baked %d jungle temple template variants" % len(variants))
    print("output:", OUT)


if __name__ == "__main__":
    build()
