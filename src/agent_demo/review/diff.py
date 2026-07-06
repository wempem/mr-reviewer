"""Pure diff-handling helpers (no LLM): load unified diffs from a file or a
directory of ``.diff`` files, split multi-file diffs, and render a diff for the
review prompt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_DIFF_GIT = re.compile(r"^diff --git ", re.MULTILINE)
_PLUS_PATH = re.compile(r"^\+\+\+ b/(.+)$", re.MULTILINE)
_GIT_PATHS = re.compile(r"^diff --git a/(.+?) b/(.+)$", re.MULTILINE)


@dataclass
class DiffFile:
    """One file's section of a unified diff."""

    path: str        # the b/ (new) path, or /dev/null for deletions
    raw: str         # the full text of this file's diff section

    @property
    def added_lines(self) -> list[str]:
        """Content of ``+`` lines (excluding the ``+++`` header)."""
        return [
            ln[1:]
            for ln in self.raw.splitlines()
            if ln.startswith("+") and not ln.startswith("+++")
        ]


def _path_of(section: str) -> str:
    m = _PLUS_PATH.search(section)
    if m and m.group(1) != "/dev/null":
        return m.group(1)
    m = _GIT_PATHS.search(section)
    if m:
        return m.group(2)
    return "unknown"


def split_diff(text: str) -> list[DiffFile]:
    """Split a (possibly multi-file) unified diff into per-file sections."""
    starts = [m.start() for m in _DIFF_GIT.finditer(text)]
    if not starts:
        stripped = text.strip()
        return [DiffFile(path=_path_of(text), raw=text)] if stripped else []
    bounds = starts + [len(text)]
    sections = []
    for i, start in enumerate(starts):
        raw = text[start:bounds[i + 1]].rstrip("\n") + "\n"
        sections.append(DiffFile(path=_path_of(raw), raw=raw))
    return sections


def read_diff_input(path: str | Path) -> str:
    """Read raw diff text from a single file or a directory of ``*.diff`` files."""
    p = Path(path)
    if p.is_dir():
        parts = [f.read_text() for f in sorted(p.glob("*.diff"))]
        if not parts:
            raise FileNotFoundError(f"No .diff files in directory: {p}")
        return "\n".join(parts)
    if p.is_file():
        return p.read_text()
    raise FileNotFoundError(f"No such diff file or directory: {p}")


def load_diffs(path: str | Path) -> list[DiffFile]:
    """Load a file/directory and split it into per-file diff sections."""
    return split_diff(read_diff_input(path))


def annotate_for_prompt(diff_text: str) -> str:
    """Wrap a diff with a short legend and file list for the review prompt.

    The unified-diff line prefixes (``+`` added, ``-`` removed, space = context)
    are the model's signal for introduced-vs-pre-existing; this just makes the
    scope explicit up front.
    """
    files = split_diff(diff_text)
    listing = "\n".join(f"  - {f.path}" for f in files) or "  (none)"
    return (
        "Review the following merge request diff. Files changed:\n"
        f"{listing}\n\n"
        "Unified diff (`+` = added/introduced, `-` = removed, space = unchanged "
        "context):\n\n"
        f"{diff_text.rstrip()}\n"
    )
