from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from gyrinx.site.models import Availability, FeatureFlag, WrappedMessage
from gyrinx.wrapped import Chapter, Hire, Year, chapters, closing_award, crew_chapter
from n23.content.models import ContentInjury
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
        slug="wrapped",
        defaults={"name": "Wrapped", "availability": Availability.EVERYONE},
    )


@pytest.mark.django_db
def test_wrapped_is_private_and_handles_no_entries(
    wrapped_enabled, client, user, make_user, make_list
):
    url = reverse("wrapped", args=[timezone.localdate().year])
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
    archive = client.get(reverse("wrapped", args=[previous]))
    assert "Ancient" in archive.text
    assert "Other player" not in archive.text
    old.archive()
    empty_archive = client.get(reverse("wrapped", args=[previous]))
    assert "Create a gang" not in empty_archive.text
    assert f"I checked both ledgers for {previous}" in empty_archive.text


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
    url = reverse("wrapped", args=[timezone.localdate().year])
    response = client.get(url)
    assert "Saints &lt;script&gt;" in response.text
    assert len(response.context["chapters"]) == 1
    assert "Which gang did you create first this year?" in response.text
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
    chapters = client.get(reverse("wrapped", args=[timezone.localdate().year])).context[
        "chapters"
    ]
    assert [c.title for c in chapters] == [
        "Most improved",
        "Built different",
        "In memoriam",
    ]
    assert "7 XP" in chapters[0].detail
    assert chapters[0].record_note == "2 advancements · 7 XP"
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
    url = reverse("wrapped", args=[timezone.localdate().year])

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
    assert "The long campaign" in client.get(url).text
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
    assert (
        "In memoriam"
        not in client.get(reverse("wrapped", args=[timezone.localdate().year])).text
    )


