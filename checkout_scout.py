#!/usr/bin/env python3
"""Find filename portability problems in Git snapshots and ZIP releases."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable

VERSION = "1.0.0"
DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])", re.I | re.ASCII)
INVALID = re.compile(r'[<>:"\\|?*\x00-\x1f]')
HINTS = {
    "alias": "Use one spelling per name. Check case, Unicode and trailing dots or spaces.",
    "bad-path": "Use relative paths without empty, dot or parent components.",
    "component-length": "Shorten this component to at most 255 UTF-16 code units.",
    "device": "Rename this Windows device name, including when it has an extension.",
    "duplicate": "Package each path only once.",
    "encoding": "Rename this path using valid UTF-8.",
    "file-directory": "Use separate names for the file and directory.",
    "git-directory": "Rename the .git component before distributing the tree.",
    "path-length": "Shorten this path to fit the selected relative path budget.",
    "trailing": "Remove the final space or period.",
    "windows-character": "Replace the control character or Windows-reserved punctuation.",
}


@dataclass(frozen=True, order=True)
class Finding:
    code: str
    paths: tuple[str, ...]

    def as_dict(self) -> dict:
        return {"code": self.code, "paths": list(self.paths), "hint": HINTS[self.code]}


def units(text: str) -> int:
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def folded(text: str) -> str:
    # A deliberately conservative policy, independent of the host filesystem.
    return unicodedata.normalize("NFC", text.rstrip(" .").casefold())


def scan(entries: Iterable[str], max_path: int = 0) -> tuple[int, list[Finding]]:
    """Scan slash-delimited paths. A trailing slash denotes an explicit directory."""
    findings: set[Finding] = set()
    # Keep both spellings and kinds per prefix. An explicit directory may also
    # occur as an implicit prefix in the very same ZIP.
    groups: dict[str, set[tuple[str, bool]]] = defaultdict(set)
    seen: set[str] = set()
    count = 0

    def flag(code: str, *paths: str) -> None:
        findings.add(Finding(code, tuple(sorted(set(paths)))))

    for entry in entries:
        count += 1
        directory = entry.endswith("/")
        path = entry[:-1] if directory else entry
        if entry in seen:
            flag("duplicate", entry)
        seen.add(entry)
        if any(0xD800 <= ord(c) <= 0xDFFF for c in path):
            flag("encoding", path)
        if max_path and units(path) > max_path:
            flag("path-length", path)
        parts = path.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            flag("bad-path", entry)
            continue

        actual = key = ""
        for i, part in enumerate(parts):
            actual = actual + "/" + part if i else part
            canonical = folded(part)
            key = key + "/" + canonical if i else canonical
            groups[key].add((actual, directory or i < len(parts) - 1))
            if INVALID.search(part):
                flag("windows-character", actual)
            if part.endswith((" ", ".")):
                flag("trailing", actual)
            if DEVICE.fullmatch(part.split(".", 1)[0].rstrip(" ")):
                flag("device", actual)
            if canonical == ".git":
                flag("git-directory", actual)
            if units(part) > 255:
                flag("component-length", actual)

    for names in groups.values():
        if len(names) < 2:
            continue
        code = "file-directory" if len({is_dir for _, is_dir in names}) > 1 else "alias"
        flag(code, *(path for path, _ in names))
    return count, sorted(findings)


def regressions(current: list[Finding], baseline: list[Finding]) -> list[Finding]:
    """Shrinking an existing collision is progress, not a new collision."""
    old = {}
    for f in baseline:
        members = set(f.paths)
        for name in members:
            old[f.code, name] = members
    return [f for f in current if not set(f.paths).issubset(old.get((f.code, f.paths[0]), ()))]


def git(repo: str, *args: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", repo, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0",
             "GIT_NO_LAZY_FETCH": "1"},
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise ValueError(detail or f"git {args[0]} failed (exit {result.returncode})")
    return result.stdout


def paths0(data: bytes) -> list[str]:
    if not data:
        return []
    if not data.endswith(b"\0"):
        raise ValueError("Expected NUL-terminated paths. Use git ls-files -z or git ls-tree -rz --name-only.")
    return data[:-1].decode("utf-8", "surrogateescape").split("\0")


def git_paths(repo: str, ref: str | None) -> list[str]:
    if ref is None:
        if git(repo, "rev-parse", "--is-bare-repository").strip() == b"true":
            raise ValueError("--staged needs a worktree. Use --ref in a bare repository.")
        if git(repo, "ls-files", "--unmerged", "-z", "--", ":/"):
            raise ValueError("Resolve unmerged index entries before checking the staged snapshot.")
        return paths0(git(repo, "ls-files", "--cached", "--full-name", "-z", "--", ":/"))
    if not ref or ref.startswith("-"):
        raise ValueError("Expected a Git revision, such as HEAD or origin/main.")
    tree = git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{tree}").strip().decode("ascii")
    return paths0(git(repo, "ls-tree", "-rz", "--full-tree", "--name-only", tree, "--"))


def inputs(args: argparse.Namespace) -> list[str]:
    if args.demo:
        return ["README.md", "Art/logo.png", "art/title.png", "audio/AUX.wav"]
    if args.paths0:
        return paths0(sys.stdin.buffer.read())
    if args.archive is not None:
        with zipfile.ZipFile(args.archive) as archive:
            return [member.orig_filename for member in archive.infolist()]
    return git_paths(args.repo, None if args.staged else args.ref)


def quote(value: str) -> str:
    # One visible line per finding, even for raw Git names with control bytes.
    return json.dumps(value, ensure_ascii=True).replace("##[", r"\u0023#[")


def positive(value: str) -> int:
    budget = int(value)
    if budget < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return budget


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--version", action="version", version="Checkout Scout " + VERSION)
    parser.add_argument("--repo", metavar="DIR", default=".", help="Git repository (default: current directory)")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--ref", default="HEAD", help="Git revision or tree (default: HEAD)")
    source.add_argument("--staged", action="store_true", help="read the complete Git index")
    source.add_argument("--zip", dest="archive", metavar="FILE", help="inspect ZIP member names without extraction")
    source.add_argument("--paths0", action="store_true", help="read NUL-delimited paths from stdin")
    source.add_argument("--demo", action="store_true", help="try four example paths (intentionally returns 1)")
    parser.add_argument("--base", metavar="REV", help="report only new problems relative to this Git revision")
    parser.add_argument("--max-path", type=positive, default=0, metavar="N",
                        help="optional relative path limit in UTF-16 code units")
    parser.add_argument("--json", action="store_true", help="emit a versioned JSON report")
    args = parser.parse_args(argv)
    try:
        if args.base is not None and (args.demo or args.paths0 or args.archive is not None):
            raise ValueError("--base requires a Git snapshot (--ref or --staged).")
        count, all_findings = scan(inputs(args), args.max_path)
        issues = all_findings
        if args.base is not None:
            _, old = scan(git_paths(args.repo, args.base), args.max_path)
            issues = regressions(all_findings, old)
    except (OSError, ValueError, zipfile.BadZipFile, NotImplementedError) as exc:
        if args.json:
            print(json.dumps({"schema": 1, "error": str(exc)}, ensure_ascii=True))
        else:
            print("Checkout Scout error: " + quote(str(exc)), file=sys.stderr)
        return 2

    ignored = len(all_findings) - len(issues)
    if args.json:
        print(json.dumps({"schema": 1, "entries": count, "suppressed": ignored,
                          "findings": [item.as_dict() for item in issues]}, ensure_ascii=True))
    else:
        for item in issues:
            print(f"[{item.code}] " + " <> ".join(map(quote, item.paths)))
            print("  " + HINTS[item.code])
        print(f"Checked {count} entries | {len(issues)} findings | {ignored} suppressed by baseline")
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
