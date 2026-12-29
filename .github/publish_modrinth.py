"""Publish the files attached to a GitHub Release."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

API = "https://api.modrinth.com/v2"
USER_AGENT = "Alexteens24/Structura (https://github.com/Alexteens24/Structura)"
GAME_VERSIONS = ["26.2", "26.3", "26.4", "26.4.1"]


def publish(project, asset, loaders, version, release, token):
    request = Request(f"{API}/project/{project}/version", headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=30) as response:
        versions = json.load(response)
    digest = hashlib.sha512(asset.read_bytes()).hexdigest()
    for existing in versions:
        if existing["version_number"] != version or set(existing["loaders"]) != set(loaders):
            continue
        if any(file["hashes"]["sha512"] == digest for file in existing["files"]):
            print(f"{asset.name} is already published on {project}")
            return
        raise SystemExit(f"{project} already has version {version} with a different file")

    title = release.get("name") or f"Structura {version}"
    variant = "Datapack" if loaders == ["datapack"] else "Paper / Folia"
    metadata = {
        "project_id": project,
        "name": f"{title} ({variant})",
        "version_number": version,
        "changelog": release.get("body") or "",
        "game_versions": GAME_VERSIONS,
        "loaders": loaders,
        "version_type": "beta" if release["prerelease"] else "release",
        "featured": False,
        "dependencies": [],
        "file_parts": ["artifact"],
        "primary_file": "artifact",
    }
    subprocess.run([
        "curl", "--fail-with-body", "--silent", "--show-error", "--max-time", "120",
        "--user-agent", USER_AGENT, "--header", f"Authorization: {token}",
        "--form-string", f"data={json.dumps(metadata)}",
        "--form", f"artifact=@{asset}",
        "--output", str(asset.parent / "modrinth-response.json"),
        f"{API}/version",
    ], check=True)
    result = json.loads((asset.parent / "modrinth-response.json").read_text())
    print(f"Published {asset.name} as Modrinth version {result['id']}")


def main():
    release = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["release"]
    tag = release["tag_name"]
    if not re.fullmatch(r"v?\d+\.\d+\.\d+(?:-[a-zA-Z0-9][a-zA-Z0-9.-]*)?", tag):
        raise SystemExit("Use a release tag like v1.0.0 or v1.0.0-beta.1")
    version = tag.removeprefix("v")
    token = os.environ.get("MODRINTH_TOKEN")
    if not token:
        raise SystemExit("Set the MODRINTH_TOKEN repository secret")

    project = os.environ.get("MODRINTH_PROJECT_ID", "")
    if not re.fullmatch(r"[a-zA-Z0-9]+", project):
        raise SystemExit("Set MODRINTH_PROJECT_ID to your Modrinth project ID")
    targets = [
        (f"Structura-{version}.zip", ["datapack"]),
        (f"Structura-{version}.jar", ["paper", "folia"]),
    ]

    with TemporaryDirectory() as directory:
        args = ["gh", "release", "download", tag, "--dir", directory]
        for name, _ in targets:
            args.extend(["--pattern", name])
        subprocess.run(args, check=True)
        for name, _ in targets:
            if not (Path(directory) / name).is_file():
                raise SystemExit(f"Attach {name} to the GitHub release")
        for name, loaders in targets:
            publish(project, Path(directory) / name, loaders, version, release, token)


if __name__ == "__main__":
    main()
