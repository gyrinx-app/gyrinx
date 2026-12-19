from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cache, lru_cache
from pathlib import Path
from typing import TypedDict

import django_cotton_ui
from django.conf import settings

KIT_TEMPLATES = (
    Path(django_cotton_ui.__file__).resolve().parent / "templates" / "cotton"
)
UI_ROOT = KIT_TEMPLATES / "ui"

LOCAL_ROOT = Path(settings.BASE_DIR) / "n26" / "core" / "templates" / "cotton"

LOCAL_UI_ROOT = LOCAL_ROOT / "ui"

ROOTS = (LOCAL_UI_ROOT, LOCAL_ROOT, UI_ROOT)

_CVARS = re.compile(r"<c-vars\b(.*?)/>", re.DOTALL)
_COMMENT = re.compile(r"\{%\s*comment\s*%\}(.*?)\{%\s*endcomment\s*%\}", re.DOTALL)
_PLACEHOLDER = re.compile(r"\{\{\s*([a-z_][a-z0-9_]*)\s*\}\}", re.IGNORECASE)

_WITH = re.compile(r"\{%\s*with\s+([^%]*?)%\}")
_WITH_NAME = re.compile(r"([a-z_][a-z0-9_]*)\s*=", re.IGNORECASE)
_FOR = re.compile(r"\{%\s*for\s+(.+?)\s+in\s", re.DOTALL)

_NOT_SLOTS = {"attrs", "class", "slot"}


@dataclass(frozen=True)
class Prop:
    name: str
    default: str

    dynamic: bool

    @property
    def is_flag(self) -> bool:
        return self.default == ""

    @property
    def choices(self) -> tuple[str, ...]:
        if not (self.dynamic and self.default.startswith("{")):
            return ()
        keys: list[str] = []
        depth = 0
        for match in re.finditer(r"['\"]([\w-]+)['\"]\s*(:)|([{}\[\]])", self.default):
            if bracket := match.group(3):
                depth += 1 if bracket in "{[" else -1
            elif match.group(2) and depth == 1:
                keys.append(match.group(1))
        return tuple(dict.fromkeys(keys))


@dataclass(frozen=True)
class ComponentApi:
    path: Path
    props: tuple[Prop, ...]
    doc: str
    slots: tuple[str, ...]

    @property
    def is_local(self) -> bool:
        return self.path.is_relative_to(LOCAL_ROOT)

    @property
    def source_label(self) -> str:
        root = LOCAL_ROOT if self.is_local else UI_ROOT
        return str(self.path.relative_to(root))

    @property
    def enums(self) -> dict[str, tuple[str, ...]]:
        selectors = [
            p
            for p in self.props
            if not p.is_flag and p.default not in {"True", "False"}
        ]
        found: dict[str, tuple[str, ...]] = {}
        for prop in self.props:
            choices = prop.choices
            if not choices:
                continue
            for selector in selectors:
                if selector.name != prop.name and selector.default in choices:
                    found.setdefault(selector.name, choices)
                    break
        return found


def _split_attributes(text: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    i, n = 0, len(text)
    while i < n:
        if not (text[i].isalpha() or text[i] in ":_"):
            i += 1
            continue
        start = i
        while i < n and (text[i].isalnum() or text[i] in ":_-."):
            i += 1
        name = text[start:i]
        while i < n and text[i].isspace():
            i += 1
        if i < n and text[i] == "=":
            i += 1
            while i < n and text[i].isspace():
                i += 1
            if i < n and text[i] in "\"'":
                quote = text[i]
                i += 1
                value_start = i
                while i < n and text[i] != quote:
                    i += 1
                pairs.append((name, text[value_start:i]))
                i += 1
                continue
            value_start = i
            while i < n and not text[i].isspace():
                i += 1
            pairs.append((name, text[value_start:i]))
            continue
        pairs.append((name, ""))
    return pairs


def _normalise(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


@cache
def _read(relative: str) -> ComponentApi | None:
    path = next(
        (root / relative for root in ROOTS if (root / relative).is_file()), None
    )
    if path is None:
        return None
    raw = path.read_text()

    props: list[Prop] = []
    if match := _CVARS.search(raw):
        for name, value in _split_attributes(_COMMENT.sub("", match.group(1))):
            dynamic = name.startswith(":")
            props.append(
                Prop(name=name.lstrip(":"), default=_normalise(value), dynamic=dynamic)
            )

    doc = ""
    if match := _COMMENT.search(raw):
        doc = "\n".join(line.strip() for line in match.group(1).strip().splitlines())

    body = raw[match.end() :] if (match := _CVARS.search(raw)) else raw
    local = {
        name for block in _WITH.findall(body) for name in _WITH_NAME.findall(block)
    } | {
        target.strip()
        for targets in _FOR.findall(body)
        for target in targets.split(",")
        if target.strip().isidentifier()
    }
    declared = {p.name for p in props} | _NOT_SLOTS | local
    slots = tuple(
        sorted({n for n in _PLACEHOLDER.findall(body) if n not in declared}),
    )

    return ComponentApi(path=path, props=tuple(props), doc=doc, slots=slots)


def api_for(relative: str) -> ComponentApi | None:
    if settings.DEBUG:
        _read.cache_clear()
    return _read(relative)


_REACT_TAG = re.compile(r"""{%\s*react_(?:island|host)\s+["']([\w-]+)["']""")
_COTTON_TAG = re.compile(r"<c-([\w.-]+)")


def _tag_template(tag: str) -> str:
    name = tag.removeprefix("ui.")
    return name.replace(".", "/").replace("-", "_")


@cache
def _react_mounts(relative: str) -> tuple[str, ...]:
    """Follow a component's own parts, without attributing nested widgets to it."""
    path = next(
        (root / relative for root in ROOTS if (root / relative).is_file()), None
    )
    if path is None:
        return ()
    source = _COMMENT.sub("", path.read_text())
    mounts = set(_REACT_TAG.findall(source))
    parent = relative.rpartition("/")[0]
    if parent not in ("", "n26"):
        for tag in _COTTON_TAG.findall(source):
            stem = _tag_template(tag)
            if not stem.startswith(f"{parent}/"):
                continue
            for candidate in (f"{stem}.html", f"{stem}/index.html"):
                if candidate != relative:
                    mounts.update(_react_mounts(candidate))
    return tuple(sorted(mounts))


def react_mounts(templates: tuple[str, ...]) -> tuple[str, ...]:
    if settings.DEBUG:
        _react_mounts.cache_clear()
    return tuple(sorted({name for path in templates for name in _react_mounts(path)}))


class ReactApi(TypedDict):
    source: str
    line: int
    module: str
    signature: str
    doc: str
    types: list[str]


@lru_cache(maxsize=1)
def _read_react_apis(path: Path, modified: int) -> dict[str, ReactApi]:
    return json.loads(path.read_text())


def react_apis() -> dict[str, ReactApi]:
    """Only the staff gallery reads this build output. Never import it into an island."""
    path = Path(settings.BASE_DIR) / "n26/frontend/generated/gallery.json"
    if not path.is_file():
        return {}
    return _read_react_apis(path, path.stat().st_mtime_ns if settings.DEBUG else 0)


def kit_version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("django-cotton-ui")
    except PackageNotFoundError:  # pragma: no cover - installed by definition
        return "unknown"
