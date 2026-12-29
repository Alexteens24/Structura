#!/usr/bin/env python3
"""Build the Better Dungeons portion of mydatapack.

Reads the mod's data-driven resources (templates, pools, processor lists,
structures, tags, loot, advancements) and emits vanilla datapack files:
  * custom processors are baked into per-processor-list template variants
  * world-dependent behavior is converted to vanilla rule processors
  * yungsapi pool elements become vanilla single_pool_elements
  * spider dungeon is dropped

Only the files this builder owns are cleaned/rewritten so other mods can
share the same mydatapack output directory.
"""

import glob
import json
import os
import random
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nbt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BD_REPO = os.environ.get(
    "BETTERDUNGEONS_SRC", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "upstream", "YUNGs-Better-Dungeons"))
SRC = os.path.join(BD_REPO, "Common/src/main/resources/data/betterdungeons")
OUT = os.path.join(ROOT, "mydatapack")
OUT_DATA = os.path.join(OUT, "data/betterdungeons")

STRUCT_SRC = os.path.join(SRC, "structure")
POOL_SRC = os.path.join(SRC, "worldgen/template_pool")
PROC_SRC = os.path.join(SRC, "worldgen/processor_list")
STRUCTURE_SRC = os.path.join(SRC, "worldgen/structure")
SET_SRC = os.path.join(SRC, "worldgen/structure_set")

DUNGEON_STRUCTURES = [
    "small_dungeon",
    "skeleton_dungeon",
    "zombie_dungeon",
    "small_nether_dungeon",
]

AIR_TAG = "betterdungeons:air"
AIR_OR_LIQUID_TAG = "betterdungeons:air_or_liquid"
LIQUIDS_TAG = "betterdungeons:liquids"

CHEST_BLOCKS = {"minecraft:chest", "minecraft:trapped_chest"}
SKULL_SUFFIXES = ("_skull", "_head")

# multiplier applied to the capped-element weight to produce an equivalent
# empty_pool_element weight (see max_count note in the pool writer)
# Each room spawns ~8 attempts at another room, so the empty weight must keep
# the per-attempt rate well under 1/8 or the structure fills the whole
# max_distance_from_center volume. floor1 lands near the mod's ~23 room cap;
# floor2 needs a higher rate because the stairs into it are rare.
MAX_COUNT_THINNING = {
    "betterdungeons:zombie_dungeon/floor1_hall": 8.8,
    "betterdungeons:zombie_dungeon/floor2_hall": 4.6,
    "betterdungeons:zombie_dungeon/tombstones": 20,
}

# With max_count the mod keeps most of the 8 starting staircases intact;
# vanilla rolls each one independently, so weight the real stairs above the
# crumbled dead ends.
ELEMENT_WEIGHT_OVERRIDES = {
    "betterdungeons:zombie_dungeon/big_stairs": {
        "betterdungeons:zombie_dungeon/big_stairs/big_stairs_0": 9,
    },
}

# The mod relies on yungsapi max_count to bound zombie expansion; vanilla's
# only hard bound is jigsaw depth, so trim the zombie structure's size.
STRUCTURE_OVERRIDES = {
    "zombie_dungeon": {"size": 12},
}


# ---------------------------------------------------------------------------
# NBT helpers
# ---------------------------------------------------------------------------

def comp(d):
    return nbt.Tag(nbt.TAG_COMPOUND, d)


def s(value):
    return nbt.Tag(nbt.TAG_STRING, value)


def i(value):
    return nbt.Tag(nbt.TAG_INT, int(value))


def sh(value):
    return nbt.Tag(nbt.TAG_SHORT, int(value))


def fl(value):
    return nbt.Tag(nbt.TAG_FLOAT, float(value))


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


def tag_bool(tag):
    return bool(tag.value)


# ---------------------------------------------------------------------------
# Baked content definitions
# ---------------------------------------------------------------------------

# (pattern id, color) tuples, from the mod's Banner factories
BANNERS = {
    "small_skeleton": {
        "block": "minecraft:black_wall_banner",
        "patterns": [
            ("curly_border", "white"),
            ("stripe_center", "white"),
            ("stripe_bottom", "black"),
            ("stripe_top", "white"),
            ("creeper", "white"),
            ("gradient", "black"),
        ],
        "translate": "betterdungeons.small_dungeon.banner.skeleton",
        "fallback": "Vengeful Banner",
        "color": "dark_gray",
    },
    "small_zombie": {
        "block": "minecraft:red_wall_banner",
        "patterns": [
            ("triangle_bottom", "pink"),
            ("circle", "gray"),
            ("gradient", "black"),
            ("triangles_top", "white"),
            ("triangles_bottom", "white"),
            ("border", "green"),
        ],
        "translate": "betterdungeons.small_dungeon.banner.zombie",
        "fallback": "Foul Banner",
        "color": "dark_green",
    },
    "nether_skeleton": {
        "block": "minecraft:black_wall_banner",
        "patterns": [
            ("curly_border", "white"),
            ("stripe_center", "white"),
            ("stripe_bottom", "black"),
            ("stripe_top", "white"),
            ("creeper", "white"),
            ("gradient", "black"),
        ],
        "translate": "betterdungeons.small_dungeon.banner.skeleton",
        "fallback": "Vengeful Banner",
        "color": "dark_gray",
    },
    "nether_wither_skeleton": {
        "block": "minecraft:red_wall_banner",
        "patterns": [
            ("curly_border", "black"),
            ("stripe_center", "black"),
            ("stripe_bottom", "red"),
            ("creeper", "black"),
            ("stripe_top", "black"),
            ("gradient_up", "black"),
        ],
        "translate": "betterdungeons.nether_dungeon.banner.decay",
        "fallback": "Banner of Decay",
        "color": "dark_purple",
    },
    "nether_zombified_piglin": {
        "block": "minecraft:pink_wall_banner",
        "patterns": [
            ("stripe_left", "green"),
            ("triangles_top", "black"),
            ("triangles_top", "pink"),
            ("stripe_center", "pink"),
            ("half_vertical_right", "light_gray"),
            ("diagonal_right", "green"),
            ("creeper", "white"),
            ("half_horizontal_bottom", "pink"),
            ("rhombus", "pink"),
            ("piglin", "black"),
            ("gradient_up", "pink"),
            ("stripe_bottom", "black"),
        ],
        "translate": "betterdungeons.nether_dungeon.banner.pork",
        "fallback": "Banner of Pork",
        "color": "light_purple",
    },
    "nether_blaze": {
        "block": "minecraft:red_wall_banner",
        "patterns": [
            ("small_stripes", "yellow"),
            ("triangle_top", "red"),
            ("triangle_top", "red"),
            ("flower", "orange"),
            ("skull", "yellow"),
            ("curly_border", "red"),
            ("gradient_up", "black"),
        ],
        "translate": "betterdungeons.nether_dungeon.banner.rage",
        "fallback": "Banner of Rage",
        "color": "gold",
    },
}

