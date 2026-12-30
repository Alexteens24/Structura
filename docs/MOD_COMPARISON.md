# How Structura compares with YUNG’s original mods

Structura registers **33 structure IDs across seven groups**, including 13 mineshaft variants and 11 groups of decorations from YUNG’s Extras. Players will notice different tunnel layouts, stronger mobs by default, and the absence of Spider Dungeons.

This comparison covers Minecraft Java 26.2 through 26.4.1. It draws on the Java source at the seven revisions in [NOTICE](../NOTICE.txt), the resources in `upstream/`, and Structura’s builders. The mod names link to the original code. Placement figures describe generation settings. Actual spawn rates have yet to be measured in game.

## Differences by mod

| Original mod and ID count in Structura | What Structura keeps | What changes in game |
| --- | --- | --- |
| [Better Dungeons][dungeons] · 4 | Small, Small Nether, Skeleton and Zombie Dungeons | The mod uses a custom Java generator for Spider Dungeons. Structura omits that dungeon, its loot tables and the corresponding exploration requirement for the Professional Dungeoneer advancement. |
| [Better Mineshafts][mines] · 13 | Biome variants, materials and decoration rules | The mod branches tunnels based on chain length and room probabilities. Structura uses jigsaw pieces to assemble 14 shared templates with biome-specific materials. Paths and end rooms can differ even on the same seed. |
| [Better Desert Temples][desert] · 1 | Rooms, archaeology and a six-chunk exclusion zone around villages | By default, the mod checks Survival players every 100 ticks and applies Mining Fatigue III inside uncleared temples. Structura skips this check, making it easier to dig through walls. |
| [Better Jungle Temples][jungle] · 1 | Rooms, traps and a four-chunk exclusion zone around vanilla jungle temples | Structura omits pieces requiring Create, Supplementaries or Alex’s Mobs. The mod uses an extensible tag for structures to avoid. Structura references only the vanilla jungle temple set. |
| [Better Ocean Monuments][ocean] · 1 | Explorer maps, rooms and guardian spawning areas | A Parthenon variant can repeat because a weighted choice cannot enforce a one-use limit. The mod prevents special tridents from despawning. Structura adds Sharpness VII to template tridents and uses vanilla despawn rules. |
| [Better Witch Huts][witch] · 2 | Witch Huts, Witch Circles and black cat spawn tags | The mod extends logs and fences down to the terrain. Structura replaces only the support markers, so gaps can appear under the legs. |
| [YUNG’s Extras][extras] · 11 | 62 desert and swamp templates | Structura groups features into jigsaw structures, selects one template per placement and estimates frequency from rarity. For example, wells use nine templates with a combined placement frequency of 9/1200. The original mod also checks for sand and gaps under the well. |

Both [desert temples][desertplace] and [jungle temples][jungle] reject locations with a river or ocean biome **within 48 blocks at Y=120**. Structura keeps the spacing settings but skips this check, so temples can appear closer to shore.

The builder saves some details, including copper oxidation and seagrass, in each NBT template. These details repeat whenever the template appears. Processors using `minecraft:rule` can still vary with each placement. [Conversion notes](ARCHITECTURE.md)

## Choosing combat difficulty

Run one command from the repository root. Both replace `mydatapack.zip` on success. The last two columns describe each cave spider spawner in the mineshaft dungeon room.

| Build command | Guardians per monument spawn group | Spawn count per cycle | Minimum delay |
| --- | --- | --- | --- |
| `python3 tools/build.py` | 2–5 | 6 | 100 ticks |
| `python3 tools/build.py --no-difficulty-boost` | 1–3 | 4 | 200 ticks |

The flag skips [Structura’s difficulty adjustments](../tools/difficulty.py), including health and damage increases for supported mobs. It preserves the values produced by the individual builders, including changes such as Sharpness VII on monument tridents. Actual mob counts depend on spawn conditions and nearby entity limits.

## Datapack and plugin

- **Vanilla** uses the ZIP directly.
- **Paper and Folia** use the same data. Run `gradle -p paper build` with JDK 25 and Gradle 9 to embed the latest ZIP in the JAR. Choose difficulty at build time. To toggle groups or individual structures, edit the [plugin configuration](../paper/src/main/resources/config.yml) and restart the server.
- **Existing worlds** keep structures in previously generated chunks. Disabling one mineshaft variant can leave a gap in its biome if another enabled variant still replaces the same vanilla structure. Disable the entire group to restore vanilla mineshafts in new chunks. [Paper and Folia guide](../paper/README.md)

[dungeons]: https://github.com/YUNG-GANG/YUNGs-Better-Dungeons/blob/631719bfeca523773c01e10016b3361567c44a25/Common/src/main/java/com/yungnickyoung/minecraft/betterdungeons/world/structure/spider_dungeon/SpiderDungeonStructure.java
[mines]: https://github.com/YUNG-GANG/YUNGs-Better-Mineshafts/blob/89399904d42d059e31dd3e0bdf3ab7d3560fab8a/Common/src/main/java/com/yungnickyoung/minecraft/bettermineshafts/world/generator/BetterMineshaftGenerator.java
[desert]: https://github.com/YUNG-GANG/YUNGs-Better-Desert-Temples/blob/0b0f1e1c399dba1c9731946242f7e4ae9dec365a/Common/src/main/java/com/yungnickyoung/minecraft/betterdeserttemples/mixin/ServerPlayerTickMixin.java
[desertplace]: https://github.com/YUNG-GANG/YUNGs-Better-Desert-Temples/blob/0b0f1e1c399dba1c9731946242f7e4ae9dec365a/Common/src/main/java/com/yungnickyoung/minecraft/betterdeserttemples/world/placement/BetterDesertTemplePlacement.java
[jungle]: https://github.com/YUNG-GANG/YUNGs-Better-Jungle-Temples/blob/b4bd31d18ae8073221fdfddc29e1127372b12ac6/Common/src/main/java/com/yungnickyoung/minecraft/betterjungletemples/world/placement/BetterJungleTemplePlacement.java
[ocean]: https://github.com/YUNG-GANG/YUNGs-Better-Ocean-Monuments/blob/2174d15ed87ac9eb654dfd93dc3744d1288712df/Common/src/main/java/com/yungnickyoung/minecraft/betteroceanmonuments/mixin/PersistentTridentMixin.java
[witch]: https://github.com/YUNG-GANG/YUNGs-Better-Witch-Huts/blob/9dae4e7ab320c98fd5925d97e59b87c39f278483/Common/src/main/java/com/yungnickyoung/minecraft/betterwitchhuts/world/processor/LegProcessor.java
[extras]: https://github.com/YUNG-GANG/YUNGs-Extras/blob/33c1bde3dee72a310ca545544c1f0ce7aa48691f/Common/src/main/java/com/yungnickyoung/minecraft/yungsextras/world/feature/desert/DesertWellFeature.java
