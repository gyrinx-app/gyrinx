"""Every foundation can be applied twice. Model characteristics exercise this contract in the core suite."""

import pytest

from n26.library.models import ProfileType, Stat, StatlineType, Subtype
from n26.library.standard_content import STANDARD_CONTENT

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "key",
    [
        pytest.param(key, marks=pytest.mark.core)
        if key == "model-characteristics"
        else key
        for key in sorted(STANDARD_CONTENT)
    ],
    ids=str,
)
def test_creating_twice_changes_nothing(key, default_pack):
    seed = STANDARD_CONTENT[key]
    seed.create()
    after_once = seed.check()
    counts = {
        model: model.objects.count()
        for model in (Stat, StatlineType, ProfileType, Subtype)
    }

    seed.create()

    assert seed.check() == after_once
    assert {model: model.objects.count() for model in counts} == counts