CANDLES = [
    "minecraft:candle",
    "minecraft:white_candle",
    "minecraft:gray_candle",
    "minecraft:light_gray_candle",
    "minecraft:brown_candle",
    "minecraft:green_candle",
    "minecraft:purple_candle",
    "minecraft:black_candle",
]

FLOWER_SELECTOR = [
    ("minecraft:flower_pot", 1.0),
    ("minecraft:potted_cornflower", 0.1),
    ("minecraft:potted_brown_mushroom", 0.1),
    ("minecraft:potted_red_mushroom", 0.1),
    ("minecraft:potted_dead_bush", 0.4),
    ("minecraft:potted_poppy", 0.1),
]

STAIR_SELECTOR = [
    ("minecraft:cobblestone_stairs", 1.0),
    ("minecraft:mossy_cobblestone_stairs", 0.4),
    ("minecraft:cobblestone_slab", 0.1),
    ("minecraft:mossy_cobblestone_slab", 0.1),
    ("minecraft:cave_air", 0.1),
    ("minecraft:cobblestone", 0.1),
    ("minecraft:mossy_cobblestone", 0.1),
]

CUBBY_SELECTOR = [
    ("minecraft:cobblestone_stairs", 1.0),
    ("minecraft:mossy_cobblestone_stairs", 0.4),
    ("minecraft:cobblestone_slab", 0.1),
    ("minecraft:mossy_cobblestone_slab", 0.1),
]

FACING_VECTORS = {
    "north": (0, 0, -1),
    "south": (0, 0, 1),
    "west": (-1, 0, 0),
    "east": (1, 0, 0),
}

OPPOSITE = {
    "north": "south",
    "south": "north",
    "west": "east",
    "east": "west",
}

STONE_BRICK_OUTPUTS = [
    ("minecraft:mossy_stone_bricks", 0.2),
    ("minecraft:cracked_stone_bricks", 0.2 / 1.5),
]


def weighted_choice(rng, options):
    total = sum(w for _, w in options)
    r = rng.random() * total
    upto = 0.0
    for value, weight in options:
        upto += weight
        if r < upto:
            return value
    return options[-1][0]


# ---------------------------------------------------------------------------
# NBT payload builders
# ---------------------------------------------------------------------------

def item_stack(item_id):
    return comp({"id": s(item_id), "count": i(1)})


def banner_nbt(defn):
    patterns = [
        comp({"pattern": s("minecraft:" + p), "color": s(c)})
        for p, c in defn["patterns"]
    ]
    components = {
        "minecraft:item_name": comp({
            "translate": s(defn["translate"]),
            "fallback": s(defn["fallback"]),
            "color": s(defn["color"]),
        }),
        "minecraft:tooltip_display": comp({
            "hidden_components": lst(nbt.TAG_STRING, [s("minecraft:banner_patterns")]),
        }),
    }
    return {
        "id": s("minecraft:banner"),
        "patterns": lst(nbt.TAG_COMPOUND, patterns),
        "components": comp(components),
    }


def spawner_entity(mob, extra=None):
    d = {"id": s(mob)}
    if extra:
        d.update(extra)
    return comp(d)


def spawner_nbt(spec, rng=None):
    """spec: dict with mob, max_nearby, required_range, max_delay, potentials, extra."""
    entity = spawner_entity(spec["mob"], spec.get("extra"))
    spawn_data = comp({"entity": entity})
    d = {
        "id": s("minecraft:mob_spawner"),
        "Delay": sh(20),
        "MinSpawnDelay": sh(200),
        "MaxSpawnDelay": sh(spec.get("max_delay", 800)),
        "SpawnCount": sh(4),
        "MaxNearbyEntities": sh(spec.get("max_nearby", 6)),
        "RequiredPlayerRange": sh(spec.get("required_range", 16)),
        "SpawnRange": sh(4),
        "SpawnData": spawn_data,
    }
    if spec.get("potentials", True):
        d["SpawnPotentials"] = lst(nbt.TAG_COMPOUND, [
            comp({"data": spawn_data, "weight": i(1)})
        ])
    else:
        d["SpawnPotentials"] = lst(nbt.TAG_COMPOUND, [])
    return d


