"""Worldgen JSON overlay for Java 26.3 through 26.4.1."""
import json
from pathlib import Path
import shutil

OVERLAY = {"directory": "modern", "min_format": [121, 0], "max_format": [129, 0]}


def convert(obj):
    if isinstance(obj, list):
        return [convert(x) for x in obj]
    if not isinstance(obj, dict):
        return obj
    if "Name" in obj and obj.keys() <= {"Name", "Properties"}:
        if not obj.get("Properties"):
            return obj["Name"]
        return {"id": obj["Name"], "properties": obj["Properties"]}
    out = {key: convert(value) for key, value in obj.items()}
    if "minCount" in out and "maxCount" in out:
        low, high = out.pop("minCount"), out.pop("maxCount")
        out["count"] = low if low == high else {
            "type": "minecraft:uniform", "min_inclusive": low, "max_inclusive": high}
    return out


def apply(root):
    root = Path(root)
    dest = root / OVERLAY["directory"]
    if dest.exists():
        shutil.rmtree(dest)
    for kind in ("structure", "processor_list"):
        for path in root.glob(f"data/*/worldgen/{kind}/**/*.json"):
            old = json.loads(path.read_bytes())
            new = convert(old)
            if new != old:
                target = dest / path.relative_to(root)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps(new, indent=2) + "\n", encoding="utf-8")
    for path in root.glob("data/*/advancement/**/*.json"):
        original = json.loads(path.read_bytes())
        changed = False
        for criterion in original["criteria"].values():
            conditions = criterion.get("conditions", {})
            for key in ("player", "entity"):
                if isinstance(conditions.get(key), list):
                    condition, = conditions[key]
                    condition["type"] = condition.pop("condition")
                    predicate = condition["predicate"]
                    if "location" in predicate:
                        predicate["minecraft:location"] = predicate.pop("location")
                    conditions[key] = condition
                    changed = True
        if changed:
            target = dest / path.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(original, indent=2) + "\n", encoding="utf-8")
