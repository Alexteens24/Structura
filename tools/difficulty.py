#!/usr/bin/env python3
"""Difficulty pass: makes every ported dungeon fight harder.

Runs on the emitted datapack (build.py calls ``apply()`` after all builders)
and rewrites in place:

* mob spawner block entities in the structure templates: faster spawn
  cycles, bigger spawn groups, more mobs allowed nearby and a wider
  activation radius;
* hostile mob records (spawner payloads and baked structure entities):
  scaled max health / attack damage plus floors for follow range, armor
  and knockback resistance;
* ``spawn_overrides.monster`` groups in the structure JSONs: bigger packs.

Attribute NBT is written in the format of each template's own DataVersion so
the game datafixes it exactly like it does the original mod data:

  DV < 3837   (pre-1.20.5)    Attributes  / generic.max_health
  DV < 4000   (1.20.5-1.21.1) attributes  / minecraft:generic.max_health
  DV >= 4000  (26.x)          attributes  / minecraft:max_health
"""

import glob
import json
import math
import os
import sys
import multiprocessing
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nbt

NEW_ATTRIBUTE_FORMAT_DV = 3837
MODERN_ATTRIBUTE_IDS_DV = 4000

# vanilla base (health, attack damage) used when a template entity has no
# attribute NBT yet; slimes/magma cubes are left alone because their health
# and damage are driven by their size instead of attributes.
HOSTILE_BASE = {
    "minecraft:blaze": (20.0, 6.0),
    "minecraft:cave_spider": (12.0, 2.0),
    "minecraft:creeper": (20.0, 0.0),
    "minecraft:drowned": (20.0, 3.0),
    "minecraft:elder_guardian": (80.0, 8.0),
    "minecraft:endermite": (8.0, 2.0),
    "minecraft:evoker": (24.0, 2.0),
    "minecraft:ghast": (10.0, 0.0),
    "minecraft:guardian": (30.0, 4.0),
    "minecraft:hoglin": (40.0, 6.0),
    "minecraft:husk": (20.0, 3.0),
    "minecraft:illusioner": (32.0, 2.0),
    "minecraft:phantom": (20.0, 2.0),
    "minecraft:piglin": (16.0, 5.0),
    "minecraft:piglin_brute": (50.0, 13.0),
    "minecraft:pillager": (24.0, 3.0),
    "minecraft:ravager": (100.0, 12.0),
    "minecraft:shulker": (30.0, 4.0),
    "minecraft:silverfish": (8.0, 1.0),
    "minecraft:skeleton": (20.0, 2.0),
    "minecraft:spider": (16.0, 2.0),
    "minecraft:stray": (20.0, 2.0),
    "minecraft:vex": (14.0, 3.0),
    "minecraft:vindicator": (24.0, 7.0),
    "minecraft:witch": (26.0, 0.0),
    "minecraft:wither_skeleton": (20.0, 4.0),
    "minecraft:zoglin": (40.0, 7.0),
    "minecraft:zombie": (20.0, 3.0),
    "minecraft:zombie_villager": (20.0, 3.0),
    "minecraft:zombified_piglin": (20.0, 5.0),
}

ALIASES = {
    "minecraft:zombie_pigman": "minecraft:zombified_piglin",
}


def _scale_health(hp):
    if hp <= 24:
        mult = 2.0
    elif hp <= 60:
        mult = 1.6
    elif hp <= 100:
        mult = 1.4
    else:
        mult = 1.25
    return float(min(300.0, round(hp * mult)))


def _scale_damage(damage):
    if damage <= 0:
        return 0.0
    if damage <= 5:
        value = damage * 1.8 + 0.5
    elif damage <= 12:
        value = damage * 1.5 + 1.0
    elif damage <= 25:
        value = damage * 1.3 + 1.5
    else:
        value = damage * 1.15 + 2.0
    return round(min(60.0, value), 1)


def _plain_attr(name):
    name = str(name)
    if name.startswith("minecraft:"):
        name = name[len("minecraft:"):]
    if name.startswith("generic."):
        name = name[len("generic."):]
    return name


def _attr_style(dv):
    if dv < NEW_ATTRIBUTE_FORMAT_DV:
        return "Attributes", "generic.", "Name", "Base"
    if dv < MODERN_ATTRIBUTE_IDS_DV:
        return "attributes", "minecraft:generic.", "id", "base"
    return "attributes", "minecraft:", "id", "base"


def _attr_list(entity, key):
    tag = entity.get(key)
    if isinstance(tag, nbt.Tag) and tag.type == nbt.TAG_LIST:
        return tag
    return None


