"""Run with python -m unittest discover -s tests -v. No third-party packages."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

import checkout_scout as scout


def run_cli(*args, data=b""):
    return subprocess.run([sys.executable, scout.__file__, *args], input=data, capture_output=True)


class PolicyTests(unittest.TestCase):
    def findings(self, *paths, limit=0):
        return [(item.code, item.paths) for item in scout.scan(paths, limit)[1]]

    def test_common_names_are_portable(self):
        self.assertEqual(self.findings("CONTEXT", "auxiliary.wav", "模型/a.png", "COM10", ".gitignore"), [])

    def test_windows_devices_inside_directories(self):
        for name in ["com1", "LPT².log", "aUx .wav", "PRN.tar.gz", "NUL", "CON", "CONOUT$"]:
            with self.subTest(name=name):
                self.assertEqual(self.findings(f"data/{name}/ok"), [("device", (f"data/{name}",))])

    def test_windows_punctuation_and_control_characters(self):
        for char in '<>:"\\|?*\t\n\x1f':
            self.assertEqual(self.findings("x" + char)[0][0], "windows-character")

    def test_trailing_dots_and_spaces(self):
        self.assertEqual(self.findings("Clip. ", "clip"), [
            ("alias", ("Clip. ", "clip")), ("trailing", ("Clip. ",))])

    def test_case_only_directory_aliases_even_with_different_children(self):
        self.assertEqual(self.findings("Shots/1", "shots/2"), [("alias", ("Shots", "shots"))])

    def test_unicode_normalization_does_not_depend_on_host(self):
        self.assertEqual(self.findings("é.png", "e\u0301.png"), [("alias", ("e\u0301.png", "é.png"))])

    def test_file_masks_a_directory(self):
        self.assertEqual(self.findings("Audio", "audio/take.wav"), [("file-directory", ("Audio", "audio"))])

    def test_duplicate_entry_is_distinct_from_an_implied_directory(self):
        self.assertEqual(self.findings("assets/", "assets/a", "assets/a"), [("duplicate", ("assets/a",))])

    def test_malformed_relative_paths(self):
        for name in ["", ".", "../file", "a//b", "/archive", "a/./b", "a//"]:
            self.assertEqual(self.findings(name), [("bad-path", (name,))])

    def test_git_metadata(self):
        self.assertEqual(self.findings("src/.GIT/config"), [("git-directory", ("src/.GIT",))])

    def test_utf16_component_and_path_boundaries(self):
        self.assertEqual(self.findings("😀" * 127 + "x"), [])
        self.assertEqual(self.findings("😀" * 128)[0][0], "component-length")
        self.assertEqual(self.findings("a/😀", limit=4), [])
        self.assertEqual(self.findings("a/😀", limit=3), [("path-length", ("a/😀",))])

    def test_order_independence_and_one_report_per_invalid_directory(self):
        paths = ["CON/a", "CON/b", "café", "CAFÉ", "bad|name"]
        count, problems = scout.scan(paths)
        self.assertEqual((count, problems), scout.scan(reversed(paths)))
        self.assertEqual([f.code for f in problems], ["alias", "device", "windows-character"])

    def test_baseline_accepts_smaller_group_and_flags_new_member(self):
        old = scout.scan(["AA", "Aa", "aA"])[1]
        self.assertFalse(scout.regressions(scout.scan(["Aa", "aA"])[1], old))
        self.assertTrue(scout.regressions(scout.scan(["Aa", "aa"])[1], old))


class InterfaceTests(unittest.TestCase):
    def test_demo_exit_and_json_contract(self):
        r = run_cli("--demo", "--json")
        self.assertEqual(r.returncode, 1)
        report = json.loads(r.stdout)
        self.assertEqual((report["schema"], report["entries"], report["suppressed"]), (1, 4, 0))
        self.assertEqual([f["code"] for f in report["findings"]], ["alias", "device"])

    def test_paths0_preserves_non_utf8_and_escaped_newlines(self):
        r = run_cli("--paths0", "--json", data=b"bad\xff\0line\nbreak\0")
        self.assertEqual(r.returncode, 1)
        report = json.loads(r.stdout)
        self.assertEqual([f["code"] for f in report["findings"]], ["encoding", "windows-character"])
        self.assertEqual(report["findings"][0]["paths"][0].encode("utf-8", "surrogateescape"), b"bad\xff")

    def test_text_keeps_control_characters_off_the_terminal(self):
        r = run_cli("--paths0", data=b"oops\n::warning::text\x1b##[error]\0")
        self.assertEqual(r.returncode, 1)
        self.assertNotIn(b"\x1b", r.stdout)
        self.assertNotIn(b"##[", r.stdout)
        self.assertNotIn(b"\n::", r.stdout)

    def test_empty_and_truncated_streams(self):
        self.assertEqual(run_cli("--paths0").returncode, 0)
        r = run_cli("--paths0", "--json", data=b"unterminated")
        self.assertEqual(r.returncode, 2)
        self.assertIn("error", json.loads(r.stdout))

    def test_bad_options_and_revision(self):
        for args in [("--demo", "--base", "HEAD"), ("--ref=-h",), ("--max-path", "0"),
                     ("--zip", "a", "--staged"), ("--ref", "no-such-ref-91348")]:
            with self.subTest(args=args):
                self.assertEqual(run_cli(*args).returncode, 2)

    def test_zip_names_are_checked_without_writing_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "example.zip"
            with zipfile.ZipFile(path, "w") as archive:
                for member in ["art/", "art/image", "Art/title", "aux.txt", "../outside"]:
                    archive.writestr(member, b"fixture")
            r = run_cli("--zip", str(path), "--json")
            self.assertEqual(r.returncode, 1)
            self.assertEqual([f["code"] for f in json.loads(r.stdout)["findings"]],
                             ["alias", "bad-path", "device"])
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_invalid_archive_returns_input_error(self):
        r = run_cli("--zip", __file__, "--json")
        self.assertEqual(r.returncode, 2)
        self.assertIn("error", json.loads(r.stdout))


class GitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "a repo with spaces"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "core.ignorecase", "false")
        (self.repo / "notes.txt").write_text("hello", encoding="utf-8")
        self.git("add", "notes.txt")
        self.git("commit", "-qm", "fixture")
        self.oid = self.git("rev-parse", "HEAD:notes.txt").strip().decode()

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                                        "-c", "commit.gpgsign=false", "-C", self.repo, *args])

    def add_index(self, name):
        # Populate the index directly. Never create an invalid name on disk.
        self.git("update-index", "--add", "--cacheinfo", "100644", self.oid, name)

    def test_index_vs_ref_from_nested_directory(self):
        self.add_index("Other/one")
        self.add_index("other/two")
        subdir = self.repo / "nested"
        subdir.mkdir()
        self.assertEqual(run_cli("--repo", str(subdir)).returncode, 0)
        r = run_cli("--repo", str(subdir), "--staged", "--json")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(r.stdout)["findings"][0]["paths"], ["Other", "other"])
        self.assertFalse((self.repo / "Other").exists())

    def test_baseline_includes_unchanged_collision_partners(self):
        self.add_index("Assets/one")
        self.add_index("assets/two")
        self.git("commit", "-qm", "old problem")
        r = run_cli("--repo", str(self.repo), "--staged", "--base", "HEAD", "--json")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["suppressed"], 1)
        self.add_index("NOTES.txt")
        r = run_cli("--repo", str(self.repo), "--staged", "--base", "HEAD", "--json")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(r.stdout)["findings"][0]["paths"], ["NOTES.txt", "notes.txt"])

    def test_bare_tree_and_bad_index_request(self):
        bare = self.repo.parent / "bare.git"
        self.git("clone", "--quiet", "--bare", str(self.repo), str(bare))
        self.assertEqual(run_cli("--repo", str(bare)).returncode, 0)
        self.assertEqual(run_cli("--repo", str(bare), "--staged").returncode, 2)

    def test_unmerged_index_is_an_input_error(self):
        record = f"100644 {self.oid} 1\tconflict\n100644 {self.oid} 2\tconflict\n"
        subprocess.run(["git", "-C", self.repo, "update-index", "--index-info"],
                       input=record.encode(), check=True)
        r = run_cli("--repo", str(self.repo), "--staged", "--json")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unmerged", json.loads(r.stdout)["error"])


if __name__ == "__main__":
    unittest.main()
