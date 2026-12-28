"""Public profile presentation and owner-only edits."""

from datetime import timedelta
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from gyrinx.accounts.models import UserProfile
from gyrinx.accounts.profile_settings import ProfileSettingsForm
from gyrinx.accounts.validators import social_link_href


def island(response):
    return response.context["profile"]["settings"]


def edit_data(client, user):
    client.force_login(user)
    data = island(client.get(reverse("user-profile", args=[user.username])))
    return {
        "snapshot": data["snapshot"],
        "colour": "",
        **{f"link_{i}": "" for i in range(3)},
    }


@pytest.mark.parametrize(
    "value,href",
    [
        (
            "https://example.com/@player?tab=gangs#top",
            "https://example.com/@player?tab=gangs#top",
        ),
        ("http://example.org/", "http://example.org/"),
        ("player@example.com", "mailto:player@example.com"),
        ("mailto:player@example.com", "mailto:player@example.com"),
    ],
)
def test_links_keep_the_supplied_text_and_use_a_valid_destination(value, href):
    assert social_link_href(value) == href


@pytest.mark.parametrize(
    "value",
    [
        "javascript:alert(1)",
        "data:text/html,bad",
        "//example.com",
        "/accounts/",
        "ftp://example.com",
        "not a link",
        "https://example.com/\n",
        "mailto:player@example.com?bcc=other@example.com",
        "https://example.com/ a",
        "player@example.com\r\nBcc:other@example.com",
    ],
)
def test_the_form_rejects_unsafe_or_incomplete_destinations(value):
    form = ProfileSettingsForm({"snapshot": "unused", "link_0": value})
    assert not form.is_valid()
    assert "link_0" in form.errors


def test_the_form_rejects_a_fourth_link_and_unrecognised_colours():
    form = ProfileSettingsForm(
        {
            "snapshot": "unused",
            "link_3": "https://example.org",
            "colour": "red;display:none",
        }
    )
    assert not form.is_valid()
    assert "colour" in form.errors
    assert "__all__" in form.errors


@pytest.mark.django_db
def test_only_the_owner_gets_settings_props(client, user, make_user):
    url = reverse("user-profile", args=[user.username])
    assert island(client.get(url)) is None
    staff = make_user("other-staff", "password")
    staff.is_staff = True
    staff.save()
    client.force_login(staff)
    assert island(client.get(url)) is None
    client.force_login(user)
    assert island(client.get(url))["links"] == []


@pytest.mark.django_db
def test_the_owner_can_save_three_links_social_accounts_location_and_colour(
    client, user
):
    data = edit_data(client, user)
    links = [
        "https://example.com/one",
        "player@example.com",
        "mailto:other@example.com",
    ]
    data.update(
        {f"link_{i}": link for i, link in enumerate(links)},
        colour="violet",
        instagram="@ash_road",
        discord="@ash.road",
        discord_user_id="123456789012345678",
        location="Nottingham, UK",
    )
    url = reverse("profile-settings", args=[user.username])
    response = client.post(url + "?tab=n26&category=campaigns&page=2", data)
    assert response.status_code == 302
    assert response.url.endswith("?tab=n26&category=campaigns&page=2")
    profile = UserProfile.objects.get(user=user)
    assert profile.social_links == links
    assert profile.colour == "violet"
    assert profile.instagram_handle == "ash_road"
    assert profile.discord_handle == "ash.road"
    assert profile.discord_user_id == "123456789012345678"
    assert profile.location == "Nottingham, UK"
    client.logout()
    page = client.get(reverse("user-profile", args=[user.username]))
    shown = page.context["profile"]["contacts"]
    assert [link["text"] for link in shown] == [
        "example.com",
        "player@example.com",
        "other@example.com",
        "@ash_road",
        "Discord: @ash.road",
    ]
    assert shown[-2]["href"] == "https://www.instagram.com/ash_road/"
    assert shown[-1]["href"] == "https://discord.com/users/123456789012345678"
    assert page.context["profile"]["location"] == "Nottingham, UK"
    assert shown[1]["href"] == "mailto:player@example.com"
    assert "--color-violet-400" in page.content.decode()


@pytest.mark.django_db
def test_blank_links_are_omitted_and_invalid_posts_keep_the_draft(client, user):
    data = edit_data(client, user)
    data.update(
        link_0="javascript:bad", link_2="https://example.org/keep", colour="green"
    )
    response = client.post(reverse("profile-settings", args=[user.username]), data)
    assert response.status_code == 400
    assert response.json()["errors"]["link_0"]
    assert not UserProfile.objects.filter(user=user, colour="green").exists()
    data["link_0"] = ""
    assert (
        client.post(reverse("profile-settings", args=[user.username]), data).status_code
        == 302
    )
    assert UserProfile.objects.get(user=user).social_links == [
        "https://example.org/keep"
    ]