def _find_attr(entity, key, name_field, plain):
    tag = _attr_list(entity, key)
    if tag is None:
        return None
    for entry in tag.value:
        if not isinstance(entry, nbt.Tag) or entry.type != nbt.TAG_COMPOUND:
            continue
        if _plain_attr(nbt.get(entry.value, name_field)) == plain:
            return entry.value
    return None


def _existing_attr(entity, plain):
    for key, name_field in (("attributes", "id"), ("Attributes", "Name")):
        entry = _find_attr(entity, key, name_field, plain)
        if entry is not None:
            return entry
    return None


def _read_attr(entity, plain):
    entry = _existing_attr(entity, plain)
    if entry is None:
        return None
    for field in ("base", "Base"):
        value = nbt.get(entry, field)
        if isinstance(value, (int, float)):
            return float(value)
    return None


def _set_attr(entity, dv, plain, value):
    entry = _existing_attr(entity, plain)
    if entry is not None:
        field = "base" if "base" in entry or "id" in entry else "Base"
        entry[field] = nbt.Tag(nbt.TAG_DOUBLE, float(value))
        return
    key, prefix, name_field, base_field = _attr_style(dv)
    tag = _attr_list(entity, key)
    if tag is None:
        tag = nbt.Tag(nbt.TAG_LIST, [])
        entity[key] = tag
    tag.value.append(nbt.Tag(nbt.TAG_COMPOUND, {
        name_field: nbt.Tag(nbt.TAG_STRING, prefix + plain),
        base_field: nbt.Tag(nbt.TAG_DOUBLE, float(value)),
    }))


def _buff_entity(entity, dv):
    mob = nbt.get(entity, "id")
    if not isinstance(mob, str):
        return False
    mob = ALIASES.get(mob, mob)
    stats = HOSTILE_BASE.get(mob)
    if stats is None:
        return False
    base_hp, base_damage = stats

    hp = _read_attr(entity, "max_health")
    if hp is None:
        hp = base_hp
    new_hp = _scale_health(hp)
    _set_attr(entity, dv, "max_health", new_hp)

    damage = _read_attr(entity, "attack_damage")
    if damage is None:
        damage = base_damage
    _set_attr(entity, dv, "attack_damage", _scale_damage(damage))

    speed = _read_attr(entity, "movement_speed")
    if speed:
        _set_attr(entity, dv, "movement_speed",
                  min(max(0.45, speed), speed * 1.1))

    follow = _read_attr(entity, "follow_range")
    if follow:
        _set_attr(entity, dv, "follow_range", max(follow, min(64.0, follow * 1.5)))
    else:
        _set_attr(entity, dv, "follow_range", 32.0)

    armor = _read_attr(entity, "armor") or 0.0
    _set_attr(entity, dv, "armor", max(armor, min(20.0, max(4.0, armor))))

    knockback = _read_attr(entity, "knockback_resistance") or 0.0
    _set_attr(entity, dv, "knockback_resistance",
              max(knockback, min(0.75, max(0.25, knockback))))

    attack_knockback = _read_attr(entity, "attack_knockback")
    if attack_knockback:
        _set_attr(entity, dv, "attack_knockback",
                  max(attack_knockback, min(5.0, attack_knockback * 1.5)))

    health = nbt.get(entity, "Health")
    if isinstance(health, (int, float)) and hp:
        health = min(new_hp, health * (new_hp / hp))
    else:
        health = new_hp
    entity["Health"] = nbt.Tag(nbt.TAG_FLOAT, float(round(health, 2)))
    return True


