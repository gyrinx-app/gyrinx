from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from django.conf import settings
from django.urls import reverse

DEMO_ROOT = Path(__file__).resolve().parent / "templates" / "designsystem" / "demos"
REACT_ROOT = (
    Path(__file__).resolve().parents[1] / "frontend" / "islands" / "gallery-examples"
)

_META = re.compile(r"^\{#\s*(title|note|layout)\s*:\s*(.*?)\s*#\}\s*$")
_ORDER = re.compile(r"^(\d+)[-_]")
_REACT_DEMO = re.compile(r"\d{2}-([a-z0-9]+(?:-[a-z0-9]+)*)")


@dataclass(frozen=True)
class Demo:
    slug: str

    title: str
    note: str
    layout: str

    template_name: str
    source: str
    react_example: str = ""

    @property
    def react_source(self) -> str:
        if not self.react_example:
            return ""
        return (REACT_ROOT / f"{self.react_example}.tsx").read_text().strip()

    @property
    def react_props(self) -> dict[str, str]:
        return {"example": self.react_example}

    def detail_url(
        self, component_slug: str, *, cotton_demo: str | None = None, code=False
    ) -> str:
        query = {}
        if code:
            query["source"] = self.slug
        if cotton_demo:
            query["cotton"] = cotton_demo
        return reverse(
            "designsystem:component",
            args=[component_slug],
            query=query,
            fragment=self.dom_id,
        )

    @property
    def dom_id(self) -> str:
        return f"demo-{self.slug}"


def _parse(path: Path, component_slug: str) -> Demo:
    raw = path.read_text()
    meta: dict[str, str] = {}
    lines = raw.splitlines()

    body_start = 0
    for i, line in enumerate(lines):
        if not line.strip():
            body_start = i + 1
            continue
        match = _META.match(line.strip())
        if not match:
            body_start = i
            break
        meta[match.group(1)] = match.group(2)
        body_start = i + 1

    slug = _ORDER.sub("", path.stem)
    example = f"{component_slug}/{slug}"
    return Demo(
        slug=slug,
        title=meta.get("title") or slug.replace("-", " ").capitalize(),
        note=meta.get("note", ""),
        layout=meta.get("layout", "row"),
        template_name=f"designsystem/demos/{component_slug}/{path.name}",
        source="\n".join(lines[body_start:]).strip(),
        react_example=example if (REACT_ROOT / f"{example}.tsx").is_file() else "",
    )


@cache
def _discover(component_slug: str) -> tuple[Demo, ...]:
    directory = DEMO_ROOT / component_slug
    if not directory.is_dir():
        return ()
    # Unnumbered TSX files pair with a template in _parse. Numbered files
    # share the template ordering without needing an empty Cotton example.
    paths = [*directory.glob("*.html"), *(REACT_ROOT / component_slug).glob("*.tsx")]
    demos = []
    for path in sorted(paths, key=lambda path: path.name):
        if path.suffix == ".html":
            demos.append(_parse(path, component_slug))
        elif match := _REACT_DEMO.fullmatch(path.stem):
            slug = match[1]
            demos.append(
                Demo(
                    slug=slug,
                    title=slug.replace("-", " ").capitalize(),
                    note="",
                    layout="col",
                    template_name="",
                    source="",
                    react_example=f"{component_slug}/{path.stem}",
                )
            )
    return tuple(demos)


def demos_for(component_slug: str) -> tuple[Demo, ...]:
    if settings.DEBUG:
        _discover.cache_clear()
    return _discover(component_slug)
