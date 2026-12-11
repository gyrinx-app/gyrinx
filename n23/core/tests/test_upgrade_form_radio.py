import pytest
from django.http import QueryDict

from n23.content.models import (
    ContentEquipment,
    ContentEquipmentCategory,
    ContentEquipmentUpgrade,
)
from n23.core.forms.list import ListFighterEquipmentAssignmentUpgradeForm
from n23.core.models.list import ListFighterEquipmentAssignment


@pytest.fixture
def equipment_category():
    """Get or create test equipment category."""
    return ContentEquipmentCategory.objects.get_or_create(
        name="Personal Equipment",
        defaults={"group": "Gear"},
    )[0]


@pytest.fixture
def single_mode_equipment(equipment_category):
    """Create equipment with SINGLE upgrade mode."""
    return ContentEquipment.objects.create(
        name="Cyberteknika Implant",
        category=equipment_category,
        rarity="C",
        cost="50",
        upgrade_mode=ContentEquipment.UpgradeMode.SINGLE,
        upgrade_stack_name="Augmentation",
    )


@pytest.fixture
def multi_mode_equipment(equipment_category):
    """Create equipment with MULTI upgrade mode."""
    return ContentEquipment.objects.create(
        name="Genesmithed Equipment",
        category=equipment_category,
        rarity="C",
        cost="50",
        upgrade_mode=ContentEquipment.UpgradeMode.MULTI,
        upgrade_stack_name="Gene Mod",
    )


@pytest.fixture
def single_upgrades(single_mode_equipment):
    """Create upgrades for single-mode equipment."""
    upgrades = []
    for i, name in enumerate(["Basic", "Advanced", "Superior"]):
        upgrades.append(
            ContentEquipmentUpgrade.objects.create(
                name=name,
                equipment=single_mode_equipment,
                cost=str((i + 1) * 10),
                position=i,
            )
        )
    return upgrades


@pytest.fixture
def multi_upgrades(multi_mode_equipment):
    """Create upgrades for multi-mode equipment."""
    upgrades = []
    for i, name in enumerate(["Mod A", "Mod B", "Mod C"]):
        upgrades.append(
            ContentEquipmentUpgrade.objects.create(
                name=name,
                equipment=multi_mode_equipment,
                cost=str((i + 1) * 10),
                position=i,
            )
        )
    return upgrades


@pytest.fixture
def single_assignment(make_list, make_list_fighter, single_mode_equipment):
    """Create an equipment assignment with single-mode equipment."""
    lst = make_list("Test List")
    fighter = make_list_fighter(lst, "Test Fighter")
    return ListFighterEquipmentAssignment.objects.create(
        list_fighter=fighter,
        content_equipment=single_mode_equipment,
    )


@pytest.fixture
def multi_assignment(make_list, make_list_fighter, multi_mode_equipment):
    """Create an equipment assignment with multi-mode equipment."""
    lst = make_list("Test List")
    fighter = make_list_fighter(lst, "Test Fighter")
    return ListFighterEquipmentAssignment.objects.create(
        list_fighter=fighter,
        content_equipment=multi_mode_equipment,
    )


@pytest.mark.django_db
def test_single_mode_form_submit_with_upgrade(single_assignment, single_upgrades):
    """A single posted id comes back as a queryset of that upgrade."""
    upgrade = single_upgrades[1]  # "Advanced"
    form = ListFighterEquipmentAssignmentUpgradeForm(
        data={"upgrades_field": str(upgrade.pk)},
        instance=single_assignment,
    )
    assert form.is_valid(), form.errors
    result = form.cleaned_data["upgrades_field"]
    assert list(result) == [upgrade]


@pytest.mark.django_db
def test_single_mode_form_submit_none(single_assignment, single_upgrades):
    """An empty post clears the upgrade."""
    form = ListFighterEquipmentAssignmentUpgradeForm(
        data={"upgrades_field": ""},
        instance=single_assignment,
    )
    assert form.is_valid(), form.errors
    result = form.cleaned_data["upgrades_field"]
    assert list(result) == []


@pytest.mark.django_db
def test_single_mode_form_submit_two_values_keeps_one(
    single_assignment, single_upgrades
):
    """A request with two ids keeps the last one. A checkbox field would keep both."""
    first, second = single_upgrades[0], single_upgrades[1]
    posted = QueryDict(mutable=True)
    posted.setlist("upgrades_field", [str(first.pk), str(second.pk)])
    form = ListFighterEquipmentAssignmentUpgradeForm(
        data=posted,
        instance=single_assignment,
    )
    assert form.is_valid(), form.errors
    assert list(form.cleaned_data["upgrades_field"]) == [second]


@pytest.mark.django_db
def test_multi_mode_form_submit_multiple(multi_assignment, multi_upgrades):
    """Multi mode keeps every posted upgrade."""
    selected = [multi_upgrades[0], multi_upgrades[2]]
    form = ListFighterEquipmentAssignmentUpgradeForm(
        data={"upgrades_field": [str(u.pk) for u in selected]},
        instance=multi_assignment,
    )
    assert form.is_valid(), form.errors
    result = form.cleaned_data["upgrades_field"]
    assert set(result) == set(selected)


@pytest.mark.django_db
def test_upgrade_field_label_uses_the_stack_name(single_assignment, multi_assignment):
    """The field label follows the equipment stack name in both modes."""
    for assignment in (single_assignment, multi_assignment):
        form = ListFighterEquipmentAssignmentUpgradeForm(instance=assignment)
        assert (
            form.fields["upgrades_field"].label
            == assignment.content_equipment.upgrade_stack_name_display
        )


@pytest.mark.django_db
def test_single_mode_initial_value_when_upgrade_set(single_assignment, single_upgrades):
    """An upgrade already on the assignment is the field's initial value."""
    upgrade = single_upgrades[0]
    single_assignment.upgrades_field.set([upgrade])
    form = ListFighterEquipmentAssignmentUpgradeForm(instance=single_assignment)
    assert form.initial["upgrades_field"] == upgrade.pk
