import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import nbt

BD_REPO = os.environ.get(
    "BETTERDUNGEONS_SRC", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "upstream", "YUNGs-Better-Dungeons"))
DATA = os.path.join(BD_REPO, "Common/src/main/resources/data/betterdungeons")
STRUCT = os.path.join(DATA, "structure")
POOLS = os.path.join(DATA, "worldgen/template_pool")
PROCS = os.path.join(DATA, "worldgen/processor_list")

MARKERS = {
    "minecraft:yellow_stained_glass",
    "minecraft:orange_stained_glass",
    "minecraft:magenta_stained_glass",
    "minecraft:brown_stained_glass",
    "minecraft:cyan_stained_glass",
    "minecraft:blue_stained_glass",
    "minecraft:black_stained_glass",
    "minecraft:sea_pickle",
    "minecraft:prismarine_brick_slab",
    "minecraft:warped_stairs",
    "minecraft:brick_stairs",
    "minecraft:orange_terracotta",
    "minecraft:orange_wool",
    "minecraft:purpur_slab",
    "minecraft:red_wall_banner",
    "minecraft:gray_wall_banner",
}


def block_name(entry):
    tag = entry.get("Name")
    return tag.value if tag is not None else None


def load_template(path):
    _, tag = nbt.load(path)
    d = tag.value
    if "palette" in d:
        palette = [p.value for p in d["palette"].value]
    else:
        palettes = d["palettes"].value
        palette = [p.value for p in palettes[0].value]
    names = [block_name(p) for p in palette]
    blocks = d["blocks"].value
    counts = {}
    nbt_blocks = []
    for b in blocks:
        bv = b.value
        state = bv["state"].value
        name = names[state]
        counts[name] = counts.get(name, 0) + 1
        if "nbt" in bv:
            nbt_blocks.append((name, bv.get("pos").value))
    return {
        "size": d["size"].value,
        "data_version": d.get("DataVersion").value if "DataVersion" in d else None,
        "block_count": len(blocks),
        "counts": counts,
        "nbt_blocks": nbt_blocks,
    }


def main():
    # pools -> (template location, processor) pairs
    pairs = {}
    loc_lists = {}
    elem_types = {}
    for f in glob.glob(POOLS + "/**/*.json", recursive=True):
        d = json.load(open(f))
        for e in d.get("elements", []):
            el = e.get("element", {})
            et = el.get("element_type")
            elem_types[et] = elem_types.get(et, 0) + 1
            loc = el.get("location")
            proc = el.get("processors")
            if loc and proc:
                pairs.setdefault(loc, set()).add(proc)
    shared = {k: v for k, v in pairs.items() if len(v) > 1}

    print("element types:", elem_types)
    print("shared templates:", len(shared))
    for loc, ps in sorted(shared.items()):
        print("  ", loc, "->", sorted(p.replace("betterdungeons:", "") for p in ps))

    # per processor list aggregation
    list_templates = {}
    for loc, ps in pairs.items():
        for p in ps:
            list_templates.setdefault(p, set()).add(loc)

    marker_totals = {}
    chest_like = {}
    for loc in sorted(set(pairs)):
        path = os.path.join(STRUCT, loc.split(":", 1)[1] + ".nbt")
        if not os.path.exists(path):
            print("MISSING TEMPLATE", loc)
            continue
        info = load_template(path)
        for name, c in info["counts"].items():
            if name in MARKERS:
                marker_totals[name] = marker_totals.get(name, 0) + c
            if name in ("minecraft:chest", "minecraft:trapped_chest", "minecraft:barrel"):
                chest_like[name] = chest_like.get(name, 0) + c
    print("marker totals across referenced templates:", marker_totals)
    print("chest-like totals:", chest_like)

    # per list markers and important counts
    for p in sorted(list_templates):
        print("=" * 20, p)
        totals = {}
        chests = 0
        spawners = 0
        banners = 0
        skulls = {}
        nbt_blocks = 0
        for loc in sorted(list_templates[p]):
            path = os.path.join(STRUCT, loc.split(":", 1)[1] + ".nbt")
            if not os.path.exists(path):
                continue
            info = load_template(path)
            nbt_blocks += len(info["nbt_blocks"])
            for name, c in info["counts"].items():
                if name in MARKERS:
                    totals[name] = totals.get(name, 0) + c
                if name in ("minecraft:chest", "minecraft:trapped_chest", "minecraft:barrel"):
                    chests += c
                if name == "minecraft:spawner":
                    spawners += c
                if name.endswith("_wall_banner") or name.endswith("_banner"):
                    banners += c
                if "skull" in name or "head" in name:
                    skulls[name] = skulls.get(name, 0) + c
        print(" templates:", len(list_templates[p]))
        print(" marker counts:", totals)
        print(" chests:", chests, "spawners:", spawners, "banners:", banners, "nbt blocks:", nbt_blocks)
        if skulls:
            print(" skulls:", skulls)

    # chest/banner counts per small dungeon shell and nether shell
    def summarize(loc_substr):
        print("----", loc_substr)
        for loc in sorted(pairs):
            if loc_substr in loc:
                path = os.path.join(STRUCT, loc.split(":", 1)[1] + ".nbt")
                info = load_template(path)
                c = info["counts"]
                interesting = {
                    "chest": c.get("minecraft:chest", 0),
                    "spawner": c.get("minecraft:spawner", 0),
                    "banner": c.get("minecraft:red_wall_banner", 0) + c.get("minecraft:gray_wall_banner", 0),
                    "size": info["size"],
                }
                print("  ", loc.split(":", 1)[1], interesting)
    summarize("small_dungeon/shells")
    summarize("small_nether_dungeon/shells")


if __name__ == "__main__":
    main()
