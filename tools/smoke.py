"""Create a separate, disposable GameTest pack from the built ZIP."""
import json
from pathlib import Path
from zipfile import ZipFile
import sys

def create(source, target):
    with ZipFile(source) as pack, ZipFile(target, "x") as tests:
        meta = json.loads(pack.read("pack.mcmeta"))
        tests.writestr("pack.mcmeta", json.dumps({"pack": meta["pack"]}))
        groups = {}
        for entry in pack.infolist():
            name = entry.filename.split("/", 3)
            if len(name) == 4 and name[0] == "data" and name[2] == "structure" and entry.filename.endswith(".nbt"):
                groups.setdefault(name[1], []).append((entry.file_size, name[3][:-4]))
        assert len(groups) == 11
        for ns, entries in groups.items():
            template = ("baked/junction_with_portal" if ns == "betterstrongholds"
                        else sorted(entries)[len(entries) // 2][1])
            tests.writestr(f"data/portcheck/test_instance/{ns}.json", json.dumps({
                "type": "minecraft:function", "environment": "minecraft:default",
                "function": "minecraft:always_pass", "max_ticks": 5,
                "required": True, "setup_ticks": 1, "structure": ns + ":" + template
            }))

if __name__ == "__main__":
    create(Path(sys.argv[1]), Path(sys.argv[2]))
