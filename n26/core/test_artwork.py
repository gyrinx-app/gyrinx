"""The artwork filter empties unusable input, draws sanitised SVG unescaped,
and reuses one cleaning per source string.

The shared allowlist itself is covered in gyrinx/tests/test_svg.py.
"""

from hashlib import sha256

from django.core.cache import cache
from django.template import Context, Template

from n26.core.templatetags.artwork import _CACHE_PREFIX, safe_artwork

SIMPLE = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8">'
    '<path d="M0 0h8v8H0Z"/></svg>'
)


def render(icon):
    return Template("{% load artwork %}[{{ icon|safe_artwork }}]").render(
        Context({"icon": icon})
    )


def test_unusable_artwork_renders_nothing():
    cache.clear()
    assert render("") == "[]"
    assert render(None) == "[]"
    assert render("<div>a paragraph someone pasted</div>") == "[]"


def test_the_page_draws_the_sanitised_svg():
    cache.clear()
    drawn = render(SIMPLE)
    assert 'd="M0 0h8v8H0Z"' in drawn
    assert 'fill="currentColor"' in drawn


def test_hostile_markup_does_not_reach_the_page():
    cache.clear()
    rendered = render('<svg viewBox="0 0 8 8"><script>alert(1)</script></svg>')
    assert "<script" not in rendered.lower()
    assert "alert(1)" not in rendered


def test_a_repeat_reuses_the_cached_cleaning_and_a_change_does_not():
    cache.clear()
    first = safe_artwork(SIMPLE)
    key = _CACHE_PREFIX + sha256(SIMPLE.encode()).hexdigest()
    assert cache.get(key) == first
    cache.set(key, "<svg>cached</svg>")
    assert safe_artwork(SIMPLE) == "<svg>cached</svg>"
    changed = SIMPLE.replace("M0 0h8v8H0Z", "M1 1h6v6H1Z")
    assert "M1 1h6v6H1Z" in safe_artwork(changed)
