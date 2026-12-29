# Architecture
## Conversion strategies

### 1. Template baking (custom processors -> static NBT)

Mods apply custom `StructureProcessor`s at generation time. The builders
re-implement them in Python and bake the result into per-(template, processor
list) NBT variants under `data/<ns>/structure/baked/…`, using a seeded RNG so
builds are deterministic.

Baked in this way: block randomizers (mossy/cracked decay), stained-glass /
concrete / wool substitutions, potted plants, brewing-stand and dispenser
contents, banner patterns, armor-stand and item-frame equipment, suspicious
sand archaeology, cave vines, copper oxidization of stairs/slabs, seagrass.

**Not portable (approximated)**: processors that write *new blocks into the
world outside the template* — leg/pillar extensions that grow downward until
they hit solid ground. The marker block is converted, the extension is
dropped.

### 2. Vanilla rule processors (runtime random behavior kept)

Processors that are pure "marker -> random block" converters become vanilla
`minecraft:rule` chains (first matching rule wins, `random_block_match` /
`block_match` / `blockstate_match` inputs, `tag_match` location predicates).
This keeps per-placement variation instead of baking a single outcome. Used
extensively by Better Dungeons, Ocean Monuments and the Mineshafts rebuild.

### 3. yungsapi -> vanilla equivalents

| yungsapi | vanilla |
|---|---|
| `yungsapi:yung_jigsaw` structure type | `minecraft:jigsaw` (add `use_expansion_hack:false`, `terrain_adaptation:none`, drop `enhanced_terrain_adaptation`) |
| `yungsapi:yung_single_element` | `minecraft:single_pool_element` (drop `name`/`max_count`/`condition`) |
| `max_count` caps | weights, per-pool overrides, or accepted duplicates; mod-integration elements with `mod_loaded` conditions are dropped |
| custom placements (YAPI `EnhancedExclusionZone` + extra checks) | `minecraft:random_spread` with the same salt/spacing/separation (+ vanilla `exclusion_zone` where it maps) |

### 4. Biome variants via pool aliases (Mineshafts)

The mineshaft rebuild shares one set of marker-block templates across all 13
biome variants. Templates reference *alias* pool ids
(`bettermineshafts:big_tunnel`, …) and each per-biome structure JSON binds
them to concrete pools via `pool_aliases` (`minecraft:direct`). Each concrete
pool points at the shared templates with that biome's processor list, which
maps markers (oak planks/fence/slab/log, decorative terracotta markers) to the
biome's real materials and reproduces the mod config's probabilities.

### 5. Replacing vanilla structures

The jungle temple builder and `tools/structure_overrides.py` point six
vanilla structures at empty biome tags in the corresponding port namespaces.
The final pack leaves shared biome tags available to Terralith. Other packs
that override the same structure definitions may still conflict.

`tools/structures.json` contains the five other structure definitions for
Java 26.2. Review them when changing Minecraft versions. Monster rooms and
desert wells are disabled separately through placed features.

### 6. Features -> structures (Extras)

YUNG's Extras uses custom *feature types* (`yungsextras:desert_well`, …)
which datapacks cannot register. Each feature family becomes a single-piece
jigsaw structure:

* one start pool per family, one template per element (weights from the
  rarity of the original placed features),
* `start_height` + `project_start_to_heightmap: WORLD_SURFACE_WG` reproduces
  each feature's placement height (-6 for wells, +1 for surface props, 0 for
  swamp features),
* templates are padded horizontally so their content sits in the middle of
  the placement chunk (the mod centers templates on a random in-chunk
  position),
* `rarity_filter` chances are approximated with `random_spread` sets
  (`spacing: 1`, `frequency_reduction_method: legacy_type_3`,
  `frequency ≈ sum(1/chance)`).

### 7. 26.2 compatibility fixes

* `pack.mcmeta` format 107 (see `PACK_FORMAT_*` in `tools/build.py`).
* Entity predicates in 26.2 are namespaced sub-predicates; advancements are
  rewritten (`type` -> `minecraft:entity_type`, `location` ->
  `minecraft:location`, …).
* Banner pattern ids differ from the Java enum names (`CIRCLE_MIDDLE` ->
  `minecraft:circle`, `RHOMBUS_MIDDLE` -> `minecraft:rhombus`,
  `STRIPE_SMALL` -> `minecraft:small_stripes`, `DIAGONAL_RIGHT` ->
  `minecraft:diagonal_up_right`, `HALF_HORIZONTAL_MIRROR` ->
  `minecraft:half_horizontal_bottom`).
* Non-`minecraft:` entity attributes (`forge:entity_gravity`, …) are stripped
  from template entity NBT.
* Structure NBT keeps the mods' `DataVersion` (3955) so the game datafixes it
  to the current version on load.


### 8. Java 26.3 and 26.4.x

The base files target 107.1. Minecraft selects the modern overlay for
121.0 through 129.0. The overlay runs after difficulty scaling so that
both formats use the same spawn limits. It converts block states to IDs
or objects with lowercase properties, spawn ranges to integer providers
and advancement predicates to single typed objects. NBT stays in the
base pack. The plugin applies the same config to both paths.

To exercise loading and template placement, use a fresh scratch directory
and a matching Mojang server JAR. From the repository root run:

```sh
mkdir -p scratch/packs
cp mydatapack.zip scratch/packs/
python3 tools/smoke.py mydatapack.zip scratch/packs/check.zip
cd scratch
java -DbundlerMainClass=net.minecraft.gametest.Main -jar /path/to/server.jar --packs "$PWD/packs"
```

GameTest replaces its own gametestserver directory. Use an isolated folder.
The seven probes use one template per namespace and the built-in always_pass
function. They cover loading and placement, not natural distribution or loot.