@pytest.mark.django_db
def test_anonymous_and_other_accounts_cannot_write_settings(client, user, make_user):
    data = edit_data(client, user)
    url = reverse("profile-settings", args=[user.username])
    client.logout()
    assert client.post(url, data).status_code == 403
    client.force_login(make_user("other", "password"))
    assert client.post(url, data).status_code == 403
    assert not UserProfile.objects.filter(user=user, colour="red").exists()


@pytest.mark.django_db
def test_stale_and_forged_snapshots_cannot_overwrite_newer_settings(client, user):
    data = edit_data(client, user)
    url = reverse("profile-settings", args=[user.username])
    assert client.post(url, {**data, "colour": "red"}).status_code == 302
    stale = client.post(url, {**data, "colour": "blue"})
    assert stale.status_code == 409 and stale.json()["errors"]["__all__"]
    assert UserProfile.objects.get(user=user).colour == "red"
    assert client.post(url, {**data, "colour": "red"}).status_code == 302
    assert client.post(url, {**data, "snapshot": "forged"}).status_code == 409


@pytest.mark.django_db
def test_profile_pictures_use_the_shared_square_crop_and_can_be_removed(
    client, user, settings, tmp_path
):
    settings.MEDIA_ROOT = tmp_path
    data = edit_data(client, user)
    raw = BytesIO()
    Image.new("RGB", (2200, 1800), "teal").save(raw, format="PNG")
    data["picture"] = SimpleUploadedFile(
        "portrait.png", raw.getvalue(), content_type="image/png"
    )
    url = reverse("profile-settings", args=[user.username])
    assert client.post(url, data).status_code == 302
    profile = UserProfile.objects.get(user=user)
    with profile.picture.open() as upload, Image.open(upload) as image:
        assert image.size == (1600, 1600)
        assert image.format == "JPEG"
    filename = profile.picture.path
    data = edit_data(client, user)
    assert client.post(url, {**data, "remove_picture": "on"}).status_code == 302
    assert not UserProfile.objects.get(user=user).picture
    assert __import__("pathlib").Path(filename).exists()


@pytest.mark.django_db
def test_corrupt_pictures_are_rejected(client, user):
    data = edit_data(client, user)
    data["picture"] = SimpleUploadedFile(
        "bad.jpg", b"not an image", content_type="image/jpeg"
    )
    response = client.post(reverse("profile-settings", args=[user.username]), data)
    assert response.status_code == 400
    assert response.json()["errors"]["picture"]


@pytest.mark.django_db
def test_categories_have_counts_and_only_seven_entries_are_rendered(
    client, user, make_list, make_campaign
):
    for i in range(20):
        make_list(f"Public {i:02}")
        make_campaign(f"Campaign {i:02}")
    client.force_login(user)
    url = reverse("user-profile", args=[user.username])
    first = client.get(url, {"tab": "n23", "category": "lists"})
    listing = first.context["profile"]["listing"]
    assert listing["total"] == 20
    assert len(listing["rows"]) == 7
    assert "Campaign 00" not in first.content.decode()
    assert [c["count"] for c in listing["groups"][0]["items"]] == [0, 20, 20, 0]
    last = client.get(url, {"tab": "n23", "category": "lists", "page": 9999}).context[
        "profile"
    ]["listing"]
    assert len(last["rows"]) == 6
    assert last["pages"]["label"] == "Page 3 of 3"
    assert (
        client.get(url, {"tab": "n23", "category": "campaigns"}).context["profile"][
            "listing"
        ]["rows"][0]["name"]
        == "Campaign 00"
    )
    search = client.get(
        url,
        {"tab": "n23", "category": "lists", "q": "pUbLic 19"},
        HTTP_ACCEPT="application/json",
    ).json()
    assert search["matches"] == 1 and search["rows"][0]["name"] == "Public 19"
    assert search["total"] == 20
    assert all("q=pUbLic+19" in option["href"] for option in search["sorts"])


@pytest.mark.django_db
def test_gang_sorting_uses_name_modification_and_wealth(client, user, make_list):
    from n23.core.models import List

    older = make_list("Zulu")
    newer = make_list("Alpha")
    List.objects.filter(pk=older.pk).update(
        modified=timezone.now() - timedelta(days=2), credits_current=900
    )
    List.objects.filter(pk=newer.pk).update(credits_current=100)
    url = reverse("user-profile", args=[user.username])
    for sort, first in (("name", "Alpha"), ("modified", "Alpha"), ("wealth", "Zulu")):
        response = client.get(url, {"sort": sort})
        listing = response.context["profile"]["listing"]
        assert listing["rows"][0]["name"] == first
        assert listing["state"]["sort"] == sort


@pytest.mark.django_db
def test_settings_posts_require_csrf(client, user, caplog):
    from django.test import Client

    data = edit_data(client, user)
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(user)
    response = strict.post(
        reverse("profile-settings", args=[user.username]), {**data, "colour": "red"}
    )
    assert response.status_code == 302 and response["Location"] == "/"
    assert "CSRF cookie not set" in caplog.text
    assert not UserProfile.objects.filter(user=user, colour="red").exists()


