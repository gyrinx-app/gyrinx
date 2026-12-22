from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from gyrinx.site.models import Availability, FeatureFlag
from n23.content.models import ContentInjury, WrappedMessage
from n23.core.models import (
    Battle,
    List,
    ListFighter,
    ListFighterAdvancement,
    ListFighterEquipmentAssignment,
    ListFighterInjury,
)


@pytest.fixture
def wrapped_enabled(db):
    FeatureFlag.objects.update_or_create(
        slug="n23-wrapped",
        defaults={"name": "Wrapped", "availability": Availability.EVERYONE},
    )


@pytest.mark.django_db
def test_wrapped_is_private_and_handles_no_entries(
    wrapped_enabled, client, user, make_user, make_list
):
    url = reverse("core:wrapped")
    assert client.get(url).status_code == 302
    make_list("Other player", owner=make_user("rival", "password"))
    make_list("Archived", archived=True)
    old = make_list("Ancient")
    previous = timezone.localdate().year - 1
    List.objects.filter(pk=old.pk).update(
        created=timezone.now().replace(year=previous, month=6, day=1)
    )
    client.force_login(user)
    response = client.get(url)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    assert response.context["chapters"] == []
    assert reverse("core:lists-new") in response.text
    archive = client.get(url, {"year": previous})
    assert "Ancient" in archive.text
    assert "Other player" not in archive.text


@pytest.mark.django_db
def test_wrapped_counts_fighters_once_and_excludes_campaign_copies(
    wrapped_enabled,
    client,
    user,
    make_list,
    make_list_fighter,
    make_weapon_with_profile,
):
    client.force_login(user)
    g = make_list("Saints <script>")
    clone = make_list("Copy", original_list=g)
    weapon, _ = make_weapon_with_profile()
    a = make_list_fighter(g, "Mercy")
    for f in [a, a, make_list_fighter(clone, "Mercy")]:
        ListFighterEquipmentAssignment.objects.create(
            list_fighter=f, content_equipment=weapon
        )
    url = reverse("core:wrapped")
    response = client.get(url)
    assert "Saints &lt;script&gt;" in response.text
    assert len(response.context["chapters"]) == 1
    ListFighterEquipmentAssignment.objects.create(
        list_fighter=make_list_fighter(g, "Nines"), content_equipment=weapon
    )
    assert "2 different fighters" in client.get(url).text


@pytest.mark.django_db
def test_wrapped_campaign_awards_and_deaths(
    wrapped_enabled, client, user, make_list, make_list_fighter, campaign
):
    client.force_login(user)
    g = make_list("Saints", campaign=campaign, status=List.CAMPAIGN_MODE)
    a = make_list_fighter(g, "Mercy")
    for i in range(2):
        ListFighterAdvancement.objects.create(
            owner=user, fighter=a, advancement_type="other", xp_cost=3 + i
        )
        ListFighterInjury.objects.create(
            owner=user, fighter=a, injury=ContentInjury.objects.create(name=f"Scar {i}")
        )
    old = make_list_fighter(g, "Past", injury_state=ListFighter.DEAD)
    old.history.all().update(history_date=timezone.now() - timedelta(days=370))
    old.save()
    fallen = make_list_fighter(g, "Jack", injury_state=ListFighter.DEAD)
    fallen.save()
    chapters = client.get(reverse("core:wrapped")).context["chapters"]
    assert [c.title for c in chapters] == [
        "Most improved",
        "Built different",
        "In memoriam",
    ]
    assert "7 XP" in chapters[0].detail
    assert chapters[1].headline == "Mercy"
    assert chapters[2].detail == "Jack"


