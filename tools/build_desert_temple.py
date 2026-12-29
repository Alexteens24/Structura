#!/usr/bin/env python3
"""Build the Better Desert Temples portion of mydatapack.

Close 1:1 port of the mod's jigsaw data:
  * marker -> material randomizers baked into the templates (sandstone decay,
    acacia wood, stained glass, concrete, wool, TNT, candles, pottery sherds)
  * spawner processors baked with the mod's exact spawner settings
  * banner processors baked with the mod's full banner pattern definitions
  * armor stand / item frame entity processors baked with the mod's chance
    tables
  * dynamic pillar/leg extensions are (as elsewhere) replaced by static
    marker conversion
  * yungsapi elements -> vanilla, custom placement -> random_spread, vanilla
    desert pyramids disabled

The mod repo is expected at upstream/YUNGs-Better-Desert-Temples (override with
the DESERT_TEMPLES_SRC environment variable).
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
DT_REPO = os.environ.get(
    "DESERT_TEMPLES_SRC", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "upstream", "YUNGs-Better-Desert-Temples"))
SRC = os.path.join(
    DT_REPO, "Common/src/main/resources/data/betterdeserttemples")
OUT = os.path.join(ROOT, "mydatapack")
OUT_DATA = os.path.join(OUT, "data/betterdeserttemples")

STRUCT_SRC = os.path.join(SRC, "structure")
POOL_SRC = os.path.join(SRC, "worldgen/template_pool")
PROC_SRC = os.path.join(SRC, "worldgen/processor_list")
STRUCTURE_SRC = os.path.join(SRC, "worldgen/structure")
SET_SRC = os.path.join(SRC, "worldgen/structure_set")
LOOT_SRC = os.path.join(SRC, "loot_table")
ADV_SRC = os.path.join(SRC, "advancement")

STRUCTURE = "desert_temple"

# ---------------------------------------------------------------------------
# Mod tables
# ---------------------------------------------------------------------------

LIME_BANNERS = [
    ("minecraft:yellow_wall_banner", [
        ("stripe_bottom", "black"), ("straight_cross", "yellow"),
        ("skull", "yellow"), ("circle", "black"),
        ("stripe_top", "black"), ("curly_border", "black")]),
    ("minecraft:yellow_wall_banner", [
        ("stripe_bottom", "black"), ("straight_cross", "yellow"),
        ("skull", "black"), ("skull", "yellow"), ("circle", "black"),
        ("border", "yellow"), ("stripe_top", "black"),
        ("curly_border", "black")]),
    ("minecraft:black_wall_banner", [
        ("flower", "yellow"), ("rhombus", "black"),
        ("straight_cross", "yellow"), ("skull", "yellow"),
        ("circle", "black"), ("border", "black"),
        ("stripe_top", "black")]),
    ("minecraft:black_wall_banner", [
        ("flower", "yellow"), ("straight_cross", "yellow"),
        ("stripe_top", "black"), ("skull", "yellow"),
        ("circle", "black"), ("border", "black")]),
    ("minecraft:black_wall_banner", [
        ("stripe_top", "black"), ("triangle_top", "yellow"),
        ("curly_border", "black"), ("straight_cross", "yellow"),
        ("border", "black"), ("border", "black")]),
    ("minecraft:yellow_wall_banner", [
        ("bricks", "black"), ("half_horizontal_bottom", "yellow"),
        ("diagonal_up_right", "yellow"), ("rhombus", "yellow"),
        ("small_stripes", "yellow"), ("curly_border", "black"),
        ("triangles_top", "black"), ("square_top_left", "black"),
        ("stripe_bottom", "black"), ("mojang", "yellow")]),
    ("minecraft:yellow_wall_banner", [
        ("curly_border", "black"), ("stripe_top", "black"),
        ("circle", "black"), ("triangle_bottom", "black")]),
    ("minecraft:yellow_wall_banner", [
        ("triangle_bottom", "blue"), ("curly_border", "blue"),
        ("stripe_top", "blue"), ("circle", "blue")]),
    ("minecraft:black_wall_banner", [
        ("rhombus", "yellow"), ("flower", "black")]),
]
RED_BANNERS = LIME_BANNERS + [
    ("minecraft:yellow_wall_banner", [
        ("bricks", "white"), ("bricks", "yellow"),
        ("diagonal_left", "light_blue"),
        ("diagonal_right", "light_blue"),
        ("square_top_right", "yellow")]),
    ("minecraft:yellow_wall_banner", [
        ("half_horizontal", "yellow"), ("square_top_left", "light_blue"),
        ("curly_border", "light_blue"), ("mojang", "yellow"),
        ("triangles_top", "light_blue"),
        ("half_horizontal_bottom", "orange")]),
]

# YAPI ItemRandomizer tables: (default, [(item, probability)])
ARMORY = ("minecraft:air", [
    ("minecraft:chainmail_%s", 0.3), ("minecraft:golden_%s", 0.2)])
WARDROBE = ("minecraft:air", [
    ("minecraft:chainmail_%s", 0.2), ("minecraft:leather_%s", 0.4)])
ARMOR_SLOTS = [
    ("head", "helmet"), ("chest", "chestplate"),
    ("legs", "leggings"), ("feet", "boots"),
]
ITEM_FRAME_ARMOURY = ("minecraft:air", [
    ("minecraft:stone_sword", 0.05), ("minecraft:golden_sword", 0.1),
    ("minecraft:stone_axe", 0.05), ("minecraft:golden_axe", 0.1),
    ("minecraft:shield", 0.1), ("minecraft:bow", 0.1),
    ("minecraft:arrow", 0.05), ("minecraft:name_tag", 0.05)])
ITEM_FRAME_STORAGE = ("minecraft:air", [
    ("minecraft:bread", 0.2), ("minecraft:potato", 0.2),
    ("minecraft:honey_bottle", 0.1), ("minecraft:cookie", 0.1),
    ("minecraft:cake", 0.1), ("minecraft:slime_ball", 0.05),
    ("minecraft:beetroot_seeds", 0.025), ("minecraft:wheat_seeds", 0.025),
    ("minecraft:melon_seeds", 0.025), ("minecraft:pumpkin_seeds", 0.025),
    ("minecraft:rabbit_foot", 0.01)])

CANDLE_BLOCKS = [
    "minecraft:candle", "minecraft:white_candle", "minecraft:gray_candle",
    "minecraft:light_gray_candle", "minecraft:brown_candle",
    "minecraft:orange_candle",
]
SHERDS = [
    ("minecraft:archer_pottery_sherd", 0.05),
    ("minecraft:miner_pottery_sherd", 0.05),
    ("minecraft:prize_pottery_sherd", 0.05),
    ("minecraft:skull_pottery_sherd", 0.05),
]
SHERD_DEFAULT = "minecraft:brick"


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


def pick(rng, default, entries):
    """YAPI randomizer (banded) selection."""
    target = rng.random()
    bottom = 0.0
    for value, probability in entries:
        if bottom <= target < bottom + probability:
            return value
        bottom += probability
    return default


def banner_nbt(base, patterns, facing):
    pattern_list = []
    for pattern, color in patterns:
        pattern_list.append(comp({
            "pattern": s("minecraft:" + pattern),
            "color": s(color),
        }))
    return {
        "patterns": lst(nbt.TAG_COMPOUND, pattern_list),
        "id": s("minecraft:banner"),
    }


def spawner_nbt(mob, max_nearby=6, required_range=16, hand_items=None):
    entity = {"id": s(mob)}
    if hand_items:
        entity["HandItems"] = lst(nbt.TAG_COMPOUND, hand_items)
    spawn_data = comp({"entity": comp(entity)})
    return {
        "id": s("minecraft:mob_spawner"),
        "Delay": sh(20),
        "MinSpawnDelay": sh(200),
        "MaxSpawnDelay": sh(800),
        "SpawnCount": sh(4),
        "MaxNearbyEntities": sh(max_nearby),
        "RequiredPlayerRange": sh(required_range),
        "SpawnRange": sh(4),
        "SpawnData": spawn_data,
        "SpawnPotentials": lst(nbt.TAG_COMPOUND, []),
    }


def item_stack(item_id):
    return comp({"id": s(item_id), "count": i(1)})


# ---------------------------------------------------------------------------
# Baking
# ---------------------------------------------------------------------------

class TemplateBaker:
    def __init__(self, rel_path, list_key):
        self.rel_path = rel_path
        self.list_key = list_key
        self.rng = random.Random(
            "betterdeserttemples|" + rel_path + "|" + list_key)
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

    def set_nbt(self, bv, nbt_dict):
        if nbt_dict is None:
            bv.pop("nbt", None)
        else:
            bv["nbt"] = comp(nbt_dict)

    def process(self, bv):
        entry = self.palette[bv["state"].value]
        name = entry_name(entry)
        props = entry_props(entry)
        rng = self.rng

        if name == "minecraft:polished_diorite":
            out = pick(rng, "minecraft:sandstone", [("minecraft:cut_sandstone", 0.6)])
            self.set_state(bv, out)
            return
        if name == "minecraft:diorite":
            out = pick(rng, "minecraft:sandstone", [
                ("minecraft:cut_sandstone", 0.25),
                ("minecraft:sandstone_slab", 0.25),
                ("minecraft:sand", 0.25)])
            self.set_state(bv, out)
            return
        if name == "minecraft:acacia_wood":
            out = pick(rng, "minecraft:sandstone", [
                ("minecraft:sandstone_slab[bottom]", 0.1),
                ("minecraft:sandstone_slab[top]", 0.1),
                ("minecraft:sandstone_stairs[north]", 0.025),
                ("minecraft:sandstone_stairs[east]", 0.025),
                ("minecraft:sandstone_stairs[south]", 0.025),
                ("minecraft:sandstone_stairs[west]", 0.025)])
            if out.endswith("[bottom]"):
                self.set_state(bv, "minecraft:sandstone_slab", {"type": "bottom"})
            elif out.endswith("[top]"):
                self.set_state(bv, "minecraft:sandstone_slab", {"type": "top"})
            elif out.startswith("minecraft:sandstone_stairs"):
                facing = out.split("[")[1][:-1]
                self.set_state(bv, "minecraft:sandstone_stairs", {
                    "facing": facing, "half": "top", "shape": "straight"})
            else:
                self.set_state(bv, out)
            return
        if name == "minecraft:end_stone_brick_wall":
            self.set_state(bv, "minecraft:sandstone_wall", props)
            return
        if name == "minecraft:blue_concrete":
            self.set_state(bv, "minecraft:blue_terracotta")
            return
        if name == "minecraft:yellow_concrete":
            self.set_state(bv, "minecraft:yellow_terracotta")
            return
        if name == "minecraft:red_wool":
            self.set_state(bv, "minecraft:tnt")
            return
        if name == "minecraft:white_stained_glass":
            out = pick(rng, "minecraft:air", [("minecraft:cobweb", 0.4)])
            self.set_state(bv, out)
            return
        if name == "minecraft:yellow_stained_glass":
            # dynamic leg extension skipped
            self.set_state(bv, "minecraft:sandstone")
            return
        if name == "minecraft:red_stained_glass":
            roll = rng.random()
            if roll < 0.3:
                self.set_state(bv, "minecraft:sand")
            elif roll < 0.75:
                self.set_state(bv, "minecraft:sandstone")
            else:
                self.set_state(bv, "minecraft:sandstone_stairs", {
                    "facing": rng.choice(["north", "south", "east", "west"]),
                    "half": "top", "shape": "straight"})
            return
        if name == "minecraft:orange_stained_glass":
            roll = rng.random()
            if roll < 0.01:
                self.set_state(bv, "minecraft:suspicious_sand")
                self.set_nbt(bv, {
                    "LootTable": s("minecraft:archaeology/desert_pyramid"),
                })
            elif roll < 0.1:
                self.set_state(bv, "minecraft:sand")
            elif roll < 0.2:
                self.set_state(bv, "minecraft:sandstone")
            elif roll < 0.45:
                self.set_state(bv, "minecraft:sandstone_stairs", {
                    "facing": rng.choice(["north", "south", "east", "west"]),
                    "half": "top", "shape": "straight"})
            else:
                self.set_state(bv, "minecraft:cut_sandstone")
            return
        if name == "minecraft:sponge" or name == "minecraft:wet_sponge" \
                or name == "minecraft:candle":
            if rng.random() < 0.8:
                count = 1
                r = rng.random()
                if r < 0.1:
                    count = 2
                elif r < 0.15:
                    count = 3
                elif r < 0.2:
                    count = 4
                lit = "true" if rng.random() < 0.4 else "false"
                candle = rng.choice(CANDLE_BLOCKS)
                self.set_state(bv, candle, {
                    "candles": str(count), "lit": lit, "waterlogged": "false"})
            else:
                self.set_state(bv, "minecraft:air", drop_nbt=True)
            return
        if name == "minecraft:bone_block":
            self.set_nbt(bv, spawner_nbt(
                "minecraft:skeleton", required_range=32, hand_items=[]))
            self.set_state(bv, "minecraft:spawner")
            return
        if name == "minecraft:gravel":
            self.set_nbt(bv, spawner_nbt(
                "minecraft:husk", max_nearby=8, required_range=24))
            self.set_state(bv, "minecraft:spawner")
            return
        if name == "minecraft:infested_cracked_stone_bricks":
            self.set_nbt(bv, spawner_nbt(
                "minecraft:silverfish", required_range=24))
            self.set_state(bv, "minecraft:spawner")
            return
        if name == "minecraft:yellow_wool":
            self.set_nbt(bv, spawner_nbt(
                "minecraft:husk", max_nearby=8, required_range=24,
                hand_items=[item_stack("minecraft:golden_sword"),
                            item_stack("minecraft:shield")]))
            self.set_state(bv, "minecraft:spawner")
            return
        if name == "minecraft:torch" or name == "minecraft:wall_torch":
            if rng.random() > 0.05:
                self.set_state(bv, "minecraft:air", drop_nbt=True)
            return
        if name == "minecraft:campfire":
            if rng.random() > 0.25:
                new_props = dict(props)
                new_props["lit"] = "false"
                self.set_state(bv, "minecraft:campfire", new_props)
            return
        if name == "minecraft:purpur_pillar":
            self.set_state(bv, "minecraft:sandstone_wall", {
                "east": "none", "north": "none", "south": "none",
                "up": "true", "waterlogged": "false", "west": "none"})
            return
        if name == "minecraft:quartz_pillar":
            self.set_state(bv, "minecraft:sandstone")
            return
        if name == "minecraft:decorated_pot":
            sherds = []
            for _ in range(4):
                sherds.append(s(pick(rng, SHERD_DEFAULT, SHERDS)))
            self.set_nbt(bv, {"sherds": lst(nbt.TAG_STRING, sherds)})
            self.set_state(bv, "minecraft:decorated_pot")
            return
        if name == "minecraft:lime_wall_banner":
            if rng.random() > 0.1:
                self.set_state(bv, "minecraft:air", drop_nbt=True)
                return
            banner = LIME_BANNERS[rng.randrange(len(LIME_BANNERS))]
            self.apply_banner(bv, banner, props)
            return
        if name == "minecraft:red_wall_banner":
            banner = RED_BANNERS[rng.randrange(len(RED_BANNERS))]
            self.apply_banner(bv, banner, props)
            return

    def apply_banner(self, bv, banner, props):
        base, patterns = banner
        facing = props.get("facing", "north")
        self.set_state(bv, base, {"facing": facing})
        self.set_nbt(bv, banner_nbt(base, patterns, facing))

    def bake_entities(self):
        entities = self.d.get("entities")
        if entities is None:
            return
        kept = []
        for entity in entities.value:
            ev = entity.value
            nbt_tag = ev.get("nbt")
            if nbt_tag is None:
                kept.append(entity)
                continue
            root = nbt_tag.value
            attributes = root.get("attributes")
            if attributes is not None:
                attributes.value = [
                    a for a in attributes.value
                    if (nbt.get(a.value, "id") or "").startswith("minecraft:")
                ]
            entity_id = nbt.get(root, "id")
            if entity_id == "minecraft:armor_stand":
                self.process_armor_stand(root)
            elif entity_id == "minecraft:item_frame":
                if not self.process_item_frame(root):
                    continue
            kept.append(entity)
        self.d["entities"] = lst(nbt.TAG_COMPOUND, kept)

    def process_armor_stand(self, root):
        equipment = root.get("equipment")
        head = None
        if equipment is not None:
            head_tag = equipment.value.get("head")
            if head_tag is not None:
                head = nbt.get(head_tag.value, "id")
        is_armory = head == "minecraft:iron_helmet"
        table = ARMORY if is_armory else WARDROBE
        if equipment is None:
            equipment = comp({})
            root["equipment"] = equipment
        for slot, suffix in ARMOR_SLOTS:
            default, entries = table
            entries = [(name % suffix, prob) for name, prob in entries]
            item_id = pick(self.rng, default, entries)
            if item_id == "minecraft:air":
                continue
            equipment.value[slot] = item_stack(item_id)

    def process_item_frame(self, root):
        item = root.get("Item")
        marker = nbt.get(item.value, "id") if item is not None else None
        if marker == "minecraft:iron_sword":
            table = ITEM_FRAME_ARMOURY
        elif marker == "minecraft:bread":
            table = ITEM_FRAME_STORAGE
        else:
            return True
        item_id = pick(self.rng, table[0], table[1])
        if item_id == "minecraft:air":
            return False
        if item is None:
            item = comp({})
            root["Item"] = item
        item.value["id"] = s(item_id)
        item.value["count"] = i(1)
        root["ItemRotation"] = byte(self.rng.randrange(8))
        return True

    def bake(self):
        for btag in self.blocks:
            self.process(btag.value)
        self.bake_entities()
        return self.root_name, self.tag


# ---------------------------------------------------------------------------
# Datapack generation
# ---------------------------------------------------------------------------

def collect_pools():
    pools = {}
    for path in glob.glob(POOL_SRC + "/**/*.json", recursive=True):
        rel = os.path.relpath(path, POOL_SRC)[:-5]
        pools["betterdeserttemples:" + rel] = load_json(path)
    return pools


def bake_variants(pools):
    pairs = set()
    for pool in pools.values():
        for element in pool.get("elements", []):
            el = element["element"]
            loc = el["location"]
            proc = el.get("processors", "minecraft:empty")
            key = "empty" if proc == "minecraft:empty" else proc.split(":", 1)[1]
            if key != "empty" and key not in ("main", "main_waterlog"):
                raise ValueError("unknown processor list " + proc)
            pairs.add((loc, key))

    variants = {}
    for loc, key in sorted(pairs):
        rel = loc.split(":", 1)[1]
        src_path = os.path.join(STRUCT_SRC, rel + ".nbt")
        if not os.path.exists(src_path):
            raise FileNotFoundError("missing template " + loc)
        baker = TemplateBaker(rel, key)
        root_name, tag = baker.bake()
        out_path = os.path.join(
            OUT_DATA, "structure/baked", rel + "__" + key + ".nbt")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        nbt.save(out_path, tag, root_name)
        variants[(loc, key)] = "betterdeserttemples:baked/" + rel + "__" + key
    return variants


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
            key = "empty" if proc == "minecraft:empty" else proc.split(":", 1)[1]
            if (loc, key) not in variants:
                raise ValueError("no baked variant for %r %r" % (loc, key))
            el["location"] = variants[(loc, key)]
            el["processors"] = "minecraft:empty"
            el["element_type"] = "minecraft:single_pool_element"
            el.pop("name", None)
            el.pop("max_count", None)
            new_element = dict(element)
            new_element["element"] = el
            elements.append(new_element)
        if not elements:
            raise ValueError("pool ended up empty: " + pool_id)
        new_pool["elements"] = elements
        write_json(os.path.join(
            OUT_DATA, "worldgen/template_pool",
            pool_id.split(":", 1)[1] + ".json"), new_pool)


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
    data = load_json(os.path.join(SET_SRC, "desert_temples.json"))
    placement = data["placement"]
    new_placement = {
        "type": "minecraft:random_spread",
        "salt": placement["salt"],
        "spacing": placement["spacing"],
        "separation": placement["separation"],
    }
    if "exclusion_zone" in placement:
        new_placement["exclusion_zone"] = placement["exclusion_zone"]
    write_json(os.path.join(
        OUT_DATA, "worldgen/structure_set/desert_temples.json"), {
        "structures": data["structures"],
        "placement": new_placement,
    })


def copy_files(src_dir, dest_dir, pattern="**/*.json"):
    for path in glob.glob(os.path.join(src_dir, pattern), recursive=True):
        rel = os.path.relpath(path, src_dir)
        dest = os.path.join(dest_dir, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy(path, dest)


# 26.2 namespaced the entity predicate fields; the mod is written for 26.1.2
ENTITY_PREDICATE_KEYS = {
    "type": "minecraft:entity_type",
    "location": "minecraft:location",
    "stepping_on": "minecraft:stepping_on",
    "movement_affected_by": "minecraft:movement_affected_by",
    "distance": "minecraft:distance",
    "movement": "minecraft:movement",
    "effects": "minecraft:effects",
    "nbt": "minecraft:nbt",
    "flags": "minecraft:flags",
    "equipment": "minecraft:equipment",
    "type_specific": "minecraft:type_specific",
    "slots": "minecraft:slots",
    "components": "minecraft:components",
}


def convert_predicates(node):
    if isinstance(node, dict):
        if node.get("condition") == "minecraft:entity_properties" \
                and isinstance(node.get("predicate"), dict):
            predicate = node["predicate"]
            node["predicate"] = {
                ENTITY_PREDICATE_KEYS.get(k, k): v
                for k, v in predicate.items()
            }
        for value in node.values():
            convert_predicates(value)
    elif isinstance(node, list):
        for item in node:
            convert_predicates(item)


def copy_advancements():
    for path in glob.glob(os.path.join(ADV_SRC, "**/*.json"), recursive=True):
        rel = os.path.relpath(path, ADV_SRC)
        data = load_json(path)
        convert_predicates(data)
        write_json(os.path.join(OUT_DATA, "advancement", rel), data)


def write_tags():
    for path in glob.glob(os.path.join(
            SRC, "tags/worldgen/biome/has_structure/*.json")):
        dest = os.path.join(OUT_DATA, "tags/worldgen/biome/has_structure",
                            os.path.basename(path))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy(path, dest)

    dest = os.path.join(OUT_DATA, "tags/worldgen/structure",
                        "better_desert_temples.json")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy(os.path.join(
        SRC, "tags/worldgen/structure/better_desert_temples.json"), dest)

    # Disable vanilla desert pyramids (the mod removes them via mixin).
    write_json(os.path.join(
        OUT, "data/minecraft/tags/worldgen/biome/has_structure/desert_pyramid.json"), {
        "replace": True,
        "values": [],
    })


def validate():
    template_names = set()
    for path in glob.glob(os.path.join(
            OUT_DATA, "structure/baked/**/*.nbt"), recursive=True):
        rel = os.path.relpath(path, os.path.join(OUT_DATA, "structure"))
        template_names.add(rel[:-4])

    pools = set()
    for path in glob.glob(os.path.join(
            OUT_DATA, "worldgen/template_pool/**/*.json"), recursive=True):
        rel = os.path.relpath(path, os.path.join(
            OUT_DATA, "worldgen/template_pool"))
        pools.add("betterdeserttemples:" + rel[:-5])
        data = load_json(path)
        for element in data["elements"]:
            el = element["element"]
            if el["location"].split(":", 1)[1] not in template_names:
                raise FileNotFoundError("pool %s references missing template %s"
                                        % (path, el["location"]))

    structure = load_json(os.path.join(
        OUT_DATA, "worldgen/structure", STRUCTURE + ".json"))
    if structure["start_pool"] not in pools:
        raise FileNotFoundError("structure start_pool missing "
                                + structure["start_pool"])


def build():
    if not os.path.isdir(SRC):
        raise FileNotFoundError(
            "Better Desert Temples sources not found at %s. Clone "
            "https://github.com/YUNG-GANG/YUNGs-Better-Desert-Temples there or "
            "set DESERT_TEMPLES_SRC to its "
            "Common/src/main/resources/data/betterdeserttemples" % SRC)

    shutil.rmtree(OUT_DATA, ignore_errors=True)
    disable_path = os.path.join(
        OUT, "data/minecraft/tags/worldgen/biome/has_structure/desert_pyramid.json")
    if os.path.exists(disable_path):
        os.remove(disable_path)

    pools = collect_pools()
    variants = bake_variants(pools)
    write_pools(pools, variants)
    write_structure()
    write_structure_set()
    copy_files(LOOT_SRC, os.path.join(OUT_DATA, "loot_table"))
    copy_advancements()
    write_tags()
    validate()

    print("baked %d desert temple template variants" % len(variants))
    print("output:", OUT)


if __name__ == "__main__":
    build()
