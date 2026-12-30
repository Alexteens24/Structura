# Structura - YUNG's Port

An unofficial port of 11 structure mods by YUNGNICKYOUNG and contributors for Minecraft Java 26.2, 26.3, 26.4 and 26.4.1. No mod loader or YUNG's API required.

## Install

Back up your world and choose one option.

- **Vanilla** — Put `mydatapack.zip` in your world's `datapacks/` folder.
- **[Paper or Folia](paper/README.md)** — Put the JAR in `plugins/`. It includes the pack. Edit `plugins/Structura/config.yml` to toggle structures, then restart the server.

Run `/datapack list enabled` to check the pack. Structures generate in new chunks only.

## Build

Run these commands from the project root with Python 3.10+.

```sh
python3 tools/build.py
python3 tools/verify.py mydatapack.zip
```

The build replaces `mydatapack/`. By default Structura boosts spawners, hostile mobs and monster group sizes. Run `python3 tools/build.py --no-difficulty-boost` to skip that pass. The Paper build embeds whichever ZIP you built last.

[Comparison with the seven original mods](docs/MOD_COMPARISON.md) · [Conversion notes](docs/ARCHITECTURE.md)

[Credits](NOTICE.txt) · [LGPL v3](LICENSE) · [GPL v3](COPYING)

The pack includes Better Strongholds, Better Nether Fortresses, Bridges
and decorative ruins from Better End Island. See the
[port notes](docs/ARCHITECTURE.md#9-strongholds-nether-fortresses-bridges-and-end-island)
for differences from the original mods.
