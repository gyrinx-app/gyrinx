"""Ledger notes stay inside the column that stores them."""

from n26.core.models import LedgerEvent
from n26.core.operations import _fit_note


def test_a_long_reroll_note_fits_the_ledger_column():
    rolls = ", ".join("66" for _ in range(99))
    note = f"Ambush (Escher, rolled 11 after re-rolling {rolls}) as a bonus"
    fitted = _fit_note(note)
    limit = LedgerEvent._meta.get_field("note").max_length

    assert len(note) > limit
    assert len(fitted) == limit
    assert fitted.endswith("…")
