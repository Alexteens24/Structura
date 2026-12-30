"""Build the Strongholds, Fortresses, Bridges and End Island ports."""
import json
from pathlib import Path
import shutil

import nbt
from structure_overrides import write_json

UPSTREAM = Path(__file__).resolve().parents[1] / "upstream"
PROJECTS = {
    "betterstrongholds": "Better-Strongholds",
    "betterfortresses": "Better-Fortresses",
    "yungsbridges": "Bridges",
    "betterendisland": "Better-End-Island",
}


def read(path):
    return json.loads(path.read_bytes())


def position(piece):
    return tuple(axis.value for axis in piece.value["pos"].value)


def move(record, key, offset):
    for axis, delta in zip(record.value[key].value, offset):
        axis.value += delta


def join_portal(source, output):
    """Join the portal room to the west middle doorway of the starting junction."""
    root, start = nbt.load(source / "structure/starts/junction_lg.nbt")
    _, portal = nbt.load(source / "structure/portal_rooms/portal_room.nbt")
    if start.value["DataVersion"].value != portal.value["DataVersion"].value:
        raise ValueError("The stronghold templates must use the same DataVersion")
    left = (0, 5, 4)
    right = (25, 0, 0)
    palette = start.value["palette"].value
    portal_palette = portal.value["palette"].value
    portal_blocks = portal.value["blocks"].value
    blocks = start.value["blocks"].value
    for piece in blocks:
        move(piece, "pos", right)
    for piece in portal_blocks:
        move(piece, "pos", left)
        piece.value["state"].value += len(palette)
    palette.extend(portal_palette)
    blocks.extend(portal_blocks)
    air = len(palette)
    palette.append(nbt.Tag(nbt.TAG_COMPOUND, {"Name": nbt.Tag(nbt.TAG_STRING, "minecraft:air")}))
    opening = {(x, y, z) for x in (24, 25) for y in range(9, 12) for z in range(13, 16)}
    blocks[:] = [piece for piece in blocks if position(piece) not in opening]
    for coords in sorted(opening):
        blocks.append(nbt.Tag(nbt.TAG_COMPOUND, {
            "pos": nbt.Tag(nbt.TAG_LIST, [nbt.Tag(nbt.TAG_INT, x) for x in coords]),
            "state": nbt.Tag(nbt.TAG_INT, air),
        }))
    for template, shift in ((start, right), (portal, left)):
        for entity in template.value["entities"].value:
            move(entity, "pos", shift)
            move(entity, "blockPos", shift)
    start.value["entities"].value.extend(portal.value["entities"].value)
    start.value["size"].value[0].value += right[0]
    output.parent.mkdir(parents=True, exist_ok=True)
    nbt.save(output, start, root)


def convert_element(element, ns, dest):
    if element.get("condition", {}).get("modid"):
        return None
    location = element.get("location", "")
    if location.startswith(ns + ":"):
        relative = location.split(":", 1)[1]
        if not (dest / "structure" / (relative + ".nbt")).is_file():
            return None
    fields = {"element_type", "location", "processors", "projection", "elements", "feature", "liquid_settings"}
    obj = {key: value for key, value in element.items() if key in fields}
    if obj["element_type"] == "yungsapi:yung_single_element":
        obj["element_type"] = "minecraft:single_pool_element"
    if "elements" in obj:
        obj["elements"] = [child for item in obj["elements"]
                           if (child := convert_element(item, ns, dest)) is not None]
    return obj


def replace_block(before, after):
    return {"input_predicate": {"predicate_type": "minecraft:block_match", "block": f"minecraft:{before}"},
            "location_predicate": {"predicate_type": "minecraft:always_true"},
            "output_state": {"Name": f"minecraft:{after}"}}


FORTRESS_STAIRS = {
    "minecraft:purpur_stairs": "minecraft:nether_brick_stairs",
    "minecraft:prismarine_stairs": "minecraft:nether_brick_stairs",
    "minecraft:prismarine_brick_stairs": "minecraft:red_nether_brick_stairs",
    "minecraft:red_sandstone_stairs": "minecraft:red_nether_brick_stairs",
    "minecraft:stone_brick_stairs": "minecraft:nether_brick_stairs",
}