def _buff_spawner(be):
    changed = False

    def bump(key, func):
        nonlocal changed
        tag = be.get(key)
        if not isinstance(tag, nbt.Tag) or not isinstance(tag.value, (int, float)):
            return
        old = int(tag.value)
        new = int(func(old))
        if new != old:
            be[key] = nbt.Tag(nbt.TAG_SHORT, new)
            changed = True

    bump("SpawnCount", lambda v: max(v, min(8, max(v + 1, int(round(v * 1.5))))))
    bump("SpawnRange", lambda v: max(v, min(10, max(6, v + 2))))
    bump("MaxNearbyEntities", lambda v: max(v, min(20, v + 8)))
    bump("RequiredPlayerRange", lambda v: max(v, min(32, v + 8)))
    bump("MinSpawnDelay", lambda v: max(0, min(v, max(40, v // 2))))
    min_delay = nbt.get(be, "MinSpawnDelay") or 0
    bump("MaxSpawnDelay", lambda v: max(
        0, min(v, max(v // 2, min_delay + 100))))
    bump("Delay", lambda v: min(100, v // 2))
    return changed


def _buff_spawner_entities(be, dv):
    mutated = 0
    spawn_data = be.get("SpawnData")
    if isinstance(spawn_data, nbt.Tag) and spawn_data.type == nbt.TAG_COMPOUND:
        entity = spawn_data.value.get("entity")
        if isinstance(entity, nbt.Tag) and entity.type == nbt.TAG_COMPOUND:
            if _buff_entity(entity.value, dv):
                mutated += 1
    potentials = be.get("SpawnPotentials")
    if isinstance(potentials, nbt.Tag) and potentials.type == nbt.TAG_LIST:
        for potential in potentials.value:
            if not isinstance(potential, nbt.Tag) or potential.type != nbt.TAG_COMPOUND:
                continue
            data = potential.value.get("data")
            if not isinstance(data, nbt.Tag) or data.type != nbt.TAG_COMPOUND:
                continue
            entity = data.value.get("entity")
            if isinstance(entity, nbt.Tag) and entity.type == nbt.TAG_COMPOUND:
                if _buff_entity(entity.value, dv):
                    mutated += 1
    return mutated


def _process_template(path):
    try:
        root_name, tag = nbt.load(path)
    except Exception as exc:  # noqa: BLE001 - reported by apply()
        return path, 0, 0, str(exc)
    data = tag.value
    dv = nbt.get(data, "DataVersion")
    if not isinstance(dv, int):
        dv = MODERN_ATTRIBUTE_IDS_DV
    spawners = mobs = 0
    for block in nbt.get(data, "blocks", []) or []:
        block = block.value if isinstance(block, nbt.Tag) else block
        if not isinstance(block, dict):
            continue
        be_tag = block.get("nbt")
        if not isinstance(be_tag, nbt.Tag) or be_tag.type != nbt.TAG_COMPOUND:
            continue
        be = be_tag.value
        if "SpawnData" not in be and "SpawnPotentials" not in be:
            continue
        mobs += _buff_spawner_entities(be, dv)
        if _buff_spawner(be):
            spawners += 1
    for entity in nbt.get(data, "entities", []) or []:
        entity = entity.value if isinstance(entity, nbt.Tag) else entity
        if not isinstance(entity, dict):
            continue
        nbt_tag = entity.get("nbt")
        if isinstance(nbt_tag, nbt.Tag) and nbt_tag.type == nbt.TAG_COMPOUND:
            if _buff_entity(nbt_tag.value, dv):
                mobs += 1
    if spawners or mobs:
        nbt.save(path, tag, root_name)
    return path, spawners, mobs, None


def _scale_structure_spawns(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    changed = False
    for category, group in (data.get("spawn_overrides") or {}).items():
        if category != "monster" or not isinstance(group, dict):
            continue
        for spawn in group.get("spawns", []):
            min_count = int(spawn.get("minCount", 1))
            max_count = int(spawn.get("maxCount", min_count))
            new_min = max(1, math.ceil(min_count * 1.5))
            new_max = max(new_min, min(32, math.ceil(max_count * 1.5)))
            if (new_min, new_max) != (min_count, max_count):
                spawn["minCount"] = new_min
                spawn["maxCount"] = new_max
                changed = True
    if changed:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    return changed


def apply(out_root, workers=None):
    templates = sorted(glob.glob(os.path.join(
        out_root, "data", "*", "structure", "**", "*.nbt"), recursive=True))
    structures = sorted(glob.glob(os.path.join(
        out_root, "data", "*", "worldgen", "structure", "**", "*.json"),
        recursive=True))

    if workers is None:
        workers = min(8, os.cpu_count() or 1)
    spawners = mobs = touched = 0
    errors = []
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        for path, count_spawners, count_mobs, error in pool.map(
                _process_template, templates, chunksize=8):
            spawners += count_spawners
            mobs += count_mobs
            if count_spawners or count_mobs:
                touched += 1
            if error:
                errors.append((path, error))

    groups = sum(1 for path in structures if _scale_structure_spawns(path))
    print("difficulty: %d spawners and %d mob records buffed in %d/%d templates, "
          "%d structure spawn groups enlarged"
          % (spawners, mobs, touched, len(templates), groups))
    if errors:
        for path, error in errors[:10]:
            print("  !", path, error)
        raise RuntimeError("difficulty: %d template(s) failed to parse" % len(errors))
    return spawners, mobs, groups


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mydatapack")
    apply(target)
