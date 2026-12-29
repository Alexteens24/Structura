# Structura - YUNG's Port · Paper 26.2, 26.3, 26.4 and 26.4.1 · Java 25

1. Stop the server and back up the world. Remove any standalone copy of this pack from the world's datapacks folder.
2. Copy Structura-1.0.0.jar to plugins/. The JAR includes the data pack.
3. Start Paper. Run /datapack list enabled and look for Structura/structures.
4. Edit plugins/Structura/config.yml and restart Paper. To configure before generating spawn, copy src/main/resources/config.yml there before first start.

All seven groups and 33 structures start enabled. Set a group's enabled flag to false to disable the entire group. Set an individual entry to false to disable just that structure. A group switch takes precedence. The config applies server-wide and affects newly generated chunks. Existing structures stay in place. Avoid /reload for world generation changes.

The plugin writes generated.zip inside its own directory at startup. Do not install that file separately. Disabled structures retain their registry IDs but have no eligible biomes. Removing a whole group restores vanilla generation where the pack previously replaced it. Individual biome variants of a mineshaft share a vanilla replacement, so disabling one variant can leave gaps until the whole group is disabled. Other packs can still override the same structure definitions.

## Build from the repository root

Run python3 tools/build.py, then gradle -p paper build with JDK 25 and Gradle 9. The build embeds mydatapack.zip and runs the configuration checks. Find the JAR under paper/build/libs/. See the parent LICENSE, COPYING and NOTICE.txt for the LGPL v3 terms and project credits.

## Folia

The same JAR declares Folia support. The bootstrap registers the pack during data pack discovery before gameplay. No region or entity tasks are scheduled. Use the same installation and restart steps as Paper.

## Upgrading from MyStructures

Stop the server and remove the old JAR. Copy plugins/MyStructures/config.yml to plugins/Structura/config.yml before starting the new plugin. Keep any existing Structura settings you want to retain.
