#!/usr/bin/env python3
"""Template geometry for the Better Mineshafts-inspired port.

Builds vanilla structure NBT files from code, mirroring the shapes of
YUNG's Better Mineshafts (vertical entrance + ladder, big tunnels with rails
and supports, small tunnels/turns/stairs, side rooms).

All materials are written as marker blocks; per-biome processor lists map the
markers to the biome's real materials at generation time.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nbt

DATA_VERSION = 4903  # 26.2

# Marker blocks
MAIN = "minecraft:oak_planks"        # main wall/ceiling material marker
FLOOR = "minecraft:spruce_planks"    # floor material marker
SUPPORT = "minecraft:oak_fence"      # support block marker
WSLAB = "minecraft:oak_slab"         # wooden slab marker
SSL = "minecraft:stone_brick_slab"   # stone slab marker
BRICK = "minecraft:stone_bricks"     # brick randomizer marker
LEG = "minecraft:oak_log"            # leg/log marker
ORE = "minecraft:andesite"           # ore deposit marker
HANG = "minecraft:light_blue_terracotta"   # hanging decoration marker
FPROP = "minecraft:white_terracotta"       # floor decoration marker
SAND_M = "minecraft:orange_terracotta"     # sand patch marker
PLANT = "minecraft:magenta_terracotta"     # sand plant marker
GRAVEL_M = "minecraft:yellow_terracotta"   # gravel pile marker
COBWEB = "minecraft:cobweb"
RAIL = "minecraft:rail"
LADDER = "minecraft:ladder"
AIR = "minecraft:air"

# Fence states used by the geometry (side -> True pairs)
FENCE_STATES = [
    {},
    {"east": "true", "west": "true"},
    {"north": "true", "south": "true"},
]
SLAB_STATES = [{"type": "bottom"}, {"type": "top"}]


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


# ---------------------------------------------------------------------------
# Template builder
# ---------------------------------------------------------------------------

class TemplateBuilder:
    def __init__(self):
        self.palette = []
        self.pcache = {}
        self.blocks = {}
        self.entities = []

    def state(self, name, props=None):
        key = (name, tuple(sorted((props or {}).items())))
        idx = self.pcache.get(key)
        if idx is None:
            self.palette.append(state_entry(name, props))
            idx = len(self.palette) - 1
            self.pcache[key] = idx
        return idx

    def set(self, x, y, z, name, props=None, block_nbt=None):
        self.blocks[(x, y, z)] = (self.state(name, props), block_nbt)

    def fill(self, x1, y1, z1, x2, y2, z2, name, props=None):
        for x in range(min(x1, x2), max(x1, x2) + 1):
            for y in range(min(y1, y2), max(y1, y2) + 1):
                for z in range(min(z1, z2), max(z1, z2) + 1):
                    self.set(x, y, z, name, props)

    def carve(self, x1, y1, z1, x2, y2, z2):
        self.fill(x1, y1, z1, x2, y2, z2, AIR)

    def jigsaw(self, x, y, z, front, top, name, pool, target,
               joint="rollable", final_state="minecraft:air"):
        props = {"orientation": "%s_%s" % (front, top)}
        block_nbt = comp({
            "name": s(name),
            "target": s(target),
            "pool": s(pool),
            "joint": s(joint),
            "final_state": s(final_state),
        })
        self.set(x, y, z, "minecraft:jigsaw", props, block_nbt)

    def entity(self, x, y, z, nbt_dict):
        self.entities.append(comp({
            "pos": lst(nbt.TAG_DOUBLE, [dbl(x), dbl(y), dbl(z)]),
            "blockPos": lst(nbt.TAG_INT, [i(int(x)), i(int(y)), i(int(z))]),
            "nbt": comp(nbt_dict),
        }))

    def build_tag(self):
        max_x = max(p[0] for p in self.blocks)
        max_y = max(p[1] for p in self.blocks)
        max_z = max(p[2] for p in self.blocks)
        min_x = min(p[0] for p in self.blocks)
        min_y = min(p[1] for p in self.blocks)
        min_z = min(p[2] for p in self.blocks)
        if min_x < 0 or min_y < 0 or min_z < 0:
            raise ValueError("negative template coordinates are not supported")
        blocks = []
        for pos in sorted(self.blocks):
            idx, block_nbt = self.blocks[pos]
            d = {
                "pos": lst(nbt.TAG_INT, [i(v) for v in pos]),
                "state": i(idx),
            }
            if block_nbt is not None:
                d["nbt"] = block_nbt
            blocks.append(comp(d))
        d = {
            "DataVersion": i(DATA_VERSION),
            "size": lst(nbt.TAG_INT, [i(max_x + 1), i(max_y + 1), i(max_z + 1)]),
            "palette": lst(nbt.TAG_COMPOUND, self.palette),
            "blocks": lst(nbt.TAG_COMPOUND, blocks),
        }
        if self.entities:
            d["entities"] = lst(nbt.TAG_COMPOUND, self.entities)
        return nbt.Tag(nbt.TAG_COMPOUND, d)


def spawner_nbt(mob):
    entity = {"id": s(mob)}
    spawn_data = comp({"entity": comp(entity)})
    return {
        "id": s("minecraft:mob_spawner"),
        "Delay": sh(20),
        "MinSpawnDelay": sh(200),
        "MaxSpawnDelay": sh(800),
        "SpawnCount": sh(4),
        "MaxNearbyEntities": sh(8),
        "RequiredPlayerRange": sh(16),
        "SpawnRange": sh(4),
        "SpawnData": spawn_data,
        "SpawnPotentials": lst(nbt.TAG_COMPOUND, [
            comp({"data": spawn_data, "weight": i(1)}),
        ]),
    }


def barrel_nbt():
    return {
        "id": s("minecraft:barrel"),
        "LootTable": s("minecraft:chests/abandoned_mineshaft"),
    }


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------
# Jigsaw connector names
ANCHOR = "bettermineshafts:anchor"
SHAFT_TOP = "bettermineshafts:shaft_top"
SHAFT_JOIN = "bettermineshafts:shaft_join"
BIG_IN = "bettermineshafts:big_tunnel_in"
SMALL_IN = "bettermineshafts:small_tunnel_in"
ROOM_IN = "bettermineshafts:room_in"

A_SHAFT = "bettermineshafts:shaft_continue"
A_BIG = "bettermineshafts:big_tunnel"
A_SMALL = "bettermineshafts:small_tunnel"
A_ROOM = "bettermineshafts:side_rooms"


def add_rails(b, x, z1, z2, gaps=()):
    for z in range(z1, z2 + 1):
        if z in gaps:
            continue
        b.set(x, 1, z, RAIL, {"shape": "north_south"})


def big_tunnel_shell(b, length):
    b.fill(0, 0, 0, 8, 6, length - 1, MAIN)
    b.carve(1, 1, 0, 7, 5, length - 1)
    b.fill(0, 0, 0, 8, 0, length - 1, FLOOR)


def big_support(b, z):
    for x in (1, 7):
        for y in range(1, 5):
            b.set(x, y, z, SUPPORT)
    b.fill(1, 5, z, 7, 5, z, SUPPORT, {"east": "true", "west": "true"})


def build_entrance_top():
    b = TemplateBuilder()
    b.fill(1, 0, 1, 5, 8, 5, MAIN)
    b.carve(2, 0, 2, 4, 8, 4)
    for x, z in ((2, 2), (2, 4), (4, 2), (4, 4)):
        for y in range(0, 9):
            b.set(x, y, z, LEG)
    for y in range(0, 9):
        b.set(3, y, 2, LADDER, {"facing": "south", "waterlogged": "false"})
    b.jigsaw(3, 8, 3, "up", "north", ANCHOR, "minecraft:empty",
             "minecraft:empty")
    b.jigsaw(3, 0, 3, "down", "north", SHAFT_JOIN, A_SHAFT, SHAFT_TOP,
             joint="aligned")
    return b


def build_shaft():
    b = TemplateBuilder()
    b.fill(1, 0, 1, 5, 11, 5, MAIN)
    b.carve(2, 0, 2, 4, 11, 4)
    for x, z in ((2, 2), (2, 4), (4, 2), (4, 4)):
        for y in range(0, 12):
            b.set(x, y, z, LEG)
    for y in range(0, 12):
        b.set(3, y, 2, LADDER, {"facing": "south", "waterlogged": "false"})
    b.jigsaw(3, 11, 3, "up", "north", SHAFT_TOP, "minecraft:empty",
             "minecraft:empty")
    b.jigsaw(3, 0, 3, "down", "north", SHAFT_JOIN, A_SHAFT, SHAFT_TOP,
             joint="aligned")
    return b


def build_shaft_bottom():
    b = TemplateBuilder()
    # chamber
    b.fill(0, 0, 0, 6, 6, 6, MAIN)
    b.carve(1, 1, 1, 5, 5, 5)
    b.fill(0, 0, 0, 6, 0, 6, FLOOR)
    # upper shaft continues
    b.fill(1, 5, 1, 5, 9, 5, MAIN)
    b.carve(2, 5, 2, 4, 9, 4)
    for x, z in ((1, 1), (1, 5), (5, 1), (5, 5)):
        for y in range(1, 5):
            b.set(x, y, z, LEG)
    for y in range(5, 10):
        b.set(3, y, 2, LADDER, {"facing": "south", "waterlogged": "false"})
    for y in range(1, 5):
        b.set(1, y, 1, LADDER, {"facing": "east", "waterlogged": "false"})
    # openings + connectors
    b.carve(2, 1, 0, 4, 4, 0)
    b.jigsaw(3, 2, 0, "north", "up", BIG_IN, A_BIG, BIG_IN)
    b.carve(2, 1, 6, 4, 4, 6)
    b.jigsaw(3, 2, 6, "south", "up", BIG_IN, A_BIG, BIG_IN)
    b.carve(0, 1, 2, 0, 4, 4)
    b.jigsaw(0, 2, 3, "west", "up", BIG_IN, A_BIG, BIG_IN)
    b.carve(6, 1, 2, 6, 4, 4)
    b.jigsaw(6, 2, 3, "east", "up", BIG_IN, A_BIG, BIG_IN)
    # shaft up connector
    b.jigsaw(3, 9, 3, "up", "north", SHAFT_TOP, "minecraft:empty",
             "minecraft:empty")
    b.set(4, 4, 1, COBWEB)
    b.set(4, 3, 5, COBWEB)
    return b


def build_big_straight_a():
    b = TemplateBuilder()
    big_tunnel_shell(b, 12)
    add_rails(b, 4, 0, 11, gaps=(5, 6))
    for z in (0, 4, 8):
        big_support(b, z)
    # west small tunnel
    b.carve(0, 1, 2, 0, 4, 4)
    b.jigsaw(0, 2, 3, "west", "up", SMALL_IN, A_SMALL, SMALL_IN)
    # east small tunnel
    b.carve(8, 1, 7, 8, 4, 9)
    b.jigsaw(8, 2, 8, "east", "up", SMALL_IN, A_SMALL, SMALL_IN)
    # end connectors
    b.jigsaw(4, 2, 0, "north", "up", BIG_IN, A_BIG, BIG_IN)
    b.jigsaw(4, 2, 11, "south", "up", BIG_IN, A_BIG, BIG_IN)
    # decoration markers
    for pos in ((2, 5, 2), (6, 5, 9), (3, 5, 10)):
        b.set(*pos, HANG)
    for pos in ((1, 1, 1), (7, 1, 10)):
        b.set(*pos, GRAVEL_M)
    for pos in ((2, 1, 7), (6, 1, 2)):
        b.set(*pos, FPROP)
    for pos in ((2, 4), (6, 7)):
        b.set(pos[0], 0, pos[1], SAND_M)
        b.set(pos[0], 1, pos[1], PLANT)
    for pos in ((0, 2, 5), (0, 3, 7), (8, 2, 6), (8, 1, 10), (3, 6, 3), (5, 6, 8)):
        b.set(*pos, ORE)
    for pos in ((2, 5, 1), (6, 5, 3), (1, 4, 10)):
        b.set(*pos, COBWEB)
    # derelict chest minecart
    b.set(4, 1, 3, RAIL, {"shape": "north_south"})
    b.entity(4.5, 1.0625, 3.5, {
        "id": s("minecraft:chest_minecart"),
        "LootTable": s("minecraft:chests/abandoned_mineshaft"),
    })
    return b


def build_big_straight_b():
    b = TemplateBuilder()
    big_tunnel_shell(b, 12)
    add_rails(b, 4, 0, 11, gaps=(2, 9))
    for z in (2, 6, 10):
        big_support(b, z)
    # east small tunnel
    b.carve(8, 1, 2, 8, 4, 4)
    b.jigsaw(8, 2, 3, "east", "up", SMALL_IN, A_SMALL, SMALL_IN)
    # west room
    b.carve(0, 2, 8, 0, 3, 8)
    b.jigsaw(0, 2, 8, "west", "up", ROOM_IN, A_ROOM, ROOM_IN)
    # end connectors
    b.jigsaw(4, 2, 0, "north", "up", BIG_IN, A_BIG, BIG_IN)
    b.jigsaw(4, 2, 11, "south", "up", BIG_IN, A_BIG, BIG_IN)
    for pos in ((5, 5, 4), (2, 5, 7)):
        b.set(*pos, HANG)
    b.set(6, 1, 5, GRAVEL_M)
    for pos in ((1, 1, 9), (5, 1, 1), (2, 1, 5)):
        b.set(*pos, FPROP)
    b.set(5, 0, 6, SAND_M)
    b.set(5, 1, 6, PLANT)
    for pos in ((0, 1, 4), (8, 3, 5), (2, 6, 2), (6, 6, 9)):
        b.set(*pos, ORE)
    for pos in ((1, 5, 4), (7, 4, 8)):
        b.set(*pos, COBWEB)
    b.entity(4.5, 0.0625, 7.5, {"id": s("minecraft:minecart")})
    return b


def build_big_intersection():
    b = TemplateBuilder()
    b.fill(0, 0, 0, 8, 6, 8, MAIN)
    b.carve(1, 1, 1, 7, 5, 7)
    # big tunnel openings on all four sides
    b.carve(1, 1, 0, 7, 5, 0)
    b.carve(1, 1, 8, 7, 5, 8)
    b.carve(0, 1, 1, 0, 5, 7)
    b.carve(8, 1, 1, 8, 5, 7)
    b.fill(0, 0, 0, 8, 0, 8, FLOOR)
    for x in range(0, 9):
        b.set(x, 1, 4, RAIL, {"shape": "east_west"})
    for z in list(range(0, 4)) + list(range(5, 9)):
        b.set(4, 1, z, RAIL, {"shape": "north_south"})
    for x, z in ((1, 1), (7, 1), (1, 7), (7, 7)):
        for y in range(1, 5):
            b.set(x, y, z, SUPPORT)
    b.fill(1, 5, 1, 7, 5, 1, SUPPORT, {"east": "true", "west": "true"})
    b.fill(1, 5, 7, 7, 5, 7, SUPPORT, {"east": "true", "west": "true"})
    b.jigsaw(4, 2, 0, "north", "up", BIG_IN, A_BIG, BIG_IN)
    b.jigsaw(4, 2, 8, "south", "up", BIG_IN, A_BIG, BIG_IN)
    b.jigsaw(0, 2, 4, "west", "up", BIG_IN, A_BIG, BIG_IN)
    b.jigsaw(8, 2, 4, "east", "up", BIG_IN, A_BIG, BIG_IN)
    for pos in ((2, 5, 2), (6, 5, 6)):
        b.set(*pos, HANG)
    b.set(1, 1, 5, GRAVEL_M)
    for pos in ((7, 1, 2), (2, 1, 6)):
        b.set(*pos, FPROP)
    for pos in ((0, 3, 2), (8, 1, 6), (4, 6, 3)):
        b.set(*pos, ORE)
    b.set(1, 5, 1, COBWEB)
    return b


def build_big_end():
    b = TemplateBuilder()
    big_tunnel_shell(b, 12)
    add_rails(b, 4, 0, 8, gaps=(6,))
    for z in (0, 4):
        big_support(b, z)
    # rubble wall
    b.fill(1, 1, 10, 7, 5, 10, MAIN)
    b.fill(1, 1, 11, 7, 5, 11, MAIN)
    for pos in ((2, 1, 10), (4, 2, 10), (6, 4, 10), (3, 3, 11), (5, 1, 11),
                (5, 5, 10), (2, 4, 11)):
        b.set(*pos, BRICK)
    for pos in ((3, 2, 10), (5, 3, 10), (4, 4, 11), (2, 3, 11), (6, 2, 11)):
        b.set(*pos, AIR)
    for pos in ((3, 6, 10), (5, 6, 11)):
        b.set(*pos, ORE)
    # west small tunnel
    b.carve(0, 1, 2, 0, 4, 4)
    b.jigsaw(0, 2, 3, "west", "up", SMALL_IN, A_SMALL, SMALL_IN)
    b.jigsaw(4, 2, 0, "north", "up", BIG_IN, "minecraft:empty",
             "minecraft:empty")
    for pos in ((2, 5, 3), (6, 5, 8)):
        b.set(*pos, HANG)
    b.set(1, 1, 6, GRAVEL_M)
    b.set(6, 1, 1, FPROP)
    b.set(7, 4, 9, COBWEB)
    return b


def build_small_straight():
    b = TemplateBuilder()
    b.fill(0, 0, 0, 4, 5, 7, MAIN)
    b.carve(1, 1, 0, 3, 4, 7)
    b.fill(0, 0, 0, 4, 0, 7, FLOOR)
    for z in (0, 4):
        for x in (1, 3):
            for y in range(1, 4):
                b.set(x, y, z, SUPPORT)
        b.fill(1, 4, z, 3, 4, z, SUPPORT, {"east": "true", "west": "true"})
    b.jigsaw(2, 2, 0, "north", "up", SMALL_IN, A_SMALL, SMALL_IN)
    b.jigsaw(2, 2, 7, "south", "up", SMALL_IN, A_SMALL, SMALL_IN)
    b.carve(0, 2, 3, 0, 3, 3)
    b.jigsaw(0, 2, 3, "west", "up", ROOM_IN, A_ROOM, ROOM_IN)
    b.set(2, 4, 2, HANG)
    b.set(1, 1, 5, GRAVEL_M)
    b.set(3, 1, 1, FPROP)
    b.set(1, 0, 2, SAND_M)
    b.set(1, 1, 2, PLANT)
    for pos in ((0, 2, 5), (4, 3, 1), (2, 5, 4)):
        b.set(*pos, ORE)
    b.set(1, 3, 6, COBWEB)
    return b


def build_small_turn():
    b = TemplateBuilder()
    b.fill(0, 0, 0, 6, 5, 6, MAIN)
    # L-shaped interior
    b.carve(1, 1, 0, 3, 4, 4)
    b.carve(1, 1, 1, 5, 4, 3)
    for x in range(1, 4):
        for z in range(0, 5):
            b.set(x, 0, z, FLOOR)
    for x in range(1, 6):
        for z in range(1, 4):
            b.set(x, 0, z, FLOOR)
    # east opening
    b.carve(6, 1, 1, 6, 4, 3)
    b.jigsaw(2, 2, 0, "north", "up", SMALL_IN, A_SMALL, SMALL_IN)
    b.jigsaw(6, 2, 2, "east", "up", SMALL_IN, A_SMALL, SMALL_IN)
    b.set(2, 4, 2, HANG)
    b.set(4, 1, 2, FPROP)
    b.set(1, 1, 4, GRAVEL_M)
    for pos in ((0, 2, 2), (3, 5, 1), (5, 3, 4)):
        b.set(*pos, ORE)
    b.set(3, 3, 3, COBWEB)
    return b


def build_small_stairs():
    b = TemplateBuilder()
    b.fill(0, 0, 0, 4, 6, 6, MAIN)
    # upper landing
    b.carve(1, 3, 0, 3, 5, 2)
    b.fill(1, 2, 0, 3, 2, 2, FLOOR)
    # lower section
    b.carve(1, 1, 3, 3, 5, 6)
    b.fill(1, 0, 3, 3, 0, 6, FLOOR)
    b.set(1, 2, 3, SSL, {"type": "bottom"})
    b.set(2, 2, 3, SSL, {"type": "bottom"})
    b.set(3, 2, 3, SSL, {"type": "bottom"})
    b.set(1, 1, 4, SSL, {"type": "bottom"})
    b.set(2, 1, 4, SSL, {"type": "bottom"})
    b.set(3, 1, 4, SSL, {"type": "bottom"})
    b.jigsaw(2, 4, 0, "north", "up", SMALL_IN, A_SMALL, SMALL_IN)
    b.jigsaw(2, 2, 6, "south", "up", SMALL_IN, A_SMALL, SMALL_IN)
    b.set(2, 5, 1, HANG)
    b.set(1, 1, 6, GRAVEL_M)
    for pos in ((0, 4, 1), (4, 2, 5)):
        b.set(*pos, ORE)
    b.set(3, 4, 5, COBWEB)
    return b


def build_small_end():
    b = TemplateBuilder()
    b.fill(0, 0, 0, 4, 5, 7, MAIN)
    b.carve(1, 1, 0, 3, 4, 5)
    b.fill(0, 0, 0, 4, 0, 7, FLOOR)
    # rubble
    b.fill(1, 1, 6, 3, 4, 6, MAIN)
    b.set(2, 2, 6, BRICK)
    b.set(1, 4, 6, BRICK)
    b.set(3, 1, 6, AIR)
    b.set(2, 4, 6, AIR)
    for z in (0, 4):
        for x in (1, 3):
            for y in range(1, 4):
                b.set(x, y, z, SUPPORT)
        b.fill(1, 4, z, 3, 4, z, SUPPORT, {"east": "true", "west": "true"})
    b.jigsaw(2, 2, 0, "north", "up", SMALL_IN, "minecraft:empty",
             "minecraft:empty")
    b.set(2, 4, 3, HANG)
    b.set(3, 1, 2, GRAVEL_M)
    b.set(1, 1, 5, FPROP)
    b.set(4, 3, 2, ORE)
    return b


def build_room_small():
    b = TemplateBuilder()
    b.fill(0, 0, 0, 8, 6, 8, MAIN)
    b.carve(1, 1, 1, 7, 5, 7)
    b.fill(0, 0, 0, 8, 0, 8, FLOOR)
    for x, z in ((1, 1), (7, 1), (1, 7), (7, 7)):
        for y in range(1, 5):
            b.set(x, y, z, SUPPORT)
    b.fill(1, 5, 1, 7, 5, 1, SUPPORT, {"east": "true", "west": "true"})
    b.fill(1, 5, 7, 7, 5, 7, SUPPORT, {"east": "true", "west": "true"})
    b.fill(1, 1, 7, 3, 1, 7, BRICK)
    b.set(4, 1, 7, AIR)
    b.fill(1, 2, 7, 3, 3, 7, AIR)
    b.carve(0, 2, 4, 0, 3, 4)
    b.jigsaw(0, 2, 4, "west", "up", ROOM_IN, "minecraft:empty",
             "minecraft:empty")
    b.set(2, 1, 6, "minecraft:barrel", block_nbt=comp(barrel_nbt()))
    b.set(6, 1, 2, "minecraft:barrel", block_nbt=comp(barrel_nbt()))
    for pos in ((2, 5, 2), (6, 5, 6)):
        b.set(*pos, HANG)
    b.set(4, 1, 4, FPROP)
    b.set(1, 1, 1, GRAVEL_M)
    b.set(3, 0, 2, SAND_M)
    b.set(3, 1, 2, PLANT)
    for pos in ((0, 3, 6), (8, 4, 2), (4, 6, 4)):
        b.set(*pos, ORE)
    b.set(1, 4, 6, COBWEB)
    b.set(7, 3, 1, COBWEB)
    return b


def build_room_dungeon():
    b = TemplateBuilder()
    b.fill(0, 0, 0, 8, 6, 8, MAIN)
    b.carve(1, 1, 1, 7, 5, 7)
    b.fill(0, 0, 0, 8, 0, 8, BRICK)
    for x, z in ((1, 1), (7, 1), (1, 7), (7, 7)):
        for y in range(1, 5):
            b.set(x, y, z, SUPPORT)
    b.carve(0, 2, 4, 0, 3, 4)
    b.jigsaw(0, 2, 4, "west", "up", ROOM_IN, "minecraft:empty",
             "minecraft:empty")
    b.set(2, 1, 2, "minecraft:spawner", block_nbt=comp(spawner_nbt("minecraft:cave_spider")))
    b.set(6, 1, 6, "minecraft:spawner", block_nbt=comp(spawner_nbt("minecraft:cave_spider")))
    for pos in ((1, 1, 2), (3, 1, 2), (2, 1, 1), (2, 2, 2), (2, 1, 3),
                (5, 1, 6), (7, 1, 6), (6, 1, 5), (6, 2, 6), (6, 1, 7)):
        b.set(*pos, COBWEB)
    b.set(2, 1, 6, "minecraft:barrel", block_nbt=comp(barrel_nbt()))
    b.set(6, 1, 2, "minecraft:barrel", block_nbt=comp(barrel_nbt()))
    b.set(5, 1, 3, FPROP)
    b.set(7, 1, 1, GRAVEL_M)
    for pos in ((0, 3, 2), (8, 2, 5), (4, 6, 6)):
        b.set(*pos, ORE)
    return b


def build_room_zombie():
    b = TemplateBuilder()
    b.fill(0, 0, 0, 10, 6, 10, MAIN)
    b.carve(1, 1, 1, 9, 5, 9)
    b.fill(0, 0, 0, 10, 0, 10, FLOOR)
    for x, z in ((2, 2), (8, 2), (2, 8), (8, 8)):
        for y in range(1, 5):
            b.set(x, y, z, LEG)
    b.fill(2, 5, 2, 8, 5, 2, SUPPORT, {"east": "true", "west": "true"})
    b.fill(2, 5, 8, 8, 5, 8, SUPPORT, {"east": "true", "west": "true"})
    b.carve(0, 2, 5, 0, 3, 5)
    b.jigsaw(0, 2, 5, "west", "up", ROOM_IN, "minecraft:empty",
             "minecraft:empty")
    b.set(5, 1, 5, "minecraft:spawner", block_nbt=comp(spawner_nbt("minecraft:zombie_villager")))
    b.set(3, 1, 8, "minecraft:barrel", block_nbt=comp(barrel_nbt()))
    b.set(7, 1, 2, "minecraft:barrel", block_nbt=comp(barrel_nbt()))
    b.set(5, 1, 9, "minecraft:barrel", block_nbt=comp(barrel_nbt()))
    b.set(4, 1, 4, FPROP)
    b.set(6, 1, 6, FPROP)
    b.set(3, 0, 3, SAND_M)
    b.set(3, 1, 3, PLANT)
    for pos in ((1, 1, 1), (9, 1, 9)):
        b.set(*pos, GRAVEL_M)
    for pos in ((2, 5, 5), (8, 5, 5)):
        b.set(*pos, HANG)
    for pos in ((0, 3, 8), (10, 4, 3), (5, 6, 5), (3, 6, 7)):
        b.set(*pos, ORE)
    for pos in ((1, 4, 8), (9, 3, 2)):
        b.set(*pos, COBWEB)
    return b


TEMPLATES = {
    "entrance_top": build_entrance_top,
    "shaft": build_shaft,
    "shaft_bottom": build_shaft_bottom,
    "big_straight_a": build_big_straight_a,
    "big_straight_b": build_big_straight_b,
    "big_intersection": build_big_intersection,
    "big_end": build_big_end,
    "small_straight": build_small_straight,
    "small_turn": build_small_turn,
    "small_stairs": build_small_stairs,
    "small_end": build_small_end,
    "room_small": build_room_small,
    "room_dungeon": build_room_dungeon,
    "room_zombie": build_room_zombie,
}