def convert_fortress_markers(dest):
    """Bake the visible stair markers with their original facing and half."""
    for path in sorted((dest / "structure").rglob("*.nbt")):
        name, template = nbt.load(path)
        changed = False
        for state in template.value["palette"].value:
            material = state.value["Name"]
            if material.value in FORTRESS_STAIRS:
                material.value = FORTRESS_STAIRS[material.value]
                changed = True
        if changed:
            nbt.save(path, template, name)


def close_missing_stronghold_pool(dest):
    """The upstream spiral stairs terminator names a pool it does not ship."""
    path = dest / "structure/terminators/spiral_stairs_terminator.nbt"
    name, template = nbt.load(path)
    for piece in template.value["blocks"].value:
        data = nbt.get(piece.value, "nbt", {})
        if nbt.get(data, "pool") == "betterstrongholds:spiral_stairs":
            data["pool"].value = "minecraft:empty"
    nbt.save(path, template, name)


def port_jigsaw(source, dest, ns, kind):
    for part in ("structure", "loot_table", "tags/worldgen/biome", "tags/worldgen/structure"):
        if (source / part).is_dir():
            shutil.copytree(source / part, dest / part, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("mod_integration"))

    for path in sorted((source / "worldgen/template_pool").rglob("*.json")):
        obj = read(path)
        elements = []
        for weighted in obj["elements"]:
            element = convert_element(weighted["element"], ns, dest)
            if element is None or element.get("location") == "betterstrongholds:portal_rooms/portal_room":
                continue
            if element.get("location") == "betterstrongholds:starts/junction_lg":
                element["location"] = "betterstrongholds:baked/junction_with_portal"
            elements.append({"weight": weighted["weight"], "element": element})
        write_json(dest / path.relative_to(source), {"fallback": obj["fallback"], "elements": elements})

    if kind == "fortress":
        convert_fortress_markers(dest)
    else:
        close_missing_stronghold_pool(dest)

    for path in sorted((source / "worldgen/processor_list").rglob("*.json")):
        processors = [p for p in read(path)["processors"] if p["processor_type"].startswith("minecraft:")]
        if kind == "stronghold":
            processors.append({"processor_type": "minecraft:rule", "rules": [
                replace_block("purpur_block", "stone_bricks"),
                replace_block("nether_gold_ore", "stone_bricks"),
            ]})
        write_json(dest / path.relative_to(source), {"processors": processors})

    path = Path(f"worldgen/structure/{kind}.json")
    obj = read(source / path)
    for field in ("enhanced_terrain_adaptation", "max_y"):
        obj.pop(field, None)
    obj.update(type="minecraft:jigsaw", terrain_adaptation="none",
               use_expansion_hack=False, size=min(obj["size"], 20))
    if kind == "stronghold":
        obj.update(step="surface_structures", terrain_adaptation="bury")
        join_portal(source, dest / "structure/baked/junction_with_portal.nbt")
    write_json(dest / path, obj)

    path = Path(f"worldgen/structure_set/{kind}.json")
    obj = read(source / path)
    if kind == "stronghold":
        obj["placement"] = {"type": "minecraft:concentric_rings", "count": 128, "distance": 32,
                            "preferred_biomes": "#minecraft:stronghold_biased_to", "salt": 0, "spread": 3}
    else:
        placement = obj["placement"]
        placement["type"] = "minecraft:random_spread"
        placement.pop("enhanced_exclusion_zone", None)
        placement["exclusion_zone"] = {"other_set": "minecraft:nether_complexes", "chunk_count": 10}
    write_json(dest / path, obj)


