"""Load the number-input wheel guard in every page shell."""

from pathlib import Path

from django.contrib.staticfiles import finders
from django.template.loader import get_template

SCRIPT = "platform/js/number-input-wheel.js"

SHELLS = (
    "core/layouts/foundation.html",
    "n26/layouts/base.html",
    "designsystem/base.html",
)


def test_every_page_shell_loads_the_guard():
    assert finders.find(SCRIPT), SCRIPT
    for name in SHELLS:
        source = Path(get_template(name).origin.name).read_text()
        assert SCRIPT in source, name
