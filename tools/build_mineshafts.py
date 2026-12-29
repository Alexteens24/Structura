#!/usr/bin/env python3
"""Build the Better Mineshafts-inspired portion of mydatapack.

YUNG's Better Mineshafts generates its layouts entirely in Java code (custom
structure type + procedural pieces), so a one-to-one datapack port is not
possible. This builder recreates the mod's style with a vanilla jigsaw
structure instead:

  * shared NBT templates built in mineshaft_geometry.py using marker blocks
    (planks/fence/slab/... stand-ins)
  * one processor list per biome variant, mirroring the mod's structure config
    JSONs: markers are mapped to the biome's real materials, the mod's
    randomizer probabilities are reproduced with rule processors, and biome
    decorations (vines, snow, cacti, mushrooms, moss, dripstone, gravel) are
    placed from decoration markers
  * per-biome template pools reference the shared templates with that biome's
    processor list; structures bind the aliased pool ids via pool_aliases
  * biome tags, structure set and vanilla mineshaft disabling come from the
    mod's own data

The mod repo is expected at upstream/YUNGs-Better-Mineshafts (override with the
BETTERMINESHAFTS_SRC environment variable).
"""

import glob
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nbt
import mineshaft_geometry as mg

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BM_REPO = os.environ.get(
    "BETTERMINESHAFTS_SRC", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "upstream", "YUNGs-Better-Mineshafts"))
SRC = os.path.join(
    BM_REPO, "Common/src/main/resources/data/bettermineshafts")
OUT = os.path.join(ROOT, "mydatapack")
OUT_DATA = os.path.join(OUT, "data/bettermineshafts")

VARIANTS = [
    "oak", "spruce", "spruce_snowy", "jungle", "acacia", "desert",
    "red_desert", "mesa", "ice", "mushroom", "lush", "dripstone", "overgrown",
]

# pool key -> [(template or None for empty, weight)]
# Tuned for large networks: dead ends are rare, intersections common, and
# side rooms almost always connect.
POOLS = {
    "start": [("entrance_top", 1)],
    "shaft_continue": [("shaft", 6), ("shaft_bottom", 5)],
    "big_tunnel": [
        ("big_straight_a", 9), ("big_straight_b", 9),
        ("big_intersection", 6), ("big_end", 8),
    ],
    "small_tunnel": [
        ("small_straight", 8), ("small_turn", 6),
        ("small_stairs", 6), ("small_end", 8),
    ],
    "side_rooms": [
        (None, 3), ("room_small", 7), ("room_dungeon", 4),
        ("room_zombie", 3),
    ],
}

# aliased pool id (used inside shared templates) -> pool key
ALIASES = {
    mg.A_SHAFT: "shaft_continue",
    mg.A_BIG: "big_tunnel",
    mg.A_SMALL: "small_tunnel",
    mg.A_ROOM: "side_rooms",
}

