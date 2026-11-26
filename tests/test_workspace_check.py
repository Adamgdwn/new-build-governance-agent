import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "automation"))

import workspace_check

GIT_ID = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid"]


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *GIT_ID, "-C", str(repo), *args], check=True, capture_output=True)


def make_repo(path: Path, commit: bool = True) -> Path:
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    if commit:
        (path / "README.md").write_text("x\n", encoding="utf-8")
        git(path, "add", "README.md")
        git(path, "commit", "-q", "-m", "first")
    return path


def add_pushed_remote(repo: Path, bare: Path) -> None:
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True, capture_output=True)
    git(repo, "remote", "add", "origin", str(bare))
    git(repo, "push", "-q", "-u", "origin", "main")


class BranchLineTests(unittest.TestCase):
    def test_reads_branch_and_behind(self):
        cases = {
            "## main...origin/main [behind 2]": ("main", 2),
            "## main...origin/main [ahead 1, behind 3]": ("main", 3),
            "## feature": ("feature", 0),
            "## No commits yet on main": ("main", 0),
            "## main...origin/main [gone]": ("main", 0),
        }
        for line, expected in cases.items():
            with self.subTest(line=line):
                self.assertEqual(expected, workspace_check._parse_branch_line(line))


class RegisterTests(unittest.TestCase):
    def test_loads_and_normalises_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.toml"
            path.write_text(
                'code_root = "~/code"\n'
                'local_only = ["08. Personal\\\\"]\n'
                '[[repo]]\npath = "03. Websites\\\\site"\ntier = "Private"\n',
                encoding="utf-8",
            )
            register = workspace_check.load_register(path)
        self.assertEqual({"03. Websites/site": "private"}, register.repos)
        self.assertEqual(["08. Personal"], register.local_only)
        self.assertEqual(Path("~/code").expanduser(), register.code_root)

    def test_rejects_unknown_tier(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.toml"
            path.write_text('[[repo]]\npath = "a"\ntier = "shared"\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                workspace_check.load_register(path)


class ScanAndCompareTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve() / "code"
        self.root.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_finds_repositories_without_entering_them_or_generated_folders(self):
        outer = make_repo(self.root / "03. Websites" / "site")
        make_repo(outer / "vendor" / "inner")
        make_repo(self.root / "tool" / "node_modules" / "pkg", commit=False)
        found = workspace_check.find_repositories(self.root)
        self.assertEqual([outer], found)

    def test_depth_limit(self):
        make_repo(self.root / "a" / "b" / "c")
        self.assertEqual([], workspace_check.find_repositories(self.root, max_depth=2))
        self.assertEqual(1, len(workspace_check.find_repositories(self.root, max_depth=3)))

    def test_reports_each_kind_of_difference(self):
        shared = make_repo(self.root / "public-tool")
        add_pushed_remote(shared, self.root.parent / "public-tool.git")
        (shared / "new.txt").write_text("x\n", encoding="utf-8")
        git(shared, "add", "new.txt")
        git(shared, "commit", "-q", "-m", "second")
        (shared / "dirty.txt").write_text("x\n", encoding="utf-8")

        make_repo(self.root / "deploys")  # private tier, no remote
        local = make_repo(self.root / "local-thing")  # local tier, has a remote
        add_pushed_remote(local, self.root.parent / "local-thing.git")
        make_repo(self.root / "stray")  # not registered
        make_repo(self.root / "08. Personal" / "game")  # local by decision
        hosted = make_repo(self.root / "08. Personal" / "hosted-site")  # explicit entry wins
        add_pushed_remote(hosted, self.root.parent / "hosted-site.git")

        register = workspace_check.Register(
            repos={
                "public-tool": "public",
                "deploys": "private",
                "local-thing": "local",
                "gone": "public",
                "08. Personal/hosted-site": "private",
            },
            local_only=["08. Personal"],
        )
        _, findings = workspace_check.run(self.root, register, workspace_check.DEFAULT_DEPTH)
        got = {(f.kind, f.path) for f in findings}
        self.assertEqual(
            {
                ("unpushed", "public-tool"),
                ("uncommitted", "public-tool"),
                ("missing-remote", "deploys"),
                ("unexpected-remote", "local-thing"),
                ("not-in-register", "stray"),
                ("missing-on-disk", "gone"),
            },
            got,
        )

    def test_git_in_synced_folder_is_reported(self):
        synced = Path(self._tmp.name).resolve() / "OneDrive"
        make_repo(synced / "Docs" / "site", commit=False)
        register = workspace_check.Register(no_git=[synced])
        _, findings = workspace_check.run(self.root, register, workspace_check.DEFAULT_DEPTH)
        self.assertEqual(["git-in-synced-folder"], [f.kind for f in findings])

    def test_main_json_and_exit_codes(self):
        make_repo(self.root / "only")
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = workspace_check.main(["--root", str(self.root), "--json"])
        payload = json.loads(buffer.getvalue())
        self.assertEqual(1, code)  # no register, so the repository is not registered
        self.assertEqual("only", payload["repositories"][0]["path"])
        self.assertEqual("main", payload["repositories"][0]["branch"])

        register = Path(self._tmp.name) / "register.toml"
        register.write_text('[[repo]]\npath = "only"\ntier = "local"\n', encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            code = workspace_check.main(["--root", str(self.root), "--register", str(register)])
        self.assertEqual(0, code)

    def test_main_refuses_missing_root(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(2, workspace_check.main([]))


if __name__ == "__main__":
    unittest.main()
