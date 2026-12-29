#!/usr/bin/env python3
"""Build the Better Ocean Monuments portion of mydatapack.

Reads YUNG's Better Ocean Monuments data-driven resources and emits vanilla
datapack files:
  * template air below sea level is baked to water; air that can sit above
    sea level is kept and converted by a vanilla rule processor instead
  * seagrass/copper-oxidization processors are baked directly into templates
  * remaining custom processors become vanilla rule / block_ignore processors
  * the yungsapi structure type and pool elements become vanilla equivalents
  * vanilla ocean monuments are disabled and explorer maps point at the new one

The mod repo is expected at upstream/YUNGs-Better-Ocean-Monuments (override with
the BOM_SRC environment variable). Only the files this builder owns are
cleaned/rewritten so other mods can share the same mydatapack output.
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
BOM_REPO = os.environ.get(
    "BOM_SRC", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "upstream", "YUNGs-Better-Ocean-Monuments"))
SRC = os.path.join(BOM_REPO, "Common/src/main/resources/data/betteroceanmonuments")
OUT = os.path.join(ROOT, "mydatapack")
OUT_DATA = os.path.join(OUT, "data/betteroceanmonuments")

STRUCT_SRC = os.path.join(SRC, "structure")
POOL_SRC = os.path.join(SRC, "worldgen/template_pool")
PROC_SRC = os.path.join(SRC, "worldgen/processor_list")
STRUCTURE_SRC = os.path.join(SRC, "worldgen/structure")
SET_SRC = os.path.join(SRC, "worldgen/structure_set")
LOOT_SRC = os.path.join(SRC, "loot_table")

STRUCTURE_NAME = "ocean_monument"
PROCESSOR_LIST = "betteroceanmonuments:main"

# The anchor jigsaw is placed at the start_height y (vanilla and YUNG's API
# agree on this), so a template block's world y for a placement is
# anchor_y + origin_offset + local_y with anchor_y in [54, 64].
MIN_ANCHOR_Y = 54
MAX_ANCHOR_Y = 64
SEA_LEVEL = 63

WATER_TAG = "betteroceanmonuments:water"

FRONT_VECTORS = {
    "north": (0, 0, -1),
    "south": (0, 0, 1),
    "east": (1, 0, 0),
    "west": (-1, 0, 0),
    "up": (0, 1, 0),
    "down": (0, -1, 0),
}

# yungsapi max_count has no vanilla equivalent, and vanilla elements cannot be
# excluded once used. parthenon_0 is a max_count=1 element that the mod picks
# almost always for the first of the monument's two parthenon sites; vanilla
# would then fill both sites with it. Even the odds instead.
ELEMENT_WEIGHT_OVERRIDES = {
    "betteroceanmonuments:parthenons": {
        "betteroceanmonuments:parthenon/parthenon_0": 4,
    },
}

OXIDIZED_STAIRS = {
    "exposed": "minecraft:exposed_cut_copper_stairs",
    "weathered": "minecraft:weathered_cut_copper_stairs",
    "oxidized": "minecraft:oxidized_cut_copper_stairs",
}
OXIDIZED_SLABS = {
    "exposed": "minecraft:exposed_cut_copper_slab",
    "weathered": "minecraft:weathered_cut_copper_slab",
    "oxidized": "minecraft:oxidized_cut_copper_slab",
}

# The mod keeps the monument's stuck tridents from despawning with an entity
# mixin, which a datapack cannot replicate. Instead the trident item gets
# Sharpness VII: the vanilla damage effect is +1.0 +0.5/level above first, so
# level 7 adds 4 damage to both melee and thrown hits (8 -> 12, 1.5x vanilla).
TRIDENT_SHARPNESS_LEVEL = 7


# ---------------------------------------------------------------------------
# NBT helpers
# ---------------------------------------------------------------------------

def comp(d):
    return nbt.Tag(nbt.TAG_COMPOUND, d)


def s(value):
    return nbt.Tag(nbt.TAG_STRING, value)


def i(value):
    return nbt.Tag(nbt.TAG_INT, int(value))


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


# ---------------------------------------------------------------------------
# Source loading
# ---------------------------------------------------------------------------

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def collect_pools():
    pools = {}
    for path in glob.glob(POOL_SRC + "/*.json"):
        name = os.path.basename(path)[:-5]
        pools["betteroceanmonuments:" + name] = load_json(path)
    return pools


def template_jigsaws(rel):
    d = nbt.load(os.path.join(STRUCT_SRC, rel + ".nbt"))[1].value
    names = [nbt.get(p.value, "Name") for p in d["palette"].value]
    props = [
        (p.value.get("Properties").value if p.value.get("Properties") else {})
        for p in d["palette"].value
    ]
    jigsaws = []
    for b in d["blocks"].value:
        bv = b.value
        st = bv["state"].value
        if names[st] != "minecraft:jigsaw":
            continue
        pr = {k: v.value for k, v in props[st].items()}
        nt = bv.get("nbt")
        if nt is None:
            continue
        orientation = pr.get("orientation", "north_up")
        jigsaws.append({
            "y": block_pos(bv)[1],
            "name": nbt.get(nt.value, "name"),
            "target": nbt.get(nt.value, "target"),
            "pool": nbt.get(nt.value, "pool"),
            "front": orientation.split("_")[0],
        })
    return jigsaws


def compute_origin_offsets(pools):
    """Return {template: max origin y relative to the anchor position}.

    Walks every jigsaw attachment path (vanilla offsets only depend on the
    connector fronts and jigsaw local y values) so the baker knows the highest
    world position each template can occupy. Unreachable templates map to None.
    """
    jigsaw_cache = {}

    def jigsaws(rel):
        if rel not in jigsaw_cache:
            jigsaw_cache[rel] = template_jigsaws(rel)
        return jigsaw_cache[rel]

    pool_elements = {
        pool_id: [
            el["element"]["location"].split(":", 1)[1]
            for el in pool.get("elements", [])
            if el.get("element", {}).get("location")
        ]
        for pool_id, pool in pools.items()
    }

    start = jigsaws("start")
    anchor_y = None
    for j in start:
        if j["name"] == "betteroceanmonuments:anchor":
            anchor_y = j["y"]
    if anchor_y is None:
        raise ValueError("start.nbt is missing the anchor jigsaw")

    max_offsets = {"start": -anchor_y}
    queue = [("start", -anchor_y, 0)]
    seen = set(queue)
    while queue:
        rel, origin, depth = queue.pop(0)
        if depth >= 20:
            continue
        for j in jigsaws(rel):
            pool = j["pool"]
            if pool not in pool_elements:
                continue
            front_y = FRONT_VECTORS[j["front"]][1]
            parent_jigsaw_y = origin + j["y"]
            for child in pool_elements[pool]:
                for c in jigsaws(child):
                    if c["name"] != j["target"]:
                        continue
                    if (FRONT_VECTORS[c["front"]][1] == 0) != (front_y == 0):
                        continue
                    child_origin = parent_jigsaw_y + front_y - c["y"]
                    state = (child, child_origin, depth + 1)
                    if state in seen:
                        continue
                    seen.add(state)
                    queue.append(state)
                    if child not in max_offsets or child_origin > max_offsets[child]:
                        max_offsets[child] = child_origin
    return max_offsets


# ---------------------------------------------------------------------------
# Baking
# ---------------------------------------------------------------------------

class TemplateBaker:
    def __init__(self, rel, max_origin):
        self.rel = rel
        self.max_origin = max_origin
        self.rng = random.Random("betteroceanmonuments|" + rel)
        root_name, tag = nbt.load(os.path.join(STRUCT_SRC, rel + ".nbt"))
        self.root_name = root_name
        self.tag = tag
        self.d = tag.value
        self.palette = self.d["palette"].value
        self.blocks = self.d["blocks"].value
        self.state_cache = {}
        self.stats = {
            "air_to_water": 0,
            "seagrass": 0,
            "tall_seagrass": 0,
            "oxidized": 0,
            "tridents_buffed": 0,
        }

    def add_state(self, name, props=None):
        key = (name, tuple(sorted((props or {}).items())))
        idx = self.state_cache.get(key)
        if idx is None:
            self.palette.append(state_entry(name, props))
            idx = len(self.palette) - 1
            self.state_cache[key] = idx
        return idx

    def set_state(self, bv, name, props=None):
        bv["state"] = i(self.add_state(name, props))
        bv.pop("nbt", None)

    def oxidize(self):
        # Matches the mod's two-draw math: 10% exposed, 27% weathered.
        if self.rng.random() < 0.1:
            return "exposed"
        if self.rng.random() < 0.3:
            return "weathered"
        return "oxidized"

    def can_flood(self, y):
        # Bake air to water only when the block is below sea level for every
        # possible anchor height; air that can reach sea level is left for the
        # structure-level rule processor (which checks the world block).
        if self.max_origin is None:
            return False
        return MAX_ANCHOR_Y + self.max_origin + y < SEA_LEVEL

    def process(self, bv):
        entry = self.palette[bv["state"].value]
        name = entry_name(entry)
        props = entry_props(entry)
        y = block_pos(bv)[1]

        if name == "minecraft:air":
            if self.can_flood(y):
                self.set_state(bv, "minecraft:water")
                self.stats["air_to_water"] += 1
            return
        if name == "minecraft:red_sandstone_slab":
            self.set_state(bv, "minecraft:tall_seagrass", {"half": "lower"})
            self.stats["tall_seagrass"] += 1
            return
        if name == "minecraft:end_stone_brick_slab":
            self.set_state(bv, "minecraft:tall_seagrass", {"half": "upper"})
            self.stats["tall_seagrass"] += 1
            return
        if name == "minecraft:brick_slab":
            self.set_state(bv, "minecraft:seagrass")
            self.stats["seagrass"] += 1
            return
        if name == "minecraft:oxidized_cut_copper_stairs":
            self.set_state(bv, OXIDIZED_STAIRS[self.oxidize()], props)
            self.stats["oxidized"] += 1
            return
        if name == "minecraft:oxidized_cut_copper_slab":
            self.set_state(bv, OXIDIZED_SLABS[self.oxidize()], props)
            self.stats["oxidized"] += 1
            return

    def buff_tridents(self):
        entities = self.d.get("entities")
        if entities is None:
            return
        for entity in entities.value:
            ev = entity.value
            nbt_tag = ev.get("nbt")
            if nbt_tag is None or nbt.get(nbt_tag.value, "id") != "minecraft:trident":
                continue
            item = nbt_tag.value.get("item")
            if item is None:
                continue
            components = item.value.get("components")
            if components is None:
                components = comp({})
                item.value["components"] = components
            components.value["minecraft:enchantments"] = comp({
                "minecraft:sharpness": i(TRIDENT_SHARPNESS_LEVEL),
            })
            self.stats["tridents_buffed"] += 1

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
        self.buff_tridents()
        self.strip_foreign_attributes()
        return self.root_name, self.tag


# ---------------------------------------------------------------------------
# Vanilla processors
# ---------------------------------------------------------------------------

def always_true():
    return {"predicate_type": "minecraft:always_true"}


def tag_match(tag):
    return {"predicate_type": "minecraft:tag_match", "tag": tag}


def random_block(block, probability):
    return {
        "predicate_type": "minecraft:random_block_match",
        "block": block,
        "probability": probability,
    }


def block_match(block):
    return {"predicate_type": "minecraft:block_match", "block": block}


def output_state(name, props=None):
    d = {"Name": name}
    if props:
        d["Properties"] = props
    return d


def rule(out_name, input_predicate, out_props=None, loc_predicate=None):
    return {
        "output_state": output_state(out_name, out_props),
        "input_predicate": input_predicate,
        "location_predicate": loc_predicate or always_true(),
    }


def slab_deco_rules(marker, slab, empty):
    # The mod draws twice: 40% top, then 80% of the rest bottom, else empty.
    return [
        rule(slab, random_block(marker, 0.4), {"type": "top", "waterlogged": "true"}),
        rule(slab, random_block(marker, 0.8),
             {"type": "bottom", "waterlogged": "true"}),
        rule(empty, block_match(marker)),
    ]


def build_processor_list():
    rules = []
    # RandomPrismarineSlabDecorationProcessor (lime concrete marker).
    rules += slab_deco_rules(
        "minecraft:lime_concrete", "minecraft:prismarine_slab", "minecraft:air")
    # RandomDarkPrismarineSlabDecorationProcessor (blue concrete marker).
    rules += slab_deco_rules(
        "minecraft:blue_concrete", "minecraft:dark_prismarine_slab",
        "minecraft:water")
    # SandGravelProcessor (yellow stained glass marker).
    rules.append(rule("minecraft:gravel",
                      block_match("minecraft:yellow_stained_glass")))
    # RandomOxidizationProcessor, plain copper variants (stairs and slabs keep
    # their properties so they are baked into the templates instead).
    rules += [
        rule("minecraft:exposed_copper",
             random_block("minecraft:oxidized_copper", 0.1)),
        rule("minecraft:weathered_copper",
             random_block("minecraft:oxidized_copper", 0.3)),
        rule("minecraft:exposed_cut_copper",
             random_block("minecraft:oxidized_cut_copper", 0.1)),
        rule("minecraft:weathered_cut_copper",
             random_block("minecraft:oxidized_cut_copper", 0.3)),
    ]
    # AirProcessor: air kept in templates (can sit above sea level) is
    # converted whenever the world block is water.
    rules.append(rule("minecraft:water", block_match("minecraft:air"),
                      loc_predicate=tag_match(WATER_TAG)))
    # RandomSpongeProcessor (orange stained glass marker).
    rules += [
        rule("minecraft:wet_sponge",
             random_block("minecraft:orange_stained_glass", 0.75)),
        rule("minecraft:water", block_match("minecraft:orange_stained_glass")),
    ]
    # LegProcessor: the marker becomes prismarine bricks. The dynamic
    # downward leg extension has no vanilla equivalent and is skipped.
    rules.append(rule("minecraft:prismarine_bricks",
                      block_match("minecraft:blue_stained_glass")))

    # StructureVoidProcessor: those markers keep whatever block is in the world.
    ignore = {
        "processor_type": "minecraft:block_ignore",
        "blocks": [
            output_state("minecraft:purpur_slab"),
            output_state("minecraft:brown_wool"),
        ],
    }
    return {"processors": [
        {"processor_type": "minecraft:rule", "rules": rules},
        ignore,
    ]}


# ---------------------------------------------------------------------------
# Datapack generation
# ---------------------------------------------------------------------------

def bake_variants(pools, max_offsets):
    locations = set()
    for pool in pools.values():
        for element in pool.get("elements", []):
            loc = element.get("element", {}).get("location")
            if loc:
                locations.add(loc)

    variants = {}
    stats = {}
    for loc in sorted(locations):
        rel = loc.split(":", 1)[1]
        src_path = os.path.join(STRUCT_SRC, rel + ".nbt")
        if not os.path.exists(src_path):
            raise FileNotFoundError("missing template: " + loc)
        baker = TemplateBaker(rel, max_offsets.get(rel))
        root_name, tag = baker.bake()
        out_path = os.path.join(OUT_DATA, "structure/baked", rel + ".nbt")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        nbt.save(out_path, tag, root_name)
        variants[loc] = "betteroceanmonuments:baked/" + rel
        stats[loc] = baker.stats
    return variants, stats


def write_pools(pools, variants):
    for pool_id, pool in pools.items():
        new_pool = {
            "name": pool.get("name", pool_id),
            "fallback": pool.get("fallback", "minecraft:empty"),
        }
        elements = []
        for element in pool.get("elements", []):
            el = dict(element["element"])
            et = el.get("element_type")
            if et not in ("minecraft:single_pool_element",
                          "yungsapi:yung_single_element"):
                raise ValueError("unhandled element type %r in %s" % (et, pool_id))
            loc = el["location"]
            if loc not in variants:
                raise ValueError("pool %s references missing template %s"
                                 % (pool_id, loc))
            el.pop("name", None)
            el.pop("max_count", None)
            el["element_type"] = "minecraft:single_pool_element"
            el["location"] = variants[loc]
            new_element = dict(element)
            new_element["element"] = el
            override = ELEMENT_WEIGHT_OVERRIDES.get(pool_id, {}).get(loc)
            if override:
                new_element["weight"] = override
            elements.append(new_element)
        if not elements:
            raise ValueError("pool ended up empty: " + pool_id)
        new_pool["elements"] = elements
        write_json(os.path.join(
            OUT_DATA, "worldgen/template_pool",
            pool_id.split(":", 1)[1] + ".json"), new_pool)


def write_structure():
    data = load_json(os.path.join(STRUCTURE_SRC, STRUCTURE_NAME + ".json"))
    data["type"] = "minecraft:jigsaw"
    data.setdefault("terrain_adaptation", "none")
    data["liquid_settings"] = "apply_waterlogging"
    write_json(os.path.join(OUT_DATA, "worldgen/structure",
                            STRUCTURE_NAME + ".json"), data)


def write_structure_set():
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
    # Biome tag ({"id": "#c:deep_ocean", "required": false} is valid vanilla).
    src = os.path.join(SRC, "tags/worldgen/biome/has_structure",
                       "better_ocean_monument.json")
    dest = os.path.join(OUT_DATA, "tags/worldgen/biome/has_structure",
                        "better_ocean_monument.json")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy(src, dest)

    # Block tag used by the air rule processor's location predicate.
    write_json(os.path.join(OUT_DATA, "tags/block/water.json"), {
        "replace": False,
        "values": ["minecraft:water", "minecraft:bubble_column"],
    })

    # Explorer maps target the ported monument.
    write_json(os.path.join(
        OUT, "data/minecraft/tags/worldgen/structure/on_ocean_explorer_maps.json"), {
        "replace": True,
        "values": ["betteroceanmonuments:ocean_monument"],
    })

    # Disable vanilla ocean monuments (the mod removes them via mixin).
    write_json(os.path.join(
        OUT, "data/minecraft/tags/worldgen/biome/has_structure/ocean_monument.json"), {
        "replace": True,
        "values": [],
    })


def validate(processor_lists_written):
    pool_paths = glob.glob(os.path.join(
        OUT_DATA, "worldgen/template_pool/**/*.json"), recursive=True)
    written_pools = set()
    for path in pool_paths:
        rel = os.path.relpath(path, os.path.join(OUT_DATA, "worldgen/template_pool"))
        pool_id = "betteroceanmonuments:" + rel[:-5]
        written_pools.add(pool_id)
        data = load_json(path)
        for element in data["elements"]:
            el = element["element"]
            if el.get("element_type") == "minecraft:empty_pool_element":
                continue
            loc = el["location"]
            tmpl = os.path.join(OUT_DATA, "structure",
                                loc.split(":", 1)[1] + ".nbt")
            if not os.path.exists(tmpl):
                raise FileNotFoundError("pool %s references missing template %s"
                                        % (pool_id, loc))
            proc = el.get("processors", "minecraft:empty")
            if proc != "minecraft:empty" and proc not in processor_lists_written:
                raise FileNotFoundError("missing processor list " + proc)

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

    structure = load_json(os.path.join(
        OUT_DATA, "worldgen/structure", STRUCTURE_NAME + ".json"))
    if structure["start_pool"] not in written_pools:
        raise FileNotFoundError("structure start_pool missing "
                                + structure["start_pool"])


def build():
    if not os.path.isdir(SRC):
        raise FileNotFoundError(
            "Better Ocean Monuments sources not found at %s. Clone "
            "https://github.com/YUNG-GANG/YUNGs-Better-Ocean-Monuments there or "
            "set BOM_SRC to its Common/src/main/resources/data/betteroceanmonuments"
            % SRC)

    # Clean only the content owned by this builder.
    shutil.rmtree(OUT_DATA, ignore_errors=True)
    for path in (
        os.path.join(OUT, "data/minecraft/tags/worldgen/structure/on_ocean_explorer_maps.json"),
        os.path.join(OUT, "data/minecraft/tags/worldgen/biome/has_structure/ocean_monument.json"),
    ):
        if os.path.exists(path):
            os.remove(path)

    pools = collect_pools()
    max_offsets = compute_origin_offsets(pools)
    variants, stats = bake_variants(pools, max_offsets)
    write_pools(pools, variants)
    write_structure()
    write_structure_set()
    write_loot_tables()
    write_tags()

    write_json(os.path.join(OUT_DATA, "worldgen/processor_list",
                            PROCESSOR_LIST.split(":", 1)[1] + ".json"),
               build_processor_list())
    processor_lists_written = {PROCESSOR_LIST}

    validate(processor_lists_written)

    totals = {}
    for entry in stats.values():
        for k, v in entry.items():
            totals[k] = totals.get(k, 0) + v
    print("baked %d ocean monument templates" % len(variants))
    print("bake totals:", totals)
    print("output:", OUT)


if __name__ == "__main__":
    build()