def wither_skeleton_extra():
    return {
        "ArmorItems": lst(nbt.TAG_COMPOUND, [
            item_stack("minecraft:netherite_boots"),
            item_stack("minecraft:netherite_leggings"),
            item_stack("minecraft:netherite_chestplate"),
            item_stack("minecraft:netherite_helmet"),
        ]),
        "ArmorDropChances": lst(nbt.TAG_FLOAT, [fl(0), fl(0), fl(0), fl(0)]),
        "HandItems": lst(nbt.TAG_COMPOUND, [item_stack("minecraft:stone_sword")]),
    }


def tombstone_extra():
    return {
        "HandItems": lst(nbt.TAG_COMPOUND, [item_stack("minecraft:iron_sword")]),
    }


# ---------------------------------------------------------------------------
# Processor list classification
# ---------------------------------------------------------------------------

BAKED_ONLY = {
    "betterdungeons:head_processor",
    "betterdungeons:nether_block_processor",
    "betterdungeons:small_dungeon_ore_processor",
    "betterdungeons:small_dungeon_banner_processor",
    "betterdungeons:mob_spawner_processor",
    "betterdungeons:candle_processor",
    "betterdungeons:small_dungeon_chest_processor",
    "betterdungeons:small_dungeon_ceiling_prop_processor",
    "betterdungeons:small_dungeon_ceiling_lamp_processor",
    "betterdungeons:small_dungeon_leg_processor",
    "betterdungeons:skeleton_mob_spawner_processor",
    "betterdungeons:skeleton_dungeon_leg_processor",
    "betterdungeons:zombie_dungeon_flower_pot_processor",
    "betterdungeons:zombie_dungeon_stair_processor",
    "betterdungeons:zombie_dungeon_cubby_processor",
    "betterdungeons:zombie_mob_spawner_processor",
    "betterdungeons:zombie_tombstone_spawner_processor",
    "betterdungeons:zombie_main_stairs_processor",
    "betterdungeons:small_nether_dungeon_banner_processor",
    "betterdungeons:small_nether_dungeon_head_processor",
    "betterdungeons:small_nether_dungeon_lava_block_processor",
    "betterdungeons:small_nether_dungeon_entrance_stairs_processor",
    "betterdungeons:small_nether_dungeon_leg_processor",
    "betterdungeons:small_nether_dungeon_mob_spawner_processor",
}


def spawner_spec_for(processor):
    t = processor["processor_type"]
    if t == "betterdungeons:mob_spawner_processor":
        return {"mob": processor["spawner_mob"]}
    if t == "betterdungeons:skeleton_mob_spawner_processor":
        return {
            "mob": "minecraft:skeleton",
            "max_nearby": 8,
            "required_range": 18,
            "max_delay": 650,
        }
    if t == "betterdungeons:zombie_mob_spawner_processor":
        return {"mob": "minecraft:zombie", "max_nearby": 8}
    if t == "betterdungeons:small_nether_dungeon_mob_spawner_processor":
        mob = processor["spawner_mob"]
        spec = {"mob": mob}
        if mob == "minecraft:wither_skeleton":
            spec["extra"] = wither_skeleton_extra()
        return spec
    return None


def build_flags(processors):
    flags = {}
    for p in processors:
        t = p["processor_type"]
        if t == "betterdungeons:small_dungeon_banner_processor":
            flags["banner"] = {
                "type": "small_" + p["dungeon_type"],
                "placeholder": "minecraft:red_wall_banner",
                "removed": "minecraft:cave_air",
            }
        elif t == "betterdungeons:small_nether_dungeon_banner_processor":
            flags["banner"] = {
                "type": "nether_" + p["dungeon_type"],
                "placeholder": "minecraft:gray_wall_banner",
                "removed": "minecraft:air",
            }
        elif t in (
            "betterdungeons:mob_spawner_processor",
            "betterdungeons:skeleton_mob_spawner_processor",
            "betterdungeons:zombie_mob_spawner_processor",
            "betterdungeons:small_nether_dungeon_mob_spawner_processor",
        ):
            flags["spawner"] = spawner_spec_for(p)
        elif t == "betterdungeons:candle_processor":
            flags["candle"] = True
        elif t == "betterdungeons:small_dungeon_chest_processor":
            flags["chest"] = True
        elif t == "betterdungeons:small_dungeon_ceiling_prop_processor":
            flags["ceiling_props"] = True
        elif t == "betterdungeons:small_dungeon_ceiling_lamp_processor":
            flags["ceiling_lamp"] = True
        elif t == "betterdungeons:small_dungeon_leg_processor":
            flags["small_leg"] = True
        elif t == "betterdungeons:skeleton_dungeon_leg_processor":
            flags["skeleton_leg"] = True
        elif t == "betterdungeons:zombie_dungeon_stair_processor":
            flags["zombie_stair"] = True
        elif t == "betterdungeons:zombie_dungeon_cubby_processor":
            flags["zombie_cubby"] = True
        elif t == "betterdungeons:zombie_dungeon_flower_pot_processor":
            flags["flower_pot"] = True
        elif t == "betterdungeons:zombie_tombstone_spawner_processor":
            flags["tombstone"] = True
        elif t == "betterdungeons:zombie_main_stairs_processor":
            flags["main_stairs"] = True
        elif t == "betterdungeons:small_nether_dungeon_head_processor":
            flags["nether_head"] = True
        elif t == "betterdungeons:small_nether_dungeon_lava_block_processor":
            flags["nether_lava"] = True
        elif t == "betterdungeons:small_nether_dungeon_entrance_stairs_processor":
            flags["nether_entrance"] = True
        elif t == "betterdungeons:small_nether_dungeon_leg_processor":
            flags["nether_leg"] = True
    return flags


