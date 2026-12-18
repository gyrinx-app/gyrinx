"""Banner icon keys resolve in each edition, and the frozen migration stays aligned.

The migration maps are copies. They keep the meaning they had when they ran,
so they can drift from the live table in gyrinx/site/icons.py.
"""

from importlib import import_module

import pytest

from gyrinx.site import icons as banner_icons
from gyrinx.site.models import Banner

MIGRATION = import_module("gyrinx.site.migrations.0004_banner_icon_keys")


def test_keys_resolve_to_icon_classes_and_unknown_keys_do_not():
    keys = [entry.key for entry in banner_icons.BANNER_ICONS]
    assert len(keys) == len(set(keys))

    choices = list(Banner._meta.get_field("icon").choices)
    assert choices == [(entry.key, entry.label) for entry in banner_icons.BANNER_ICONS]
    assert "" not in dict(choices)

    assert banner_icons.bootstrap_class("warning") == "bi-exclamation-triangle"
    assert banner_icons.n26_name("warning") == "triangle-alert"
    for key in ("nonsense", "", None, "bi-info-circle"):
        assert banner_icons.bootstrap_class(key) == ""
        assert banner_icons.n26_name(key) == ""


@pytest.mark.django_db
def test_banner_bootstrap_icon_follows_the_saved_key():
    shown = Banner.objects.create(text="Scheduled maintenance.", icon="maintenance")
    assert shown.bootstrap_icon == "bi-gear"

    blank = Banner.objects.create(text="Quietly.", icon="")
    assert blank.bootstrap_icon == ""


def test_legacy_classes_round_trip_onto_current_keys():
    # bi-blockquote-left is the class a live banner was storing. It meant news.
    assert MIGRATION.LEGACY_KEYS["bi-blockquote-left"] == "news"

    keys = {entry.key for entry in banner_icons.BANNER_ICONS}
    unknown = {
        source: target
        for source, target in MIGRATION.LEGACY_KEYS.items()
        if target not in keys
    }
    assert not unknown
    assert set(MIGRATION.BOOTSTRAP_BY_KEY) == keys
    for entry in banner_icons.BANNER_ICONS:
        back = MIGRATION.BOOTSTRAP_BY_KEY[entry.key]
        assert back == entry.bootstrap
        assert MIGRATION.LEGACY_KEYS[back] == entry.key
