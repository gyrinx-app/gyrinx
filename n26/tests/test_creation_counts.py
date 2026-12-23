from uuid import uuid4

import pytest
from django.urls import reverse

from gyrinx.accounts.creation_counts import creation_counts, import_historical_creations
from gyrinx.accounts.models import CreationFact
from n26.core.creation import copy_model, found_gang, model_quote
from n26.core.forms import CreateGangForm
from n26.core.models import Miniature
from n26.core.operations import clone_gang
from n26.core.reconcile import assert_reconciled

pytestmark = pytest.mark.django_db


def test_explicit_creations_survive_retries_and_archiving(
    client, user, gang_type, make_profile, vehicle_type, django_assert_num_queries
):
    form = CreateGangForm({"gang_type": str(gang_type.pk), "name": "Ash"})
    assert form.is_valid(), form.errors
    gang = found_gang(user, form).gang
    client.force_login(user)
    path = reverse("n26-hire-fighter", args=[gang.pk])
    for profile in [
        make_profile("Leader"),
        make_profile("Truck", profile_type=vehicle_type),
    ]:
        data = {
            "request_key": str(uuid4()),
            "profile": str(profile.pk),
            "name": profile.name,
        }
        assert client.post(path, data).status_code == 302
        assert client.post(path, data).status_code == 302
    fighter = Miniature.objects.get(name="Leader")
    copy_model(user, fighter, "Vex", model_quote(fighter))
    clone_gang(gang, name="Copy", owner=user, actor=user)
    gang.archive()
    expected = {"gangs_n23": 0, "fighters_n23": 0, "gangs_n26": 1, "fighters_n26": 2}
    with django_assert_num_queries(1):
        assert creation_counts()[user.pk] == expected
    CreationFact.objects.all().delete()
    import_historical_creations()
    import_historical_creations()
    assert creation_counts()[user.pk] == expected
    assert_reconciled(gang)
