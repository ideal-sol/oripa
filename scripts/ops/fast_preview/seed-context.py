#!/usr/bin/env python3
"""Export the dependency inputs of two reviewed commits into an empty build context."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
for argument in ("platform_git", "platform_sha", "site_git", "site_sha", "destination"):
    parser.add_argument(argument)
args = parser.parse_args()
root = Path(args.destination)
root.mkdir(mode=0o700)
for name, git_dir, sha in (("platform", args.platform_git, args.platform_sha),
                           ("site", args.site_git, args.site_sha)):
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("expected reviewed commit SHA")
    git = ["git", "--no-replace-objects", "--git-dir", git_dir]
    paths = subprocess.check_output([*git, "ls-tree", "-rz", sha]).split(b"\0")
    for entry in filter(None, paths):
        metadata, raw_path = entry.split(b"\t", 1)
        path = Path(raw_path.decode())
        selected = str(path) in ("package.json", "pnpm-workspace.yaml", "pnpm-lock.yaml")
        if name == "platform":
            selected |= path.match("apps/*/package.json") or path.match("packages/*/package.json")
        else:
            selected |= path.parts[:2] == ("vendor", "oripa") and path.suffix == ".tgz"
        if not selected:
            continue
        mode, kind, blob = metadata.decode().split()
        if (mode not in ("100644", "100755") or kind != "blob" or
                path.is_absolute() or ".." in path.parts):
            raise ValueError("unsafe seed input")
        out = root / name / path
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("xb") as stream:
            subprocess.run([*git, "cat-file", "blob", blob], check=True, stdout=stream)
shutil.copyfile(Path(__file__).with_name("Node.Containerfile"), root / "Containerfile")