@pytest.mark.django_db
def test_wrapped_rival_and_query_growth(
    wrapped_enabled, client, user, campaign, make_list, make_list_fighter, make_user
):
    client.force_login(user)
    ours = make_list("Us")
    other = make_user("other", "password")
    theirs = make_list("Them", owner=other, public=True)
    third = make_list("Third", owner=other, public=True)
    campaign.lists.add(ours, theirs, third)
    url = reverse("core:wrapped")

    def battle(result, *participants):
        b = Battle.objects.create(
            owner=user,
            campaign=campaign,
            date=timezone.localdate(),
            mission="Duel",
            result=result,
        )
        b.set_participants(participants)
        return b

    battle(Battle.RESULT_UNRECORDED, ours, theirs)
    battle(Battle.RESULT_DRAW, ours, theirs, third)
    battle(Battle.RESULT_DRAW, ours, theirs)
    assert "Mortal enemy" not in client.get(url).text
    battle(Battle.RESULT_WINNERS, ours, theirs).winners.add(ours)
    make_list_fighter(ours, "Jack", injury_state=ListFighter.DEAD)
    with CaptureQueriesContext(connection) as baseline:
        assert "1 won, 0 lost and 1 drawn" in client.get(url).text
    for i in range(10):
        battle(Battle.RESULT_WINNERS, ours, theirs).winners.add(theirs)
        make_list_fighter(ours, f"Veteran {i}", injury_state=ListFighter.DEAD)
    with CaptureQueriesContext(connection) as grown:
        assert "1 won, 10 lost and 1 drawn" in client.get(url).text
    assert len(grown) == len(baseline)
    theirs.public = False
    theirs.save()
    assert "Mortal enemy" not in client.get(url).text


@pytest.mark.django_db
def test_wrapped_excludes_wrecked_vehicles_from_memorial(
    wrapped_enabled,
    client,
    user,
    make_list,
    make_list_fighter,
    make_content_fighter,
    content_house,
):
    from n23.models import FighterCategoryChoices

    truck = make_content_fighter(
        "Truck", FighterCategoryChoices.VEHICLE, content_house, 80
    )
    make_list_fighter(
        make_list("Saints"),
        "Rust bucket",
        content_fighter=truck,
        injury_state=ListFighter.DEAD,
    )
    client.force_login(user)
    assert "In memoriam" not in client.get(reverse("core:wrapped")).text


@pytest.mark.django_db
def test_wrapped_flag_controls_links_and_direct_access(client, user):
    from django.contrib.auth.models import Group

    client.force_login(user)
    url = reverse("core:wrapped")
    account = reverse("core:account_home")
    FeatureFlag.objects.filter(slug="n23-wrapped").delete()
    assert client.get(url).status_code == 404
    assert url not in client.get(account).text
    group = Group.objects.create(name="Wrapped pilot")
    FeatureFlag.objects.create(
        slug="n23-wrapped",
        name="Wrapped",
        group=group,
        availability=Availability.ALLOWLIST,
    )
    assert client.get(url).status_code == 404
    group.user_set.add(user)
    assert client.get(url).status_code == 200
    assert url in client.get(account).text
    assert (url in client.get(reverse("core:index")).text) == (
        timezone.localdate().month == 12
    )


@pytest.mark.django_db
def test_wrapped_editor_copy(wrapped_enabled, client, user, make_list):
    client.force_login(user)
    make_list("Brass <Knives> {year}")
    row = WrappedMessage(
        category="scribe",
        speaker="Quartermaster",
        introduction="Your first list.",
        message="Issued to {list}.",
    )
    row.full_clean()
    row.save()
    response = client.get(reverse("core:wrapped"))
    assert "Quartermaster" in response.text
    assert "Your first list." in response.text
    assert "Issued to Brass &lt;Knives&gt; {year}." in response.text
    for bad in ["{rival}", "{list.name}", "{list[0]}", "{{year}}", "<b>HTML</b>"]:
        row.message = bad
        with pytest.raises(ValidationError):
            row.full_clean()


@pytest.mark.django_db
def test_wrapped_message_admin(admin_client):
    from n23.content.models.wrapped import DEFAULTS, SAMPLES

    for key, values in DEFAULTS.items():
        row = WrappedMessage(category=key, **values)
        row.full_clean()
        assert "{" not in row.render(SAMPLES[key])
    row = WrappedMessage.objects.create(category="fighter", **DEFAULTS["fighter"])
    url = reverse("admin:content_wrappedmessage_change", args=[row.pk])
    assert admin_client.post(url, DEFAULTS["fighter"]).status_code == 403
    FeatureFlag.objects.create(
        slug="n23-wrapped", name="Wrapped", availability=Availability.EVERYONE
    )
    page = admin_client.get(url)
    assert "Mercy Nine" in page.text
    assert "content/js/wrapped.js" in page.text
    data = dict(DEFAULTS["fighter"], message="{fighter} spent {xp} XP.")
    assert admin_client.post(url, data).status_code == 302
    row.refresh_from_db()
    assert row.render(SAMPLES["fighter"]) == "Mercy Nine spent 22 XP."
