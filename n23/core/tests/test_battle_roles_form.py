import pytest

from n23.core.forms.battle import BattleRolesForm


def test_battle_roles_form_requires_a_battle():
    """Role fields are one per participant, so the form cannot open without a battle."""
    with pytest.raises(TypeError, match="battle"):
        BattleRolesForm()
