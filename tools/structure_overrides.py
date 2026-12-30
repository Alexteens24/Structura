"""Keep vanilla placement tags available to biome packs such as Terralith."""
import json
from pathlib import Path

# Java 26.2 structure types and placement stages.
REPLACEMENTS = {
    "monument": ("ocean_monument", "betteroceanmonuments"),
    "mineshaft": ("mineshaft", "bettermineshafts"),
    "mineshaft_mesa": ("mineshaft_mesa", "bettermineshafts"),
    "swamp_hut": ("swamp_hut", "betterwitchhuts"),
    "desert_pyramid": ("desert_pyramid", "betterdeserttemples"),
    "stronghold": ("stronghold", "betterstrongholds"),
    "fortress": ("nether_fortress", "betterfortresses"),
}


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def apply(out):
    data = Path(out) / "data"
    vanilla = data / "minecraft"
    for name, (tag, namespace) in REPLACEMENTS.items():
        shared = vanilla / "tags/worldgen/biome/has_structure" / (tag + ".json")
        shared.unlink(missing_ok=True)
        write_json(data / namespace / "tags/worldgen/biome/disabled.json",
                   {"replace": True, "values": []})
        write_json(vanilla / "worldgen/structure" / (name + ".json"), {
            **DEFINITIONS[name], "biomes": f"#{namespace}:disabled"
        })


DEFINITIONS = json.loads(Path(__file__).with_name("structures.json").read_text(encoding="utf-8"))