# ---------------------------------------------------------------------------
# Vanilla rule / processor builders
# ---------------------------------------------------------------------------

def block_match(block, probability=None):
    d = {"block": block}
    if probability is not None:
        d["predicate_type"] = "minecraft:random_block_match"
        d["probability"] = probability
    else:
        d["predicate_type"] = "minecraft:block_match"
    return d


def always_true():
    return {"predicate_type": "minecraft:always_true"}


def block_tag(tag):
    return {"predicate_type": "minecraft:tag_match", "tag": tag}


def output_state(name, props=None):
    d = {"Name": name}
    if props:
        d["Properties"] = props
    return d


def rule(out_name, input_block=None, out_props=None, input_prob=None,
         loc_tag=None):
    return {
        "output_state": output_state(out_name, out_props),
        "input_predicate": block_match(input_block, input_prob),
        "location_predicate": block_tag(loc_tag) if loc_tag else always_true(),
    }


def rule_processor(rules):
    return {"processor_type": "minecraft:rule", "rules": rules}


def block_ignore(blocks):
    return {
        "processor_type": "minecraft:block_ignore",
        "blocks": [output_state(b) for b in blocks],
    }


def ruined_stone_rules():
    return [
        rule("minecraft:cave_air", "minecraft:yellow_stained_glass", loc_tag=AIR_TAG),
        rule("minecraft:mossy_stone_bricks", "minecraft:yellow_stained_glass",
             input_prob=0.2),
        rule("minecraft:cracked_stone_bricks", "minecraft:yellow_stained_glass",
             input_prob=0.2 / 1.5),
        rule("minecraft:stone_bricks", "minecraft:yellow_stained_glass"),
        rule("minecraft:cave_air", "minecraft:prismarine_brick_slab", loc_tag=AIR_TAG),
        rule("minecraft:mossy_stone_brick_slab", "minecraft:prismarine_brick_slab",
             out_props={"type": "top"}, input_prob=0.3 / 1.3),
        rule("minecraft:stone_brick_slab", "minecraft:prismarine_brick_slab",
             out_props={"type": "top"}),
    ]


def zombie_rot_rules():
    return [
        rule("minecraft:cave_air", "minecraft:cobblestone", loc_tag=AIR_TAG),
        rule("minecraft:cave_air", "minecraft:cyan_terracotta", loc_tag=AIR_TAG),
        rule("minecraft:cave_air", "minecraft:cobblestone_stairs", loc_tag=AIR_TAG),
    ]


def zombie_leg_rules():
    return [
        rule("minecraft:smooth_stone", "minecraft:magenta_stained_glass",
             loc_tag=AIR_OR_LIQUID_TAG),
        rule("minecraft:smooth_stone_slab", "minecraft:purpur_slab",
             loc_tag=AIR_OR_LIQUID_TAG),
    ]


def convert_processors(processors):
    out = []
    for p in processors:
        t = p["processor_type"]
        if t == "minecraft:rule":
            out.append(p)
        elif t == "betterdungeons:skeleton_dungeon_ruined_stone_bricks_processor":
            out.append(rule_processor(ruined_stone_rules()))
        elif t == "betterdungeons:small_dungeon_cobblestone_processor":
            out.append(rule_processor([
                rule("minecraft:cave_air", "minecraft:cobblestone", loc_tag=AIR_TAG),
            ]))
        elif t == "betterdungeons:small_dungeon_ceiling_processor":
            out.append(rule_processor([
                rule("minecraft:cobblestone", "minecraft:orange_stained_glass",
                     loc_tag=LIQUIDS_TAG),
            ]))
            out.append(block_ignore(["minecraft:orange_stained_glass"]))
        elif t == "betterdungeons:zombie_rot_processor":
            out.append(rule_processor(zombie_rot_rules()))
        elif t == "betterdungeons:zombie_dungeon_leg_processor":
            out.append(rule_processor(zombie_leg_rules()))
            out.append(block_ignore([
                "minecraft:magenta_stained_glass",
                "minecraft:purpur_slab",
            ]))
        elif t in BAKED_ONLY:
            continue
        else:
            raise ValueError("Unhandled processor type: " + t)
    return out


# ---------------------------------------------------------------------------
# Baking
# ---------------------------------------------------------------------------

