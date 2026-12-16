"""Opt-in cross-check of pinned public trees. Only this example uses GitHub."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

CLI = Path(__file__).resolve().parents[1] / "checkout_scout.py"

# Public snapshots are inputs for testing, not an endorsement or adoption count.
SAMPLES = {
    "VoiceKey": ("0411aeabb37e1358fc158afd659f39d1e1b4bcab", 17),
    "YouCut-Local-Media-Studio": ("492040d3204098ebbb1be5d4b250ee18ff2133d4", 37),
    "hyperframes-production-portfolio": ("c10335e6fa553765673d0e42cc48624a3015b54f", 3),
    "kelpie-in-motion": ("2f3fdf279ccb1a6dcc7ff18411f273ff6cd9af9e", 23),
    "kelpie-the-shape-of-patience": ("688268432a907d5a05d80f6e9a029269903afb80", 39),
    "the-memory-between": ("d5b2ae7372a8c0eae9041fe0304bb7c9174aeab3", 72),
    "the-shape-of-remembering": ("3c5830d7467dd80ca01f585af39881e0c526d71d", 64),
    "the-space-between": ("49827b2cd8ccdea85d6992b8a42d7a13728bfd4a", 39),
    "this-film-has-a-memory": ("9b1aa362e504969d43498d5dc4f5d2feaad880f1", 58),
}


def load_tree(name: str, sha: str, local: Path | None) -> list[str]:
    if local:
        payload = (local / f"{name}.json").read_bytes()
    else:
        endpoint = f"repos/cryptokali007/{name}/git/trees/{sha}?recursive=1"
        payload = subprocess.check_output(["gh", "api", endpoint])
    data = json.loads(payload)
    if data["truncated"] or data["sha"] != sha:
        raise ValueError(f"Incomplete or unexpected snapshot for {name}")
    return [item["path"] for item in data["tree"] if item["type"] != "tree"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--github", action="store_true", help="fetch nine public trees via an authenticated gh CLI")
    source.add_argument("--local", type=Path, help="read saved GitHub tree API responses as NAME.json")
    args = parser.parse_args()
    total = 0
    for name, (sha, expected) in SAMPLES.items():
        paths = load_tree(name, sha, args.local)
        raw = b"".join(path.encode("utf-8") + b"\0" for path in paths)
        result = subprocess.run([sys.executable, "-I", CLI, "--paths0", "--json"],
                                input=raw, stdout=subprocess.PIPE)
        report = json.loads(result.stdout)
        if result.returncode or report["entries"] != expected or report["findings"]:
            print(f"Unexpected report for {name}: {report}", file=sys.stderr)
            return 1
        print(f"{name} @ {sha[:12]} | {expected} entries | clean")
        total += expected
    print(f"Verified {len(SAMPLES)} trees and {total} entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
