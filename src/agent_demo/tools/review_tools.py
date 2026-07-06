"""Read-only repository tools the review agent uses to widen its view beyond a
diff hunk (e.g. confirm callers of a changed function, or check the rest of a
file). All access is scoped to a configured repo root; if none is set the tools
report that so the agent falls back to diff-only reasoning.
"""

from __future__ import annotations

import re
from pathlib import Path

from strands import tool

_MAX_CHARS = 20_000          # cap tool output so a huge file can't blow the context
_MAX_GREP_HITS = 50
_SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__", "dist", "build"}

_repo_root: Path | None = None


def set_repo_root(path: str | Path | None) -> None:
    """Point the review tools at a checked-out repo (or None for diff-only)."""
    global _repo_root
    _repo_root = Path(path).resolve() if path else None


def _resolve(path: str) -> Path | str:
    """Resolve ``path`` under the repo root, refusing escapes. Returns the Path
    on success, or an error string the tool should return verbatim."""
    if _repo_root is None:
        return "No repository context available — review from the diff alone."
    target = (_repo_root / path).resolve()
    try:
        target.relative_to(_repo_root)
    except ValueError:
        return f"Refusing to access {path!r}: outside the repository root."
    return target


@tool
def read_file(path: str, start_line: int | None = None, end_line: int | None = None) -> str:
    """Read a file (or a line range of it) from the repository under review.

    Use this to see the code surrounding a diff hunk — the rest of a changed
    function, a type definition, or a referenced file.

    Args:
        path: Repo-relative path, e.g. "src/routes/users.ts".
        start_line: First 1-indexed line to return (optional).
        end_line: Last 1-indexed line to return, inclusive (optional).
    """
    resolved = _resolve(path)
    if isinstance(resolved, str):
        return resolved
    if not resolved.is_file():
        return f"No such file: {path}"
    try:
        lines = resolved.read_text(errors="replace").splitlines()
    except OSError as exc:
        return f"Could not read {path}: {exc}"

    lo = (start_line - 1) if start_line else 0
    hi = end_line if end_line else len(lines)
    lo = max(lo, 0)
    selected = lines[lo:hi]
    numbered = "\n".join(f"{lo + i + 1}\t{line}" for i, line in enumerate(selected))
    return numbered[:_MAX_CHARS] if numbered else f"{path} is empty or range is out of bounds."


@tool
def grep(pattern: str, path: str | None = None) -> str:
    """Search the repository for a regular-expression pattern.

    Use this to find callers of a changed function, other usages of a value, or
    every place a suspicious string appears.

    Args:
        pattern: A Python regular expression.
        path: Optional repo-relative subdirectory or file to limit the search.
    """
    root = _resolve(path) if path else _resolve(".")
    if isinstance(root, str):
        return root
    try:
        regex = re.compile(pattern)
    except re.error as exc:
        return f"Invalid regex {pattern!r}: {exc}"

    files = [root] if root.is_file() else (
        p for p in root.rglob("*")
        if p.is_file() and not any(part in _SKIP_DIRS for part in p.relative_to(_repo_root).parts)
    )

    hits: list[str] = []
    for file in files:
        try:
            text = file.read_text(errors="replace")
        except OSError:
            continue
        rel = file.relative_to(_repo_root)
        for lineno, line in enumerate(text.splitlines(), start=1):
            if regex.search(line):
                hits.append(f"{rel}:{lineno}: {line.strip()[:200]}")
                if len(hits) >= _MAX_GREP_HITS:
                    hits.append(f"... (stopped at {_MAX_GREP_HITS} matches)")
                    return "\n".join(hits)
    return "\n".join(hits) if hits else f"No matches for {pattern!r}."


@tool
def list_dir(path: str = ".") -> str:
    """List the entries in a repository directory.

    Args:
        path: Repo-relative directory (defaults to the repo root).
    """
    resolved = _resolve(path)
    if isinstance(resolved, str):
        return resolved
    if not resolved.is_dir():
        return f"Not a directory: {path}"
    entries = sorted(
        f"{p.name}/" if p.is_dir() else p.name
        for p in resolved.iterdir()
        if p.name not in _SKIP_DIRS
    )
    return "\n".join(entries) if entries else f"{path} is empty."
