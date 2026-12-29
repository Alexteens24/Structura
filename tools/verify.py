"""Check release contents, including compressed template data."""
import gzip
import json
import sys
import zipfile
from structure_overrides import REPLACEMENTS
from modern import OVERLAY, convert

NAMESPACES = set("""
minecraft betterdungeons betteroceanmonuments bettermineshafts betterwitchhuts
betterjungletemples betterdeserttemples yungsextras
""".split())
ROOT_FILES = {"pack.mcmeta", "LICENSE", "COPYING", "NOTICE.txt"}


def verify(path):
    seen = set()
    templates = 0
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or ROOT_FILES.difference(names):
            raise ValueError("Duplicate entries or missing metadata")
        meta = json.loads(archive.read("pack.mcmeta"))
        if (meta.get("overlays") != {"entries": [OVERLAY]}
                or meta["pack"]["min_format"] != [107, 1]
                or meta["pack"]["max_format"] != OVERLAY["max_format"]):
            raise ValueError("Incorrect pack format or overlay")
        for name in names:
            data = archive.read(name)
            if name not in ROOT_FILES:
                parts = name.removeprefix("modern/").split("/")
                if len(parts) < 4 or parts[0] != "data" or ".." in parts:
                    raise ValueError(name)
                seen.add(parts[1])
            if name.endswith(".nbt"):
                data = gzip.decompress(data)
                if not data.startswith(b"\x0a"):
                    raise ValueError(name)
                templates += 1
            elif name.endswith((".json", ".mcmeta")):
                obj = json.loads(data)
                if name.startswith("modern/") and name[7:] not in names:
                    raise ValueError(f"Orphan overlay: {name}")
                if name.startswith("data/") and ("/worldgen/processor_list/" in name
                                                  or "/worldgen/structure/" in name):
                    updated = convert(obj)
                    if obj != updated and json.loads(archive.read("modern/" + name)) != updated:
                        raise ValueError(f"Incorrect modern worldgen: {name}")
                if name.startswith("data/") and "/advancement/" in name:
                    for key, rule in obj["criteria"].items():
                        for field, value in rule.get("conditions", {}).items():
                            if field in ("player", "entity") and isinstance(value, list):
                                modern = json.loads(archive.read("modern/" + name))
                                if modern["criteria"][key]["conditions"][field]["type"] != "minecraft:entity_properties":
                                    raise ValueError(name)
            elif name not in ROOT_FILES:
                raise ValueError(name)
            if any(token in data.lower() for token in (b"dungeons_arise", b"idas:")):
                raise ValueError(f"Unexpected dependency in {name}")
        if seen != NAMESPACES or not templates:
            raise ValueError(f"Check namespaces and templates: {seen}")
        if any(n.startswith("data/minecraft/tags/worldgen/biome/has_structure/") for n in names):
            raise ValueError("Shared biome tags must remain untouched")
        expected = {name: ns for name, (_, ns) in REPLACEMENTS.items()}
        expected["jungle_pyramid"] = "betterjungletemples"
        for name, ns in expected.items():
            definition = json.loads(archive.read(f"data/minecraft/worldgen/structure/{name}.json"))
            tag = json.loads(archive.read(f"data/{ns}/tags/worldgen/biome/disabled.json"))
            if definition["biomes"] != f"#{ns}:disabled" or tag != {"replace": True, "values": []}:
                raise ValueError(f"Invalid placement override for {name}")
    print(f"{path}: {len(names)} files, {templates} templates, checks passed")


if __name__ == "__main__":
    for filename in sys.argv[1:] or ["mydatapack.zip"]:
        verify(filename)
