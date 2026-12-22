# Checkout Scout

[![Checks](https://github.com/cryptokali007/checkout-scout/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/cryptokali007/checkout-scout/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/cryptokali007/checkout-scout)](https://github.com/cryptokali007/checkout-scout/releases/latest)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

**Catch filename collisions before a release reaches someone else's filesystem.**

One contributor adds `Art/logo.png`. Another adds `art/title.png`. Linux can keep both directories. A case-insensitive checkout can merge them even though the two filenames differ. Checkout Scout checks every directory component, including the paths that never appear in a pull request's list of changed files.

[Download the CLI](https://github.com/cryptokali007/checkout-scout/releases/latest/download/checkout_scout.py) · [Windows bundle and checksums](https://github.com/cryptokali007/checkout-scout/releases/latest) · [Report a case](https://github.com/cryptokali007/checkout-scout/issues/new/choose)

## Try it in 15 seconds

Use Python 3.10 or later. There are no packages to install. Only repository scans need Git. The demo deliberately returns exit code 1.

```console
$ python checkout_scout.py --demo
[alias] "Art" <> "art"
  Use one spelling per name. Check case, Unicode and trailing dots or spaces.
[device] "audio/AUX.wav"
  Rename this Windows device name, including when it has an extension.
Checked 4 entries | 2 findings | 0 suppressed by baseline
```

On Windows, extract the release ZIP and drop a Git folder or a ZIP onto **Check.cmd**. In PowerShell you can also use `py -3` in place of `python`.

## Pick the snapshot

| What you want to check | Command |
| --- | --- |
| Last commit in this repository | `python checkout_scout.py` |
| Another repository, including a bare clone | `python checkout_scout.py --repo ../project --ref HEAD` |
| Everything staged for the next commit | `python checkout_scout.py --staged` |
| Only regressions since the last commit | `python checkout_scout.py --staged --base HEAD` |
| A release without extracting its contents | `python checkout_scout.py --zip release.zip` |
| A relative path budget for a downstream build | `python checkout_scout.py --max-path 180 --json` |

The default reads **HEAD**. Untracked files and unstaged changes stay out of the report. Run from anywhere inside a worktree or supply `--repo`. Fetch both revisions locally before comparing them.

A baseline compares **two complete snapshots**. An old `README.md` colliding with a new `readme.md` is a new finding even when only one path changed. An existing collision group can shrink without failing the check. New members still fail it.

## Read a report before fixing a release

The built-in demo generates a machine-readable report.

```bash
python checkout_scout.py --demo --json
```

The demo exits with status `1` because it intentionally finds problems. The
report has schema version `1`, four entries and two findings. The `alias`
finding identifies `Art` and `art` as competing spellings. The `device` finding
identifies `audio/AUX.wav` as a Windows device name. Choose one directory
spelling and rename the file before making the release.

In an existing repository, compare the staged tree with the last commit.

```bash
python checkout_scout.py --staged --base HEAD --json
```

This keeps unchanged paths in the comparison so a newly added name can be
checked against an existing one. Use the exit code to distinguish a finding
from an input error, then read each finding's `paths` and `hint` fields.

## Use in GitHub Actions

Run on Linux so an incompatible filename can reach the checker. This job compares the proposed merge tree with the target branch. Remove `base` to report every finding.

```yaml
name: Portable filenames
on: pull_request
permissions:
  contents: read
jobs:
  paths:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: cryptokali007/checkout-scout@v1.0.0
        with:
          base: ${{ github.event.pull_request.base.sha }}
```

The action needs Bash, Git and `python` 3.10+ on the runner. It also accepts `ref`, `max-path`, or `archive` for a ZIP. Use `archive` without `ref` or `base`. For a fixed build, pin both actions to full commit SHAs.

## Automate locally

For raw filenames, use a byte-preserving pipe such as Bash. Include the whole snapshot so unchanged collision partners stay visible.

```bash
set -o pipefail
git ls-files -z | python checkout_scout.py --paths0 --json
```

| Exit | Meaning |
| --- | --- |
| `0` | No reportable findings |
| `1` | At least one finding |
| `2` | Input, Git, archive or argument error |

JSON schema 1 returns `entries`, `suppressed` and a sorted `findings` array. Each finding includes a stable `code`, a list of affected `paths` and a repair `hint`. Input failures in JSON mode return `error`. Invalid command syntax uses the standard argparse error on stderr. Invalid UTF-8 bytes from Git use Python's surrogate escape convention.

## What the checks cover

- **Names that collide** after Unicode NFC normalization, case folding or removal of trailing dots and spaces. Includes file versus directory conflicts and differently spelled parent folders.
- **Windows names** with device stems such as `NUL.txt` and `COM¹`, reserved punctuation, control characters, final spaces or periods, or components over 255 UTF-16 code units.
- **Archive structure** including duplicate members, absolute or dot components, and `.git` names. ZIP entries count explicit directories. The scanner reads the directory listing without extracting members.
- **Optional length budget** measured in UTF-16 code units including relative separators. Allow room for your installation directory.

The rules are deliberately conservative. Case sensitivity, Unicode versions, mounted volumes, long path settings and extractor behavior vary. A filename scan cannot certify archive integrity. It skips file contents, symlink targets and submodule contents. Use it alongside real platform builds. The CLI has no telemetry and requires no account. Git commands use the local Git installation and configuration.

## Evidence and maintenance

[The test suite](tests/test_checkout_scout.py) builds real Git indexes, a bare repository, malformed inputs and synthetic ZIPs. [The public sample check](scripts/check_samples.py) covers 352 tracked entries across nine pinned snapshots, including Windows software and film source trees. Each revision is fixed so a later rename cannot silently change the test.

```bash
python -m unittest discover -s tests -v
# Optional online example using an authenticated GitHub CLI
python -I scripts/check_samples.py --github
```

Created and maintained by [WiseDegen (@cryptokali007)](https://github.com/cryptokali007). [Contributing](CONTRIBUTING.md) covers reproductions, review and releases. [MIT license](LICENSE).

Reference material includes [Win32 naming conventions](https://learn.microsoft.com/windows/win32/fileio/naming-a-file), [git ls-tree](https://git-scm.com/docs/git-ls-tree) and [git ls-files](https://git-scm.com/docs/git-ls-files).