@pytest.mark.django_db
def test_gang_entries_use_sanitised_house_artwork_colour_and_campaign(
    client, user, make_list, make_campaign, content_house, settings, tmp_path
):
    from django.core.files.base import ContentFile

    from n23.core.models import List

    settings.MEDIA_ROOT = tmp_path
    content_house.icon.save(
        "test.svg",
        ContentFile(
            b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" onload="bad()"><path d="M2 2L8 8"/><script>bad()</script></svg>'
        ),
        save=True,
    )
    campaign = make_campaign("Visible campaign", public=True)
    gang = make_list(
        "Colourful gang",
        status=List.CAMPAIGN_MODE,
        campaign=campaign,
        theme_color="#14b8a6",
    )
    response = client.get(
        reverse("user-profile", args=[user.username]), {"category": "campaign-gangs"}
    )
    entry = response.context["profile"]["listing"]["rows"][0]
    assert "M2 2L8 8" in str(entry["artwork"])
    assert "script" not in str(entry["artwork"]) and "onload" not in str(entry)
    assert entry["colour"] == "#14b8a6"
    assert entry["href"] == reverse("core:list", args=[gang.pk])
    assert entry["campaignHref"] == reverse("core:campaign", args=[campaign.pk])


@pytest.mark.django_db
def test_a_missing_snapshot_offers_reload_instead_of_repeated_invalid_saves(
    client, user
):
    data = edit_data(client, user)
    data.pop("snapshot")
    response = client.post(reverse("profile-settings", args=[user.username]), data)
    assert response.status_code == 409
    assert response.json()["errors"]["__all__"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "field,value",
    [
        ("instagram", "https://example.com"),
        ("instagram", "bad handle"),
        ("instagram", "@"),
        ("discord", "bad..handle"),
        ("discord", "Bad Handle"),
        ("discord_user_id", "a_handle"),
        ("discord_user_id", "00000000000000000"),
        ("discord_user_id", "99999999999999999999"),
        ("location", "a" * 21),
        ("location", "London\nUK"),
    ],
)
def test_invalid_social_accounts_and_location_keep_the_draft(
    client, user, field, value
):
    data = edit_data(client, user)
    data[field] = value
    response = client.post(reverse("profile-settings", args=[user.username]), data)
    assert response.status_code == 400
    assert response.json()["errors"][field]
    assert not UserProfile.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_discord_handle_without_id_is_text_and_blank_location_is_omitted(client, user):
    data = edit_data(client, user)
    data["discord"] = "@ash_road"
    assert (
        client.post(reverse("profile-settings", args=[user.username]), data).status_code
        == 302
    )
    client.logout()
    response = client.get(reverse("user-profile", args=[user.username]))
    profile = response.context["profile"]
    assert profile["contacts"] == [{"text": "Discord: @ash_road", "href": ""}]
    assert not profile["location"]


@pytest.mark.django_db
def test_location_and_social_accounts_participate_in_stale_edit_detection(client, user):
    data = edit_data(client, user)
    profile, _ = UserProfile.objects.get_or_create(user=user)
    profile.location = "New location"
    profile.save()
    data["instagram"] = "old_draft"
    response = client.post(reverse("profile-settings", args=[user.username]), data)
    assert response.status_code == 409
    profile.refresh_from_db()
    assert profile.location == "New location" and not profile.instagram_handle


def test_location_accepts_exactly_twenty_characters():
    form = ProfileSettingsForm({"snapshot": "unused", "location": "W" * 20})
    assert form.is_valid(), form.errors
    assert form.cleaned_data["location"] == "W" * 20


@pytest.mark.parametrize("length,valid", [(150, True), (151, False)])
def test_bio_has_a_150_character_limit(length, valid):
    form = ProfileSettingsForm({"snapshot": "unused", "bio": "a" * length})
    assert form.is_valid() is valid


@pytest.mark.django_db
def test_bio_saves_with_settings_is_escaped_and_can_be_cleared(client, user):
    data = edit_data(client, user)
    data["bio"] = '<script>alert("bio")</script>'
    response = client.post(
        reverse("profile-settings", args=[user.username]), data, follow=True
    )
    assert response.status_code == 200
    assert UserProfile.objects.get(user=user).bio == data["bio"]
    assert data["bio"] not in response.content.decode()
    assert island(response)["bio"] == data["bio"]
    client.logout()
    public = client.get(reverse("user-profile", args=[user.username]))
    assert public.context["profile"]["bio"] == data["bio"]
    assert data["bio"] not in public.content.decode()
    data = edit_data(client, user)
    data["bio"] = ""
    assert (
        client.post(reverse("profile-settings", args=[user.username]), data).status_code
        == 302
    )
    assert UserProfile.objects.get(user=user).bio == ""


@pytest.mark.django_db
def test_bio_validation_preserves_the_draft_and_saved_value(client, user):
    UserProfile.objects.get_or_create(user=user)
    data = edit_data(client, user)
    data["bio"] = "a" * 151
    response = client.post(reverse("profile-settings", args=[user.username]), data)
    assert response.status_code == 400
    assert response.json()["errors"]["bio"]
    assert UserProfile.objects.get(user=user).bio == ""
