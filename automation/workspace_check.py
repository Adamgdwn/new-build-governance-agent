#!/usr/bin/env python3
"""Workspace check: list every Git repository on this computer and compare it
with the owner's register.

This is the check named in the Workspace And Client Structure Standard
(STD-ENG-026). It is read-only: it runs only local ``git`` read commands, never
fetches, and never changes a repository. Ahead and behind counts are therefore
as of each repository's last fetch.

The register is a small TOML file the owner keeps privately, outside this
repository, because it names real folders and clients. Its shape::

    code_root = "~/code"                    # optional; --root overrides it
    local_only = ["05. Business Builds/Employer", "08. Personal Projects"]
    no_git = ["~/OneDrive - Example"]       # folders that must hold no repository

    [[repo]]
    path = "03. Websites/example-site"      # relative to code_root
    tier = "private"                        # public | private | local

Without a register the check still lists every repository and its state.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

TIERS = ("public", "private", "local")

# Folders that are generated, so a repository is never inside them and walking
# them is slow. Matched by exact name.
SKIP_DIRS = frozenset(
    {
        "node_modules",
        ".venv",
        "venv",
        ".next",
        "dist",
        "build",
        "__pycache__",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        "graphify-out",
        ".playwright-mcp",
        ".turbo",
        ".cache",
    }
)
# Deep enough for scratch folders that mirror a document path several levels down.
DEFAULT_DEPTH = 8


@dataclass
class RepoState:
    path: str
    branch: str = ""
    remotes: list[str] = field(default_factory=list)
    uncommitted: int = 0
    unpushed: int = 0
    behind: int = 0
    error: str = ""


@dataclass
class Finding:
    kind: str
    path: str
    detail: str


@dataclass
class Register:
    code_root: Path | None = None
    repos: dict[str, str] = field(default_factory=dict)
    local_only: list[str] = field(default_factory=list)
    no_git: list[Path] = field(default_factory=list)


def _norm(rel: str) -> str:
    """Register and report paths use forward slashes on every platform."""
    return rel.replace("\\", "/").strip("/")


def load_register(path: Path) -> Register:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    register = Register()
    if data.get("code_root"):
        register.code_root = Path(str(data["code_root"])).expanduser()
    register.local_only = [_norm(str(item)) for item in data.get("local_only", [])]
    register.no_git = [Path(str(item)).expanduser() for item in data.get("no_git", [])]
    for entry in data.get("repo", []):
        rel = _norm(str(entry.get("path", "")))
        tier = str(entry.get("tier", "")).lower()
        if not rel:
            raise ValueError(f"{path}: a [[repo]] entry has no path")
        if tier not in TIERS:
            raise ValueError(f"{path}: {rel} has tier {tier!r}; use one of {', '.join(TIERS)}")
        register.repos[rel] = tier
    return register


def _is_link(path: Path) -> bool:
    """A symbolic link, or a Windows junction (``Path.is_junction``, Python 3.12+)."""
    return path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)())


def find_repositories(root: Path, max_depth: int = DEFAULT_DEPTH) -> list[Path]:
    """Return every folder under ``root`` holding ``.git`` (a folder or a
    worktree file), without descending into a repository or following links."""
    found: list[Path] = []
    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack:
        current, depth = stack.pop()
        if (current / ".git").exists():
            found.append(current)
            continue
        if depth >= max_depth:
            continue
        try:
            children = [
                child
                for child in current.iterdir()
                if child.is_dir() and not _is_link(child) and child.name not in SKIP_DIRS
            ]
        except OSError:
            continue
        stack.extend((child, depth + 1) for child in children)
    return sorted(found)


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout


def _parse_branch_line(line: str) -> tuple[str, int]:
    """Read the branch name and behind count from ``## main...origin/main [behind 2]``."""
    text = line[3:] if line.startswith("## ") else line
    behind = 0
    if "[" in text and text.endswith("]"):
        text, _, track = text.rpartition(" [")
        for part in track.rstrip("]").split(", "):
            if part.startswith("behind "):
                behind = int(part.split()[1])
    branch = text.split("...", 1)[0].removeprefix("No commits yet on ")
    return branch, behind