ORE_ENTRIES = [
    ("minecraft:coal_ore", 0.16),
    ("minecraft:iron_ore", 0.16),
    ("minecraft:copper_ore", 0.10),
    ("minecraft:redstone_ore", 0.08),
    ("minecraft:gold_ore", 0.04),
    ("minecraft:lapis_ore", 0.03),
    ("minecraft:diamond_ore", 0.015),
    ("minecraft:emerald_ore", 0.005),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def always_true():
    return {"predicate_type": "minecraft:always_true"}


def rule(out_name, input_predicate, out_props=None, loc_predicate=None):
    out = {"Name": out_name}
    if out_props:
        out["Properties"] = out_props
    return {
        "output_state": out,
        "input_predicate": input_predicate,
        "location_predicate": loc_predicate or always_true(),
    }


def random_block(block, probability):
    return {
        "predicate_type": "minecraft:random_block_match",
        "block": block,
        "probability": probability,
    }


def block_match(block):
    return {"predicate_type": "minecraft:block_match", "block": block}


def state_match(name, props):
    block_state = {"Name": name}
    if props:
        block_state["Properties"] = props
    return {
        "predicate_type": "minecraft:blockstate_match",
        "block_state": block_state,
    }


def out_props(out_name, input_props):
    """Properties for a converted marker, following the marker's shape."""
    if out_name.endswith("_fence"):
        return dict(input_props) if input_props else None
    if out_name.endswith("_slab"):
        return {"type": input_props.get("type", "bottom")}
    if out_name.endswith("_log") or out_name.endswith("_wood") \
            or out_name.endswith("_stem"):
        return {"axis": "y"}
    return None


def randomizer_rules(marker, randomizer):
    rules = []
    for entry in randomizer.get("entries", []):
        block_state = entry["blockState"]
        name = block_state["Name"]
        props = block_state.get("Properties") or out_props(name, {})
        rules.append(rule(name, random_block(marker, entry["probability"]), props))
    rules.append(rule(randomizer["defaultBlockState"]["Name"], block_match(marker)))
    return rules


# ---------------------------------------------------------------------------
# Processor lists
# ---------------------------------------------------------------------------

def build_processor_rules(variant, cfg):
    bs = cfg["blockStates"]
    randomizers = cfg["blockStateRandomizers"]
    deco = cfg.get("decorationChances", {})
    rules = []

    # material randomizers (wall/ceiling, floor, bricks, legs)
    rules += randomizer_rules(mg.MAIN, randomizers["mainRandomizer"])
    rules += randomizer_rules(mg.FLOOR, randomizers["floorRandomizer"])
    rules += randomizer_rules(mg.BRICK, randomizers["brickRandomizer"])
    rules += randomizer_rules(mg.LEG, randomizers["legRandomizer"])

    # supports and slabs
    support = bs["supportBlockState"]["Name"]
    slab = bs["slabBlockState"]["Name"]
    stone_slab = bs["stoneSlabBlockState"]["Name"]
    for props in mg.FENCE_STATES:
        rules.append(rule(support, state_match(mg.SUPPORT, props),
                          out_props(support, props)))
    for props in mg.SLAB_STATES:
        rules.append(rule(slab, state_match(mg.WSLAB, props),
                          out_props(slab, props)))
        rules.append(rule(stone_slab, state_match(mg.SSL, props),
                          out_props(stone_slab, props)))

    # ore deposits (misses blend into the biome's main material)
    for name, probability in ORE_ENTRIES:
        rules.append(rule(name, random_block(mg.ORE, probability)))
    main = bs["mainBlockState"]["Name"]
    rules.append(rule(main, block_match(mg.ORE), out_props(main, {})))

    # decorations: hanging (vines / dripstone / lush)
    if deco.get("dripstoneDecorations"):
        rules.append(rule(
            "minecraft:pointed_dripstone", random_block(mg.HANG, 0.4),
            {"vertical_direction": "down", "thickness": "frustum"}))
    elif deco.get("lushDecorations"):
        rules.append(rule(
            "minecraft:hanging_roots", random_block(mg.HANG, 0.5),
            {"waterlogged": "false"}))
    elif deco.get("vineChance", 0) > 0:
        rules.append(rule(
            "minecraft:vine", random_block(mg.HANG, deco["vineChance"]),
            {"up": "true", "north": "false", "east": "false", "south": "false",
             "west": "false"}))
    rules.append(rule("minecraft:air", block_match(mg.HANG)))

    # decorations: floor props
    if deco.get("snowChance", 0) >= 1:
        rules.append(rule("minecraft:snow", block_match(mg.FPROP),
                          {"layers": "1"}))
    elif deco.get("mushroomChance", 0) > 0:
        rules.append(rule(
            "minecraft:brown_mushroom",
            random_block(mg.FPROP, deco["mushroomChance"])))
    elif deco.get("lushDecorations"):
        rules.append(rule("minecraft:moss_carpet",
                          random_block(mg.FPROP, 0.5)))
    rules.append(rule("minecraft:air", block_match(mg.FPROP)))

    # sand patches and their plants
    floor_default = randomizers["floorRandomizer"]["defaultBlockState"]["Name"]
    if variant == "desert":
        rules.append(rule("minecraft:sand", block_match(mg.SAND_M)))
    elif variant in ("red_desert", "mesa"):
        rules.append(rule("minecraft:red_sand", block_match(mg.SAND_M)))
    else:
        rules.append(rule(floor_default, block_match(mg.SAND_M)))
    if variant in ("desert", "red_desert"):
        rules.append(rule("minecraft:cactus", random_block(mg.PLANT, 0.5),
                          {"age": "0"}))
        rules.append(rule("minecraft:dead_bush", block_match(mg.PLANT)))
    elif variant == "mesa":
        rules.append(rule("minecraft:dead_bush", random_block(mg.PLANT, 0.5)))
        rules.append(rule("minecraft:air", block_match(mg.PLANT)))
    else:
        rules.append(rule("minecraft:air", block_match(mg.PLANT)))

    # gravel piles
    gravel = bs["gravelBlockState"]["Name"]
    chance = deco.get("gravelPileChance", 0)
    if chance > 0:
        rules.append(rule(gravel, random_block(mg.GRAVEL_M, chance)))
    rules.append(rule("minecraft:air", block_match(mg.GRAVEL_M)))

    return rules


def write_processor_list(variant, cfg):
    write_json(os.path.join(
        OUT_DATA, "worldgen/processor_list", "mineshaft_%s.json" % variant), {
        "processors": [{
            "processor_type": "minecraft:rule",
            "rules": build_processor_rules(variant, cfg),
        }],
    })


# ---------------------------------------------------------------------------
# Templates, pools, structures
# ---------------------------------------------------------------------------

def write_templates():
    os.makedirs(os.path.join(OUT_DATA, "structure"), exist_ok=True)
    for name, builder_fn in mg.TEMPLATES.items():
        tag = builder_fn().build_tag()
        nbt.save(os.path.join(OUT_DATA, "structure", name + ".nbt"), tag)


def write_pools(variant):
    processors = "bettermineshafts:mineshaft_%s" % variant
    for pool_key, elements in POOLS.items():
        out_elements = []
        for template, weight in elements:
            if template is None:
                out_elements.append({
                    "weight": weight,
                    "element": {"element_type": "minecraft:empty_pool_element"},
                })
            else:
                out_elements.append({
                    "weight": weight,
                    "element": {
                        "element_type": "minecraft:single_pool_element",
                        "location": "bettermineshafts:" + template,
                        "processors": processors,
                        "projection": "rigid",
                    },
                })
        write_json(os.path.join(
            OUT_DATA, "worldgen/template_pool", "mineshaft_%s" % variant,
            pool_key + ".json"), {
            "name": "bettermineshafts:mineshaft_%s/%s" % (variant, pool_key),
            "fallback": "minecraft:empty",
            "elements": out_elements,
        })


def write_structure(variant):
    aliases = [
        {
            "type": "minecraft:direct",
            "alias": alias,
            "target": "bettermineshafts:mineshaft_%s/%s" % (variant, pool_key),
        }
        for alias, pool_key in ALIASES.items()
    ]
    write_json(os.path.join(
        OUT_DATA, "worldgen/structure", "mineshaft_%s.json" % variant), {
        "type": "minecraft:jigsaw",
        "biomes": "#bettermineshafts:has_structure/better_mineshaft_%s" % variant,
        "step": "underground_structures",
        "spawn_overrides": {},
        "start_pool": "bettermineshafts:mineshaft_%s/start" % variant,
        "start_jigsaw_name": mg.ANCHOR,
        "size": 20,
        "start_height": {
            "type": "minecraft:uniform",
            "min_inclusive": {"absolute": -9},
            "max_inclusive": {"absolute": -7},
        },
        "project_start_to_heightmap": "WORLD_SURFACE_WG",
        "use_expansion_hack": False,
        "max_distance_from_center": 128,
        "liquid_settings": "ignore_waterlogging",
        "terrain_adaptation": "none",
        "pool_aliases": aliases,
    })


def copy_mod_data():
    # biome tags (reference vanilla tags plus optional modded entries)
    for path in glob.glob(os.path.join(
            SRC, "tags/worldgen/biome/has_structure/*.json")):
        dest = os.path.join(OUT_DATA, "tags/worldgen/biome/has_structure",
                            os.path.basename(path))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy(path, dest)

    # structure tag
    dest = os.path.join(OUT_DATA, "tags/worldgen/structure",
                        "better_mineshafts.json")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy(os.path.join(SRC, "tags/worldgen/structure/better_mineshafts.json"),
                dest)

    # structure set
    dest = os.path.join(OUT_DATA, "worldgen/structure_set/mineshafts.json")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy(os.path.join(SRC, "worldgen/structure_set/mineshafts.json"), dest)

    # vanilla structure tag update (adds the new mineshafts)
    mod_data = os.path.join(os.path.dirname(SRC), "minecraft")
    write_json(os.path.join(
        OUT, "data/minecraft/tags/worldgen/structure/mineshaft.json"),
        load_json(os.path.join(
            mod_data, "tags/worldgen/structure/mineshaft.json")))

    # disable vanilla mineshafts (the mod does this via a mixin)
    for name in ("mineshaft", "mineshaft_mesa"):
        write_json(os.path.join(
            OUT, "data/minecraft/tags/worldgen/biome/has_structure",
            name + ".json"), {"replace": True, "values": []})


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate():
    template_names = set(mg.TEMPLATES)
    for name in template_names:
        path = os.path.join(OUT_DATA, "structure", name + ".nbt")
        if not os.path.exists(path):
            raise FileNotFoundError("missing template " + name)

    written_pools = set()
    for variant in VARIANTS:
        for pool_key in POOLS:
            pool_id = "bettermineshafts:mineshaft_%s/%s" % (variant, pool_key)
            path = os.path.join(
                OUT_DATA, "worldgen/template_pool", "mineshaft_%s" % variant,
                pool_key + ".json")
            written_pools.add(pool_id)
            data = load_json(path)
            for element in data["elements"]:
                el = element["element"]
                if el.get("element_type") == "minecraft:empty_pool_element":
                    continue
                if el["location"].split(":", 1)[1] not in template_names:
                    raise FileNotFoundError(
                        "pool %s references unknown template %s"
                        % (pool_id, el["location"]))

    allowed_pools = set(ALIASES) | {"minecraft:empty"}
    for name in template_names:
        path = os.path.join(OUT_DATA, "structure", name + ".nbt")
        _, tag = nbt.load(path)
        d = tag.value
        palette = d["palette"].value
        names = [nbt.get(p.value, "Name") for p in palette]
        for block in d["blocks"].value:
            bv = block.value
            if names[bv["state"].value] != "minecraft:jigsaw":
                continue
            nbt_tag = bv.get("nbt")
            if nbt_tag is None:
                continue
            pool = nbt.get(nbt_tag.value, "pool")
            if pool and pool not in allowed_pools:
                raise FileNotFoundError(
                    "template %s jigsaw references unknown pool %s"
                    % (name, pool))

    for variant in VARIANTS:
        structure = load_json(os.path.join(
            OUT_DATA, "worldgen/structure", "mineshaft_%s.json" % variant))
        if structure["start_pool"] not in written_pools:
            raise FileNotFoundError(
                "structure mineshaft_%s has unknown start pool" % variant)
        for alias in structure["pool_aliases"]:
            if alias["target"] not in written_pools:
                raise FileNotFoundError(
                    "structure mineshaft_%s alias target %s missing"
                    % (variant, alias["target"]))


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def build():
    if not os.path.isdir(SRC):
        raise FileNotFoundError(
            "Better Mineshafts sources not found at %s. Clone "
            "https://github.com/YUNG-GANG/YUNGs-Better-Mineshafts there or set "
            "BETTERMINESHAFTS_SRC to its "
            "Common/src/main/resources/data/bettermineshafts" % SRC)

    shutil.rmtree(OUT_DATA, ignore_errors=True)
    for path in (
        os.path.join(OUT, "data/minecraft/tags/worldgen/structure/mineshaft.json"),
        os.path.join(OUT, "data/minecraft/tags/worldgen/biome/has_structure/mineshaft.json"),
        os.path.join(OUT, "data/minecraft/tags/worldgen/biome/has_structure/mineshaft_mesa.json"),
    ):
        if os.path.exists(path):
            os.remove(path)

    write_templates()
    for variant in VARIANTS:
        cfg = load_json(os.path.join(
            SRC, "worldgen/structure", "mineshaft_%s.json" % variant))["config"]
        write_processor_list(variant, cfg)
        write_pools(variant)
        write_structure(variant)
    copy_mod_data()
    validate()

    print("built %d mineshaft templates, %d biome variants"
          % (len(mg.TEMPLATES), len(VARIANTS)))
    print("output:", OUT)


if __name__ == "__main__":
    build()