def single_piece(dest, ns, name, templates, biomes, salt, spacing):
    pool = f"{ns}:{name}"
    write_json(dest / f"worldgen/template_pool/{name}.json", {
        "fallback": "minecraft:empty", "elements": [
            {"weight": weight, "element": {"element_type": "minecraft:single_pool_element",
             "location": f"{ns}:baked/{template}", "processors": "minecraft:empty", "projection": "rigid"}}
            for template, weight in templates],
    })
    write_json(dest / f"worldgen/structure/{name}.json", {
        "type": "minecraft:jigsaw", "biomes": biomes, "step": "surface_structures",
        "start_pool": pool, "size": 0, "start_height": {"absolute": -1},
        "project_start_to_heightmap": "WORLD_SURFACE_WG", "max_distance_from_center": 32,
        "use_expansion_hack": False, "spawn_overrides": {}, "terrain_adaptation": "none",
    })
    write_json(dest / f"worldgen/structure_set/{name}.json", {
        "structures": [{"structure": pool, "weight": 1}],
        "placement": {"type": "minecraft:random_spread", "salt": salt,
                      "spacing": spacing, "separation": spacing // 3},
    })


# Use a solid vanilla variant for each optional upstream bridge marker.
BRIDGE_MATERIALS = {
    "purpur_stairs": "stone_brick_stairs",
    "purpur_slab": "stone_brick_slab",
    "end_stone_brick_slab": "polished_andesite_slab",
    "end_stone_brick_wall": "stone_brick_wall",
    "end_stone_bricks": "polished_andesite",
    "dark_prismarine_slab": "cobblestone_slab",
    "dark_prismarine_stairs": "cobblestone_stairs",
    "dark_prismarine": "cobblestone",
    "prismarine_brick_slab": "smooth_stone_slab",
    "warped_slab": "cobblestone_slab",
    "warped_stairs": "cobblestone_stairs",
    "crimson_slab": "oak_slab",
    "crimson_stairs": "oak_stairs",
    "brown_stained_glass": "mossy_stone_bricks",
    "blue_stained_glass": "chiseled_stone_bricks",
    "red_stained_glass": "cobblestone",
    "lime_stained_glass": "oak_log",
}


def bake_static(source, dest, remove=(), materials=None):
    name, template = nbt.load(source)
    palette = template.value["palette"].value
    blocks = template.value["blocks"].value
    blocks[:] = [piece for piece in blocks
                 if palette[piece.value["state"].value].value["Name"].value not in remove]
    if materials:
        for state in palette:
            material = state.value["Name"]
            replacement = materials.get(material.value.removeprefix("minecraft:"))
            if replacement:
                material.value = f"minecraft:{replacement}"
    offset = [0, 0, 0]
    for i in (0, 2):
        axis = template.value["size"].value[i]
        pad = (-axis.value) % 16
        axis.value += pad
        offset[i] = pad // 2
    for piece in blocks:
        move(piece, "pos", offset)
    for entity in template.value["entities"].value:
        move(entity, "pos", offset)
        move(entity, "blockPos", offset)
    dest.parent.mkdir(parents=True, exist_ok=True)
    nbt.save(dest, template, name)


def advancement(source, data, path):
    relative = Path("minecraft/advancement") / path
    obj = read(source.parent / relative)
    for criterion in obj["criteria"].values():
        predicate = criterion["conditions"]["player"][0]["predicate"]
        predicate["minecraft:location"] = predicate.pop("location")
    write_json(data / relative, obj)


def build(out):
    data = Path(out) / "data"
    for ns, project in PROJECTS.items():
        source = UPSTREAM / f"YUNGs-{project}" / "Common/src/main/resources/data" / ns
        dest = data / ns
        if ns == "betterstrongholds":
            port_jigsaw(source, dest, ns, "stronghold")
            advancement(source, data, "story/follow_ender_eye.json")
            write_json(data / "minecraft/tags/worldgen/structure/eye_of_ender_located.json",
                       {"replace": True, "values": [f"{ns}:stronghold"]})
        elif ns == "betterfortresses":
            port_jigsaw(source, dest, ns, "fortress")
            advancement(source, data, "nether/find_fortress.json")
        elif ns == "yungsbridges":
            templates = []
            for template in sorted((source / "structure/bridge").rglob("*.nbt")):
                relative = template.relative_to(source / "structure")
                bake_static(template, dest / "structure/baked" / relative, materials=BRIDGE_MATERIALS)
                templates.append((relative.with_suffix("").as_posix(), 1))
            single_piece(dest, ns, "bridge", templates, "#minecraft:is_river", 77486219, 13)
        else:
            templates = [("tower_broken", 1), ("tower_bottom_open", 3)]
            for template, _ in templates:
                bake_static(source / f"structure/{template}.nbt", dest / f"structure/baked/{template}.nbt",
                            ("minecraft:bedrock", "minecraft:end_portal", "minecraft:end_gateway",
                             "minecraft:dragon_egg"))
            single_piece(dest, ns, "end_ruins", templates,
                         "#betterendisland:has_structure/end_ruins", 38367629, 24)
            write_json(dest / "tags/worldgen/biome/has_structure/end_ruins.json",
                       {"values": ["minecraft:end_highlands", "minecraft:end_midlands"]})