class TemplateBaker:
    def __init__(self, rel_path, list_id, flags):
        self.rel_path = rel_path
        self.list_id = list_id
        self.flags = flags
        self.rng = random.Random(rel_path + "|" + list_id)
        self.root_name, self.tag = nbt.load(os.path.join(STRUCT_SRC, rel_path + ".nbt"))
        self.d = self.tag.value
        self.palette = self.d["palette"].value
        self.blocks = self.d["blocks"].value
        self.size = [t.value for t in self.d["size"].value]
        self.occupancy = {block_pos(b.value) for b in self.blocks}
        self.state_cache = {}
        self.new_blocks = []
        self.entrance_markers = []
        self.stats = {
            "banners_kept": 0,
            "banners_removed": 0,
            "chests_kept": 0,
            "chests_removed": 0,
            "spawners": 0,
            "candles": 0,
            "skulls_removed": 0,
            "entrance_stairs": 0,
        }
        self.chest_count = 0

    # -- state helpers ------------------------------------------------------
    def palette_entry(self, bv):
        return self.palette[bv["state"].value]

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

    def set_nbt(self, bv, nbt_dict):
        if nbt_dict is None:
            bv.pop("nbt", None)
        else:
            bv["nbt"] = comp(nbt_dict)

    def replace(self, bv, name, props=None, nbt_dict="keep"):
        self.set_state(bv, name, props)
        if nbt_dict != "keep":
            self.set_nbt(bv, nbt_dict)

    def add_block(self, pos, name, props=None, nbt_dict=None):
        if pos in self.occupancy:
            return False
        bv = {
            "pos": lst(nbt.TAG_INT, [i(v) for v in pos]),
            "state": i(self.add_state(name, props)),
        }
        if nbt_dict is not None:
            bv["nbt"] = comp(nbt_dict)
        self.new_blocks.append(comp(bv))
        self.occupancy.add(pos)
        return True

    def in_bounds(self, pos):
        return all(0 <= pos[a] < self.size[a] for a in range(3))

    def empty_patterns(self, bv):
        nbt_tag = bv.get("nbt")
        if nbt_tag is None:
            return True
        d = nbt_tag.value
        for key in ("patterns", "Patterns"):
            patterns = d.get(key)
            if patterns is not None and patterns.value:
                return False
        return True

    # -- baking -------------------------------------------------------------
    def bake(self):
        for btag in list(self.blocks):
            self.process_block(btag.value)
        self.modernize_final_states()
        self.apply_entrance_stairs()
        if self.new_blocks:
            self.blocks.extend(self.new_blocks)
        return self.root_name, self.tag

    def adjacent_block(self, bv):
        pos = block_pos(bv)
        for btag in self.blocks:
            other = btag.value
            if other is bv:
                continue
            if entry_name(self.palette_entry(other)) == "minecraft:jigsaw":
                continue
            opos = block_pos(other)
            diffs = [abs(pos[a] - opos[a]) for a in range(3)]
            if sorted(diffs) == [0, 0, 1]:
                return other
        return None

    def modernize_final_states(self):
        # Jigsaw final_state strings are parsed without datafixing, and vanilla
        # JigsawReplacementProcessor drops their NBT (it builds the replacement
        # block with a null tag). Spawners placed via final_state would
        # therefore always be empty, so move the spawner into the adjacent prop
        # cell and leave that prop's block at the jigsaw cell instead - the
        # same layout the mod uses in cubby_prop_spawner_2.
        spec = self.flags.get("spawner")
        for btag in self.blocks:
            bv = btag.value
            if entry_name(self.palette_entry(bv)) != "minecraft:jigsaw":
                continue
            nt = bv.get("nbt")
            if nt is None:
                continue
            fs_tag = nt.value.get("final_state")
            if fs_tag is None or "spawner" not in fs_tag.value:
                continue
            neighbor = self.adjacent_block(bv) if spec else None
            if neighbor is not None:
                entry = self.palette_entry(neighbor)
                props = entry_props(entry)
                prop_str = entry_name(entry)
                if props:
                    prop_str += "[" + ",".join(
                        "%s=%s" % (k, props[k]) for k in sorted(props)) + "]"
                fs_tag.value = prop_str
                self.replace(neighbor, "minecraft:spawner", None,
                             nbt_dict=spawner_nbt(spec))
                self.stats["spawners"] += 1
            else:
                fs_tag.value = "minecraft:air"

    def process_block(self, bv):
        entry = self.palette_entry(bv)
        name = entry_name(entry)
        props = entry_props(entry)

        if name == "minecraft:chain":
            self.replace(bv, "minecraft:iron_chain", {
                "axis": props.get("axis", "y"),
                "waterlogged": props.get("waterlogged", "false"),
            }, nbt_dict="keep")
            name = "minecraft:iron_chain"
            props = entry_props(self.palette_entry(bv))

        banner = self.flags.get("banner")
        if banner and name == banner["placeholder"] and self.empty_patterns(bv):
            if self.stats["banners_kept"] < 2 and self.rng.random() <= 0.1:
                defn = BANNERS[banner["type"]]
                facing = props.get("facing", "north")
                self.replace(bv, defn["block"], {"facing": facing},
                             nbt_dict=banner_nbt(defn))
                self.stats["banners_kept"] += 1
            else:
                self.replace(bv, banner["removed"], nbt_dict=None)
                self.stats["banners_removed"] += 1
            return

        spawner = self.flags.get("spawner")
        if spawner and name == "minecraft:spawner":
            self.set_nbt(bv, spawner_nbt(spawner))
            self.stats["spawners"] += 1
            return

        if self.flags.get("candle") and name == "minecraft:sea_pickle":
            candle = self.rng.choice(CANDLES)
            count = self.rng.randint(1, 4)
            lit = self.rng.random() < 0.1
            self.replace(bv, candle, {
                "candles": str(count),
                "lit": "true" if lit else "false",
                "waterlogged": "false",
            }, nbt_dict="keep")
            self.stats["candles"] += 1
            return

        if self.flags.get("chest") and name in CHEST_BLOCKS:
            if self.chest_count < 1:
                self.chest_count += 1
                self.stats["chests_kept"] += 1
            elif self.chest_count < 2 and self.rng.random() <= 0.2:
                self.chest_count += 1
                self.stats["chests_kept"] += 1
            else:
                self.replace(bv, "minecraft:cave_air", nbt_dict=None)
                self.stats["chests_removed"] += 1
            return

        if self.flags.get("ceiling_props"):
            if name == "minecraft:magenta_stained_glass":
                if self.rng.random() < 0.2:
                    self.replace(bv, "minecraft:iron_chain", nbt_dict="keep")
                else:
                    self.replace(bv, "minecraft:cave_air", nbt_dict="keep")
                return
            if name == "minecraft:brown_stained_glass":
                if self.rng.random() < 0.5:
                    self.replace(bv, "minecraft:iron_chain", nbt_dict="keep")
                else:
                    self.replace(bv, "minecraft:cave_air", nbt_dict="keep")
                return

        if self.flags.get("ceiling_lamp") and name == "minecraft:cyan_stained_glass":
            if self.rng.random() < 0.625:
                self.replace(bv, "minecraft:iron_chain", nbt_dict=None)
            else:
                self.replace(bv, "minecraft:cave_air", nbt_dict=None)
            return

        if self.flags.get("small_leg") and name == "minecraft:yellow_stained_glass":
            self.replace(bv, "minecraft:mossy_cobblestone", nbt_dict=None)
            return

        if self.flags.get("skeleton_leg") and name == "minecraft:blue_stained_glass":
            self.replace(bv, "minecraft:cobblestone", nbt_dict=None)
            return

        if self.flags.get("flower_pot") and name == "minecraft:potted_cornflower":
            self.replace(bv, weighted_choice(self.rng, FLOWER_SELECTOR),
                         nbt_dict="keep")
            return

        if self.flags.get("zombie_stair") and name == "minecraft:cobblestone_stairs":
            chosen = weighted_choice(self.rng, STAIR_SELECTOR)
            new_props = None
            if chosen.endswith("_stairs"):
                new_props = {
                    "facing": props.get("facing", "north"),
                    "half": props.get("half", "bottom"),
                    "shape": props.get("shape", "straight"),
                    "waterlogged": props.get("waterlogged", "false"),
                }
            self.replace(bv, chosen, new_props, nbt_dict=None)
            return

        if self.flags.get("zombie_cubby") and name == "minecraft:cobblestone_stairs":
            chosen = weighted_choice(self.rng, CUBBY_SELECTOR)
            new_props = None
            if chosen.endswith("_stairs"):
                new_props = {
                    "facing": props.get("facing", "north"),
                    "half": props.get("half", "bottom"),
                    "shape": props.get("shape", "straight"),
                    "waterlogged": props.get("waterlogged", "false"),
                }
            elif chosen.endswith("_slab"):
                slab_type = "top" if props.get("half") == "top" else "bottom"
                new_props = {
                    "type": slab_type,
                    "waterlogged": props.get("waterlogged", "false"),
                }
            self.replace(bv, chosen, new_props, nbt_dict="keep")
            return

        if self.flags.get("tombstone") and name == "minecraft:black_stained_glass":
            self.replace(bv, "minecraft:spawner", None, nbt_dict=spawner_nbt({
                "mob": "minecraft:skeleton",
                "potentials": False,
                "extra": tombstone_extra(),
            }))
            self.stats["spawners"] += 1
            return

        if self.flags.get("main_stairs") and name == "minecraft:warped_stairs":
            self.replace(bv, "minecraft:cave_air", nbt_dict=None)
            return

        if self.flags.get("nether_head") and name.endswith(SKULL_SUFFIXES):
            if self.rng.random() > 0.167:
                self.replace(bv, "minecraft:air", nbt_dict=None)
                self.stats["skulls_removed"] += 1
            return

        if self.flags.get("nether_lava") and name == "minecraft:orange_wool":
            self.replace(bv, "minecraft:lava", nbt_dict=None)
            return

        if self.flags.get("nether_entrance") and name == "minecraft:brick_stairs":
            self.replace(bv, "minecraft:nether_bricks", nbt_dict="keep")
            self.entrance_markers.append((block_pos(bv), dict(props)))
            return

        if self.flags.get("nether_leg") and name == "minecraft:orange_terracotta":
            self.replace(bv, "minecraft:nether_bricks", nbt_dict=None)
            return

    def apply_entrance_stairs(self):
        for pos, props in self.entrance_markers:
            facing = props.get("facing", "north")
            dx, _, dz = FACING_VECTORS[facing]
            adj = (pos[0] + dx, pos[1], pos[2] + dz)
            # The mod writes the stair outside the template; grow the piece so
            # vanilla actually places it (StructurePiece clips to its bounds).
            for axis, delta in ((0, dx), (2, dz)):
                if delta > 0 and adj[axis] >= self.size[axis]:
                    self.size[axis] = adj[axis] + 1
                elif delta < 0 and adj[axis] < 0:
                    continue
            if not self.in_bounds(adj):
                continue
            new_props = dict(props)
            new_props["facing"] = OPPOSITE[facing]
            self.put_block(adj, "minecraft:nether_brick_stairs", new_props)
            self.stats["entrance_stairs"] += 1
        self.d["size"] = lst(nbt.TAG_INT, [i(v) for v in self.size])

    def put_block(self, pos, name, props=None, nbt_dict=None):
        for btag in self.blocks:
            if block_pos(btag.value) == pos:
                self.replace(btag.value, name, props, nbt_dict=nbt_dict)
                return
        self.add_block(pos, name, props, nbt_dict=nbt_dict)


