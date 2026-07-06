import re
from pathlib import Path

_DIR = Path(__file__).parent
_VER = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


def _key(stem: str) -> tuple[int, int, int]:
    m = _VER.match(stem)
    return tuple(int(g) for g in m.groups()) if m else (-1, -1, -1)


def list_versions(name: str) -> list[str]:
    base = _DIR / name
    return sorted((p.stem for p in base.glob("v*.md") if _VER.match(p.stem)), key=_key)


def _strip_frontmatter(text: str) -> str:
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2].lstrip("\n")
    return text


def load_prompt(name: str, version: str = "latest", **variables) -> str:
    base = _DIR / name
    if version == "latest":
        versions = list_versions(name)
        if not versions:
            raise FileNotFoundError(f"No versions for prompt {name!r}")
        version = versions[-1]
    elif not version.startswith("v"):
        version = f"v{version}"
    text = _strip_frontmatter((base / f"{version}.md").read_text()).strip()
    return text.format(**variables) if variables else text