def inspect_repository(repo: Path, root: Path) -> RepoState:
    state = RepoState(path=_norm(os.path.relpath(repo, root)))
    try:
        status = _git(repo, "status", "--porcelain=v1", "--branch").splitlines()
        if status:
            state.branch, state.behind = _parse_branch_line(status[0])
            state.uncommitted = sum(1 for line in status[1:] if line.strip())
        remotes = _git(repo, "remote").split()
        state.remotes = sorted(set(remotes))
        # Commits on any local branch that no remote-tracking branch holds.
        # With no remote at all, every commit counts, which is what local-only
        # repositories expect; the tier rule below decides whether that matters.
        unpushed = _git(repo, "rev-list", "--count", "--branches", "--not", "--remotes")
        state.unpushed = int(unpushed.strip() or 0)
    except (RuntimeError, ValueError, OSError) as exc:
        state.error = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
    return state


def _under(rel: str, prefixes: list[str]) -> bool:
    return any(rel == prefix or rel.startswith(prefix + "/") for prefix in prefixes)


def compare(states: list[RepoState], register: Register) -> list[Finding]:
    findings: list[Finding] = []
    on_disk = {state.path: state for state in states}
    for state in states:
        if state.error:
            findings.append(Finding("unreadable", state.path, state.error))
            continue
        # An explicit entry wins over a local-only folder it sits in.
        tier = register.repos.get(state.path)
        if tier is None and _under(state.path, register.local_only):
            tier = "local"
        if tier is None:
            findings.append(Finding("not-in-register", state.path, "add it to the register"))
        elif tier == "local" and state.remotes:
            findings.append(
                Finding("unexpected-remote", state.path, f"tier is local but has {state.remotes}")
            )
        elif tier in ("public", "private") and not state.remotes:
            findings.append(Finding("missing-remote", state.path, f"tier is {tier}, no remote"))
        if state.uncommitted:
            findings.append(
                Finding("uncommitted", state.path, f"{state.uncommitted} changed or new files")
            )
        if state.remotes and state.unpushed:
            findings.append(Finding("unpushed", state.path, f"{state.unpushed} commits not pushed"))
    for rel in sorted(set(register.repos) - set(on_disk)):
        findings.append(Finding("missing-on-disk", rel, "in the register, not on this computer"))
    return findings


def check_no_git(paths: list[Path], max_depth: int) -> list[Finding]:
    findings = []
    for base in paths:
        if not base.exists():
            continue
        for repo in find_repositories(base, max_depth):
            findings.append(Finding("git-in-synced-folder", str(repo), "move it to the code root"))
    return findings


def run(root: Path, register: Register, max_depth: int) -> tuple[list[RepoState], list[Finding]]:
    states = [inspect_repository(repo, root) for repo in find_repositories(root, max_depth)]
    findings = compare(states, register) + check_no_git(register.no_git, max_depth + 2)
    return states, findings


def render_text(root: Path, states: list[RepoState], findings: list[Finding]) -> str:
    lines = [f"Workspace check: {root}", f"{len(states)} repositories", ""]
    for state in states:
        remote = ",".join(state.remotes) or "no remote"
        lines.append(
            f"  {state.path}  [{state.branch or '?'}; {remote}; "
            f"uncommitted {state.uncommitted}; unpushed {state.unpushed}; behind {state.behind}]"
        )
    lines.append("")
    if findings:
        lines.append(f"{len(findings)} differences:")
        lines.extend(f"  {f.kind}: {f.path} ({f.detail})" for f in findings)
    else:
        lines.append("No differences.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, help="code root to scan (default: register code_root)")
    parser.add_argument("--register", type=Path, help="private register TOML file")
    parser.add_argument("--depth", type=int, default=DEFAULT_DEPTH, help="folder depth to scan")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = parser.parse_args(argv)

    register = Register()
    if args.register:
        try:
            register = load_register(args.register)
        except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
            print(f"Cannot read the register: {exc}", file=sys.stderr)
            return 2
    root = args.root or register.code_root
    if root is None:
        print("Give --root, or set code_root in the register.", file=sys.stderr)
        return 2
    root = root.expanduser()
    if not root.is_dir():
        print(f"Not a folder: {root}", file=sys.stderr)
        return 2

    states, findings = run(root, register, args.depth)
    if args.json:
        payload = {
            "root": str(root),
            "repositories": [asdict(state) for state in states],
            "findings": [asdict(finding) for finding in findings],
        }
        print(json.dumps(payload, indent=2))
    else:
        print(render_text(root, states, findings))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
