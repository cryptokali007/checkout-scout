# Contributing to Checkout Scout

Start with a two-path example. If a report says that `assets` and `Assets` collide, the two names and the filesystem settings are enough. Keep private filenames, repository URLs, recordings and archive contents out of public reports.

## Reproduce a case

Build the smallest possible input in a temporary directory. This example checks a collision without writing either file to disk.

```python
from checkout_scout import scan

count, findings = scan(["Art/logo.png", "art/title.png"])
print(count, [item.as_dict() for item in findings])
```

Include the tool version, platform and relevant filesystem settings. Describe what the receiving system did. A conservative portability warning can be expected on a case-sensitive host.

If a report would expose confidential details, use GitHub's private vulnerability reporting option when available. Otherwise open a minimal issue asking for a private contact without attaching the details.

## Change a rule

1. Add a failing reproduction in `tests/test_checkout_scout.py`. Use an in-memory list or a synthetic Git index for conflicting names.
2. Keep the CLI runnable as a single file under Python 3.10+ with the standard library. Avoid changing project files or extracting archives.
3. Preserve existing JSON finding codes and exit meanings. Explain changes to the detection policy, the Unicode assumptions and any false-positive tradeoffs.
4. Run `python -m unittest discover -s tests -v` and `python checkout_scout.py --staged`. Include the actual command results and any untested platforms in the pull request.

## Review and release

The primary maintainer reviews reproductions, compatibility impact and the platform matrix. The CLI, action and Windows launcher ship together. A change to the version constant on main triggers publication of a new tag after tests and the pinned public examples pass. Existing versions are left untouched.

The release job packages tracked files, checks the ZIP with Checkout Scout, publishes SHA-256 hashes, then downloads the public assets again and checks them against the original build. If a release fails after publication, investigate the failed step before tagging another version. Use a new patch number for changed contents.