@pytest.mark.django_db
def test_wrapped_flag_controls_links_and_direct_access(client, user):
    from django.contrib.auth.models import Group

    client.force_login(user)
    url = reverse("wrapped", args=[timezone.localdate().year])
    account = reverse("core:account_home")
    FeatureFlag.objects.filter(slug="wrapped").delete()
    assert client.get(url).status_code == 404
    assert url not in client.get(account).text
    group = Group.objects.create(name="Wrapped pilot")
    FeatureFlag.objects.create(
        slug="wrapped",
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
    response = client.get(reverse("wrapped", args=[timezone.localdate().year]))
    assert "Quartermaster" in response.text
    assert "Your first list." in response.text
    assert "Issued to Brass &lt;Knives&gt; {year}." in response.text
    for bad in ["{rival}", "{list.name}", "{list[0]}", "{{year}}", "<b>HTML</b>"]:
        row.message = bad
        with pytest.raises(ValidationError):
            row.full_clean()


@pytest.mark.django_db
def test_wrapped_message_admin(admin_client):
    from gyrinx.site.wrapped_messages import DEFAULTS, SAMPLES

    for key, values in DEFAULTS.items():
        row = WrappedMessage(category=key, **values)
        row.full_clean()
        assert "{" not in row.render(SAMPLES[key])
    row = WrappedMessage.objects.create(category="fighter", **DEFAULTS["fighter"])
    url = reverse("admin:gyrinxsite_wrappedmessage_change", args=[row.pk])
    assert admin_client.post(url, DEFAULTS["fighter"]).status_code == 403
    FeatureFlag.objects.create(
        slug="wrapped", name="Wrapped", availability=Availability.EVERYONE
    )
    page = admin_client.get(url)
    assert "Mercy Nine" in page.text
    assert "platform/js/wrapped.js" in page.text
    data = dict(DEFAULTS["fighter"], message="{fighter} spent {xp} XP.")
    assert admin_client.post(url, data).status_code == 302
    row.refresh_from_db()
    assert row.render(SAMPLES["fighter"]) == "Mercy Nine spent 22 XP."


@pytest.mark.django_db
def test_mixed_and_modern_wrapped(
    wrapped_enabled, client, user, make_list, make_content_house
):
    from n26.core.models import Gang
    from n26.core.operations import clone_gang, operation
    from n26.library.models import GangType, get_default_pack

    gang_type = GangType.objects.create(name="Escher", pack=get_default_pack())
    gang = Gang.objects.create(name="The New Blood", gang_type=gang_type, owner=user)
    with operation(gang, actor=user) as op:
        op.found(gang_type)
    clone_gang(gang, name="A copy", owner=user, actor=user)
    client.force_login(user)
    url = reverse("wrapped", args=[timezone.localdate().year])
    response = client.get(url)
    assert response.context["file"]["edition"] == "N26"
    assert response.context["file"]["comparison"] == []
    assert response.context["file"]["totals"] == [["Gang records", 1]]
    assert "A copy" not in response.text
    make_list("Old Blood", content_house=make_content_house("Escher (HoB)"))
    both = client.get(url)
    assert both.context["file"]["edition"] == "N23 + N26"
    assert both.context["file"]["reputation"] == "The loyalist"
    for name in ("Escher", "Old Blood", "The New Blood"):
        assert name in both.context["file"]["reason"]
    assert [row["first"] for row in both.context["file"]["comparison"]] == [
        "Old Blood",
        "The New Blood",
    ]
    assert "Two editions. Still fighting for Escher." in both.text
    assert "Still loyal to Escher" in both.text
    assert (url in client.get(reverse("n26-dashboard")).text) == (
        timezone.localdate().month == 12
    )
    assert (
        client.get(reverse("wrapped", args=[timezone.localdate().year + 1])).status_code
        == 404
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "edition, choice, expected",
    [
        ("n23", "light", "light"),
        ("n23", "dark", "dark"),
        ("n23", "auto", "auto"),
        ("n26", "dark", ""),
        ("n23", "invalid", ""),
    ],
)
def test_wrapped_uses_the_active_editions_theme(
    wrapped_enabled, client, user, edition, choice, expected
):
    client.force_login(user)
    client.cookies["edition"] = edition
    client.cookies["theme"] = choice
    response = client.get(reverse("wrapped", args=[timezone.localdate().year]))
    assert f'data-theme="{expected}"' in response.text
    assert ('localStorage.getItem("theme")' in response.text) == (expected == "")


@pytest.mark.django_db
def test_wrapped_one_gang_and_tied_weapons(
    wrapped_enabled,
    client,
    user,
    make_list,
    make_list_fighter,
    make_weapon_with_profile,
):
    gang = make_list("First shift")
    client.force_login(user)
    url = reverse("wrapped", args=[timezone.localdate().year])
    assert client.get(url).context["file"]["reputation"] == "The founder"
    hires = [make_list_fighter(gang, name) for name in ("Tin", "Dot", "Ada")]
    for name in ("Plasma gun", "Autogun"):
        weapon, _ = make_weapon_with_profile()
        weapon.name = name
        weapon.save()
        for fighter in hires[:2]:
            ListFighterEquipmentAssignment.objects.create(
                list_fighter=fighter, content_equipment=weapon
            )
    response = client.get(url)
    story = {c.art: c for c in response.context["chapters"]}
    assert story["crew"].variant == "specialist"
    assert story["armoury"].headline == "Autogun and Plasma gun"
    assert story["armoury"].variant == "tied"
    assert story["armoury"].fields["fighters"] == 2
    assert (
        "{" not in response.context["file"]["chapters"][-1]["transmission"]["message"]
    )


def test_crew_counts_distinct_profiles_in_each_edition():
    now = timezone.now()
    old, new = Year("N23"), Year("N26")
    old.hires = [Hire(now, "1", "Ganger", "Tin")]
    new.hires = [Hire(now, "1", "Ganger", "Dot")]
    assert crew_chapter([old, new]) is None
    old.hires *= 2
    new.hires *= 2
    story = crew_chapter([old, new])
    assert story.variant == "surge"
    assert story.fields["count"] == 4
    new.hires.append(Hire(now - timedelta(days=1), "2", "Juve", "Ash"))
    story = crew_chapter([old, new])
    assert story.variant == "variety"
    assert story.fields == {"profiles": 3, "count": 5}
    assert closing_award([story]).reputation == "The talent scout"


def test_shared_weapons_need_repeated_use_and_keep_all_names():
    year = Year("N26")
    names = ["Autogun", "Laspistol", "Plasma gun"]
    year.weapons.update(names)
    assert not list(chapters([year]))
    year.weapons.update(names)
    (story,) = chapters([year])
    assert [name for _, name in story.entries] == names
    assert year.summary()["weapon"] == story.headline
    purchase = Chapter("purchase", "Purchase", "Carapace", "", {"credits": 125})
    award = closing_award([purchase, story])
    assert award.reputation == "The quartermaster"
    assert "125 credits" in award.detail
    roll = Chapter("roll", "Roll", "12 on 2D6", "", {})
    assert closing_award([story, roll, purchase]).reputation == "The high roller"


@pytest.mark.django_db
def test_custom_house_book_does_not_establish_allegiance(
    user, make_list, make_content_house
):
    from n23.core.models.pack import CustomContentPack, CustomContentPackItem
    from n23.core.wrapped import observations

    house = make_content_house("Escher (HoB)")
    make_list("House rules", content_house=house)
    pack = CustomContentPack.objects.create(owner=user, name="Private rules")
    CustomContentPackItem.objects.create(pack=pack, content_object=house, owner=user)
    assert observations(user, timezone.localdate()).summary()["house"] == "Escher (HoB)"


@pytest.mark.django_db
def test_migration_seeds_every_wrapped_message():
    from importlib import import_module
    from types import SimpleNamespace

    from gyrinx.historical_state import historical_state
    from gyrinx.site.wrapped_messages import DEFAULTS

    migration = "0012_wrapped_messages"
    state = historical_state([("gyrinxsite", migration)])
    import_module(f"gyrinx.site.migrations.{migration}").seed_messages(
        state.apps, SimpleNamespace(connection=connection)
    )
    assert {
        row.category: {key: getattr(row, key) for key in DEFAULTS[row.category]}
        for row in WrappedMessage.objects.all()
    } == DEFAULTS


def test_every_gallery_transmission_and_image_is_reachable():
    from pathlib import Path
    from urllib.parse import urlsplit

    from django.urls import resolve

    from gyrinx.site.wrapped_messages import DEFAULTS
    from n26.designsystem.wrapped import gallery, preview

    categories = set()
    plates = gallery()
    for plate in plates:
        for url in plate.links.values():
            target = urlsplit(url)
            case = resolve(target.path).kwargs["case"]
            context = preview(case)
            data = context["file"]
            if target.fragment == "record":
                key = "loyal_end" if case == "loyal" else "gyrinx"
                image = data["cat"]
                message = data["closing"]
            elif target.fragment:
                i = next(
                    i
                    for i, c in enumerate(data["chapters"])
                    if c["id"] == target.fragment
                )
                story = context["chapters"][i]
                key = story.variant or story.art
                image = data["chapters"][i]["image"]
                message = data["chapters"][i]["transmission"]
            else:
                key = {
                    "classic": "cover",
                    "modern": "cover",
                    "archive": "empty",
                    "loyal": "both",
                }.get(case, case)
                image = data["cover"]
                message = data["opening"]
            assert image == plate.image
            assert "{" not in message["message"]
            assert message["intro"] == DEFAULTS[key]["introduction"]
            categories.add(key)
    assert categories == set(DEFAULTS)
    folder = Path(__file__).parents[2] / "gyrinx/site/static/platform/img/wrapped"
    assert {plate.art for plate in plates} == {p.stem for p in folder.glob("*.webp")}