# ---------------------------------------------------------------------------
# Datapack generation
# ---------------------------------------------------------------------------

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def list_key(list_id):
    return list_id.split(":", 1)[1].replace("/", "_")


def is_spider(name):
    return "spider" in name


def collect_processor_lists():
    lists = {}
    for path in glob.glob(PROC_SRC + "/**/*.json", recursive=True):
        rel = os.path.relpath(path, PROC_SRC)[:-5]
        list_id = "betterdungeons:" + rel
        data = load_json(path)
        lists[list_id] = data
    return lists


def collect_pools():
    pools = {}
    for path in glob.glob(POOL_SRC + "/**/*.json", recursive=True):
        rel = os.path.relpath(path, POOL_SRC)[:-5]
        pool_id = "betterdungeons:" + rel
        pools[pool_id] = load_json(path)
    return pools


def fix_template_location(loc):
    # The mod ships one broken reference; the template actually lives in big_stairs/.
    if loc == "betterdungeons:zombie_dungeon/big_stairs_crumbled_0":
        return "betterdungeons:zombie_dungeon/big_stairs/big_stairs_crumbled_0"
    return loc


def template_rel(loc):
    return loc.split(":", 1)[1]


def build():
    if not os.path.isdir(SRC):
        raise FileNotFoundError(
            "Better Dungeons sources not found at %s. Clone "
            "https://github.com/YUNG-GANG/YUNGs-Better-Dungeons there or set "
            "BETTERDUNGEONS_SRC to its "
            "Common/src/main/resources/data/betterdungeons" % BD_REPO)

    # Clean only the content owned by this builder, in case other mods are
    # merged into the same mydatapack output directory.
    shutil.rmtree(OUT_DATA, ignore_errors=True)
    for name in ("monster_room", "monster_room_deep"):
        path = os.path.join(OUT, "data/minecraft/worldgen/placed_feature", name + ".json")
        if os.path.exists(path):
            os.remove(path)

    processor_lists = collect_processor_lists()
    pools = collect_pools()

    # Drop spider processor lists.
    processor_lists = {
        k: v for k, v in processor_lists.items() if not is_spider(k)
    }

    pool_flags = {}
    for pool_id, flags in processor_lists.items():
        pool_flags[pool_id] = build_flags(flags["processors"])
    pool_flags["minecraft:empty"] = {}

    # Collect template/processor pairs from non-spider pools.
    pairs = set()
    for pool_id, pool in pools.items():
        if is_spider(pool_id):
            continue
        for element in pool.get("elements", []):
            el = element.get("element", {})
            loc = el.get("location")
            if not loc:
                raise ValueError("pool element without location in " + pool_id)
            loc = fix_template_location(loc)
            proc = el.get("processors", "minecraft:empty")
            if is_spider(proc) or is_spider(loc):
                continue
            if proc not in pool_flags:
                raise ValueError("unknown processor list %r in %s" % (proc, pool_id))
            pairs.add((loc, proc))

    # Bake one template variant per (template, processor list).
    variants = {}
    bake_report = {}
    for loc, proc in sorted(pairs):
        rel = template_rel(loc)
        src_path = os.path.join(STRUCT_SRC, rel + ".nbt")
        if not os.path.exists(src_path):
            raise FileNotFoundError("missing template: " + loc)
        baker = TemplateBaker(rel, proc, pool_flags[proc])
        root_name, tag = baker.bake()
        key = "empty" if proc == "minecraft:empty" else list_key(proc)
        out_rel = os.path.join("data/betterdungeons/structure/baked",
                               rel + "__" + key + ".nbt")
        out_path = os.path.join(OUT, out_rel)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        nbt.save(out_path, tag, root_name)
        variants[(loc, proc)] = "betterdungeons:" + os.path.join(
            "baked", rel + "__" + key).replace(os.sep, "/")
        bake_report[(loc, proc)] = baker.stats

    # Write rewritten pools.
    written_pools = set()
    for pool_id, pool in pools.items():
        if is_spider(pool_id):
            continue
        new_pool = {"name": pool.get("name", pool_id)}
        fallback = pool.get("fallback", "minecraft:empty")
        if is_spider(fallback) or fallback in processor_lists and False:
            fallback = "minecraft:empty"
        new_pool["fallback"] = fallback
        elements = []
        capped_weight = 0
        for element in pool.get("elements", []):
            el = dict(element.get("element", {}))
            loc = fix_template_location(el.get("location"))
            proc = el.get("processors", "minecraft:empty")
            if is_spider(loc) or is_spider(proc):
                continue
            if (loc, proc) not in variants:
                raise ValueError("no baked variant for %r %r" % (loc, proc))
            if "max_count" in el:
                capped_weight += element.get("weight", 1)
            el["location"] = variants[(loc, proc)]
            el["processors"] = proc
            el["element_type"] = "minecraft:single_pool_element"
            el.pop("name", None)
            el.pop("max_count", None)
            new_element = dict(element)
            weight_override = ELEMENT_WEIGHT_OVERRIDES.get(pool_id, {}).get(loc)
            if weight_override:
                new_element["weight"] = weight_override
            new_element["element"] = el
            elements.append(new_element)
        # yungsapi's max_count has no vanilla equivalent. Dilute capped pools
        # with empty elements so heavily reused connectors (tombstones, extra
        # rooms/stairs) do not multiply without bound.
        thin = MAX_COUNT_THINNING.get(pool_id)
        if thin and capped_weight:
            empty_weight = max(1, int(round(capped_weight * thin)))
            # vanilla caps element weights at 150; rescale the whole pool
            # while preserving the ratios when the diluted weight exceeds that
            peak = max(empty_weight, *(e.get("weight", 1) for e in elements))
            if peak > 150:
                factor = 150.0 / peak
                for e in elements:
                    e["weight"] = max(1, int(round(e.get("weight", 1) * factor)))
                empty_weight = 150
            elements.append({
                "weight": empty_weight,
                "element": {"element_type": "minecraft:empty_pool_element"},
            })
        if not elements:
            raise ValueError("pool ended up empty: " + pool_id)
        new_pool["elements"] = elements
        out_path = os.path.join(
            OUT, "data/betterdungeons/worldgen/template_pool",
            pool_id.split(":", 1)[1] + ".json")
        write_json(out_path, new_pool)
        written_pools.add(pool_id)

    # Write rewritten processor lists.
    for list_id, data in processor_lists.items():
        converted = convert_processors(data["processors"])
        out_path = os.path.join(
            OUT, "data/betterdungeons/worldgen/processor_list",
            list_id.split(":", 1)[1] + ".json")
        write_json(out_path, {"processors": converted})

    # Structures.
    for name in DUNGEON_STRUCTURES:
        data = load_json(os.path.join(STRUCTURE_SRC, name + ".json"))
        data["type"] = "minecraft:jigsaw"
        data.update(STRUCTURE_OVERRIDES.get(name, {}))
        data.pop("adapt_noise", None)
        data.setdefault("terrain_adaptation", "none")
        data.setdefault("use_expansion_hack", False)
        write_json(os.path.join(
            OUT, "data/betterdungeons/worldgen/structure", name + ".json"), data)

    # Structure sets.
    for path in glob.glob(SET_SRC + "/*.json"):
        name = os.path.basename(path)[:-5]
        if is_spider(name):
            continue
        write_json(os.path.join(
            OUT, "data/betterdungeons/worldgen/structure_set", name + ".json"),
            load_json(path))

    # Biome tags.
    biome_tag_dir = os.path.join(
        OUT, "data/betterdungeons/tags/worldgen/biome/has_structure")
    os.makedirs(biome_tag_dir, exist_ok=True)
    for path in glob.glob(os.path.join(SRC, "tags/worldgen/biome/has_structure/*.json")):
        name = os.path.basename(path)
        if is_spider(name):
            continue
        shutil.copy(path, os.path.join(biome_tag_dir, name))

    # Structure tag (strip spider).
    tag = load_json(os.path.join(SRC, "tags/worldgen/structure/better_dungeons.json"))
    tag["values"] = [v for v in tag["values"] if not is_spider(v)]
    write_json(os.path.join(
        OUT, "data/betterdungeons/tags/worldgen/structure/better_dungeons.json"), tag)

    # Custom block tags for location predicates.
    tags = {
        "air": ["minecraft:air", "minecraft:cave_air", "minecraft:void_air"],
        "air_or_liquid": [
            "minecraft:air", "minecraft:cave_air", "minecraft:void_air",
            "minecraft:water", "minecraft:lava", "minecraft:bubble_column",
        ],
        "liquids": ["minecraft:water", "minecraft:lava", "minecraft:bubble_column"],
    }
    for name, values in tags.items():
        write_json(os.path.join(OUT, "data/betterdungeons/tags/block", name + ".json"),
                   {"replace": False, "values": values})

    # Loot tables (strip spider).
    for path in glob.glob(os.path.join(SRC, "loot_table/**/*.json"), recursive=True):
        rel = os.path.relpath(path, os.path.join(SRC, "loot_table"))
        if is_spider(rel):
            continue
        dest = os.path.join(OUT, "data/betterdungeons/loot_table", rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy(path, dest)

    # Advancements (strip spider; patch all_dungeons).
    for path in glob.glob(os.path.join(SRC, "advancement/*.json")):
        name = os.path.basename(path)
        if is_spider(name):
            continue
        data = load_json(path)
        if name == "all_dungeons.json":
            for criterion in list(data["criteria"]):
                if "spider" in criterion:
                    del data["criteria"][criterion]
            data["requirements"] = [
                r for r in data["requirements"]
                if all("spider" not in c for c in r)
            ]
        write_json(os.path.join(OUT, "data/betterdungeons/advancement", name), data)

    # Disable vanilla monster rooms (the mod removes them via biome modifier).
    for name in ("monster_room", "monster_room_deep"):
        write_json(os.path.join(
            OUT, "data/minecraft/worldgen/placed_feature", name + ".json"), {
            "feature": "minecraft:monster_room",
            "placement": [
                {"type": "minecraft:count", "count": 0},
            ],
        })

    # Validation pass.
    validate(written_pools, variants, processor_lists)

    total_stats = {}
    for stats in bake_report.values():
        for k, v in stats.items():
            total_stats[k] = total_stats.get(k, 0) + v
    print("baked %d template variants for %d pool pairs" % (len(variants), len(pairs)))
    print("pool pairs:", len(pairs))
    print("bake totals:", total_stats)
    print("output:", OUT)


def validate(written_pools, variants, processor_lists):
    # All pool locations must exist.
    for pool_id in written_pools:
        path = os.path.join(OUT, "data/betterdungeons/worldgen/template_pool",
                            pool_id.split(":", 1)[1] + ".json")
        data = load_json(path)
        for element in data["elements"]:
            if element["element"].get("element_type") == \
                    "minecraft:empty_pool_element":
                continue
            loc = element["element"]["location"]
            proc = element["element"]["processors"]
            tmpl = os.path.join(OUT, "data/betterdungeons/structure",
                                loc.split(":", 1)[1] + ".nbt")
            if not os.path.exists(tmpl):
                raise FileNotFoundError("pool %s references missing template %s"
                                        % (pool_id, loc))
            if proc != "minecraft:empty":
                proc_path = os.path.join(
                    OUT, "data/betterdungeons/worldgen/processor_list",
                    proc.split(":", 1)[1] + ".json")
                if not os.path.exists(proc_path):
                    raise FileNotFoundError("missing processor list " + proc)

    # Every jigsaw pool reference in baked templates must exist.
    for key, loc in variants.items():
        path = os.path.join(OUT, "data/betterdungeons/structure",
                            loc.split(":", 1)[1] + ".nbt")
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
                raise FileNotFoundError("jigsaw references missing pool " + pool)

    # Structure start pools must exist.
    for name in DUNGEON_STRUCTURES:
        path = os.path.join(OUT, "data/betterdungeons/worldgen/structure", name + ".json")
        data = load_json(path)
        start = data["start_pool"]
        if start not in written_pools:
            raise FileNotFoundError("structure %s start_pool missing %s" % (name, start))


if __name__ == "__main__":
    build()
