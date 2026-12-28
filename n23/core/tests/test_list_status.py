import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from n23.content.models import ContentFighter, ContentHouse
from n23.core.models.campaign import Campaign
from n23.core.models.list import List, ListFighter

User = get_user_model()


@pytest.mark.django_db
def test_list_default_status():
    """Test that new lists default to list building status."""
    user = User.objects.create_user(username="testuser", password="password")
    house = ContentHouse.objects.create(name="Test House")

    list_obj = List.objects.create_with_user(
        user=user,
        name="Test List",
        owner=user,
        content_house=house,
    )

    assert list_obj.status == List.LIST_BUILDING
    assert list_obj.is_list_building
    assert not list_obj.is_campaign_mode
    assert list_obj.original_list is None
    assert list_obj.campaign is None


@pytest.mark.django_db
def test_campaign_start_clones_lists(django_capture_on_commit_callbacks):
    """Test that starting a campaign clones all associated lists."""
    user = User.objects.create_user(username="testuser", password="password")
    house = ContentHouse.objects.create(name="Test House")

    # Create a campaign
    campaign = Campaign.objects.create_with_user(
        user=user,
        name="Test Campaign",
        owner=user,
    )

    # Create a list with a fighter
    original_list = List.objects.create_with_user(
        user=user,
        name="Test List",
        owner=user,
        content_house=house,
    )

    # Add a fighter to the list
    content_fighter = ContentFighter.objects.create(
        type="Test Fighter",
        category="leader",
        house=house,
    )
    ListFighter.objects.create(
        name="Fighter 1",
        owner=user,
        list=original_list,
        content_fighter=content_fighter,
    )

    # Add list to campaign
    campaign.lists.add(original_list)

    # Start the campaign (Phase 2 clone tasks run on commit)
    with django_capture_on_commit_callbacks(execute=True):
        assert campaign.start_campaign()

    # Check that the original list is no longer in the campaign
    assert original_list not in campaign.lists.all()

    # Check that a clone was created
    assert campaign.lists.count() == 1
    cloned_list: List = campaign.lists.first()

    # Verify clone properties
    assert cloned_list.name == original_list.name
    assert cloned_list.owner == original_list.owner
    assert cloned_list.status == List.CAMPAIGN_MODE
    assert cloned_list.is_campaign_mode
    assert cloned_list.original_list == original_list
    assert cloned_list.campaign == campaign
    assert cloned_list.public == original_list.public

    # Verify fighters were cloned, including stash
    list_fighters = cloned_list.fighters()
    assert list_fighters.count() == 2
    stash_fighter: ListFighter = list_fighters.first()
    assert stash_fighter.name == "Stash"
    assert stash_fighter.is_stash

    cloned_fighter = (
        cloned_list.fighters().exclude(content_fighter__is_stash=True).first()
    )
    assert cloned_fighter.name == "Fighter 1"
    assert cloned_fighter.content_fighter == content_fighter


@pytest.mark.django_db
def test_list_visibility_in_views(client):
    """Test that campaign mode lists are not visible in normal list views."""
    user = User.objects.create_user(username="testuser", password="password")
    house = ContentHouse.objects.create(name="Test House")

    # Create a normal list
    normal_list = List.objects.create_with_user(
        user=user,
        name="Normal List",
        owner=user,
        content_house=house,
        public=True,
    )

    # Create a campaign mode list
    campaign_list = List.objects.create_with_user(
        user=user,
        name="Campaign List",
        owner=user,
        content_house=house,
        public=True,
        status=List.CAMPAIGN_MODE,
    )

    # Check public lists view
    response = client.get(reverse("core:lists"))
    assert response.status_code == 200
    assert normal_list in response.context["lists"]
    assert campaign_list in response.context["lists"]

    # Check user profile
    response = client.get(reverse("core:user", args=[user.username]))
    assert response.status_code == 200
    assert response.context["profile"]["listing"]["title"] == "Campaign Gangs"
    assert reverse("core:list", args=[campaign_list.pk]) in {
        row["href"] for row in response.context["profile"]["listing"]["rows"]
    }
    building = client.get(
        reverse("core:user", args=[user.username]), {"category": "lists"}
    )
    building_links = {
        row["href"] for row in building.context["profile"]["listing"]["rows"]
    }
    assert reverse("core:list", args=[normal_list.pk]) in building_links
    assert reverse("core:list", args=[campaign_list.pk]) not in building_links

    # Check index page for logged in user
    client.login(username="testuser", password="password")
    client.cookies["edition"] = "n23"
    response = client.get(reverse("core:index"))
    assert response.status_code == 200
    assert normal_list in response.context["lists"]
    assert campaign_list not in response.context["lists"]


@pytest.mark.django_db
def test_campaign_add_lists_filtering(client):
    """Test that only list building mode lists can be added to campaigns."""
    owner = User.objects.create_user(username="owner", password="password")
    house = ContentHouse.objects.create(name="Test House")

    campaign = Campaign.objects.create_with_user(
        user=owner,
        name="Test Campaign",
        owner=owner,
    )

    # Create various lists
    building_list = List.objects.create_with_user(
        user=owner,
        name="Building List",
        owner=owner,
        content_house=house,
        status=List.LIST_BUILDING,
    )

    campaign_list = List.objects.create_with_user(
        user=owner,
        name="Campaign List",
        owner=owner,
        content_house=house,
        status=List.CAMPAIGN_MODE,
    )

    client.login(username="owner", password="password")
    response = client.get(reverse("core:campaign-add-lists", args=[campaign.id]))
    assert response.status_code == 200

    # Only building list should be available
    assert building_list in response.context["lists"]
    assert campaign_list not in response.context["lists"]


@pytest.mark.django_db
def test_active_campaign_clones_display(client, django_capture_on_commit_callbacks):
    """Test that active campaign clones are shown on the original list."""
    user = User.objects.create_user(username="testuser", password="password")
    house = ContentHouse.objects.create(name="Test House")
    client.login(username="testuser", password="password")

    # Create original list
    original_list = List.objects.create_with_user(
        user=user,
        name="Original List",
        owner=user,
        content_house=house,
    )

    # Create campaign and add list
    campaign = Campaign.objects.create_with_user(
        user=user,
        name="Test Campaign",
        owner=user,
    )
    campaign.lists.add(original_list)

    # Start campaign to create clone (Phase 2 clone tasks run on commit)
    with django_capture_on_commit_callbacks(execute=True):
        campaign.start_campaign()

    # View the original list
    response = client.get(reverse("core:list", args=[original_list.id]))
    assert response.status_code == 200
    # Check that the list shows the "Active in Campaigns" link
    assert b"Active in Campaigns" in response.content
    assert (
        reverse("core:list-campaign-clones", args=[original_list.id]).encode()
        in response.content
    )


@pytest.mark.django_db
def test_list_campaign_clones_view(client):
    """Test the list campaign clones view."""
    user = User.objects.create_user(username="testuser", password="password")
    house = ContentHouse.objects.create(name="Test House")
    client.login(username="testuser", password="password")

    # Create original list
    original_list = List.objects.create_with_user(
        user=user,
        name="Original List",
        owner=user,
        content_house=house,
    )

    # Create two campaigns and add list to each
    campaign1 = Campaign.objects.create_with_user(
        user=user,
        name="Campaign 1",
        owner=user,
    )
    campaign2 = Campaign.objects.create_with_user(
        user=user,
        name="Campaign 2",
        owner=user,
    )

    campaign1.lists.add(original_list)
    campaign2.lists.add(original_list)

    # Start both campaigns to create clones
    campaign1.start_campaign()
    campaign2.start_campaign()

    # View the campaign clones page
    response = client.get(reverse("core:list-campaign-clones", args=[original_list.id]))
    assert response.status_code == 200

    # Check that both campaign clones are shown
    assert b"Campaign 1" in response.content
    assert b"Campaign 2" in response.content
    assert b"Original List" in response.content

    # Check that the table is shown (not the "no campaign versions" message)
    assert b"This list has no campaign versions" not in response.content

    # Check for status badges
    assert b"In Progress" in response.content


@pytest.mark.django_db
def test_campaign_list_shows_original():
    """Test that campaign lists show link to original list."""
    user = User.objects.create_user(username="testuser", password="password")
    house = ContentHouse.objects.create(name="Test House")

    original_list = List.objects.create_with_user(
        user=user,
        name="Original List",
        owner=user,
        content_house=house,
    )

    campaign = Campaign.objects.create_with_user(
        user=user,
        name="Test Campaign",
        owner=user,
    )

    # Clone list for campaign
    campaign_list = original_list.clone(for_campaign=campaign)

    # Verify the clone references the original
    assert campaign_list.original_list == original_list
    assert campaign_list.campaign == campaign
    assert campaign_list.status == List.CAMPAIGN_MODE
    assert campaign_list.public == original_list.public


@pytest.mark.django_db
def test_regular_clone_preserves_public_flag():
    """Test that regular cloning preserves the public/private flag."""
    user = User.objects.create_user(username="testuser", password="password")
    house = ContentHouse.objects.create(name="Test House")

    # Create a public list
    public_list = List.objects.create_with_user(
        user=user,
        name="Public List",
        owner=user,
        content_house=house,
        public=True,
    )

    # Clone it normally (not for campaign)
    regular_clone = public_list.clone()
    assert regular_clone.public is True
    assert regular_clone.name == "Public List (Clone)"

    # Create a private list
    private_list = List.objects.create_with_user(
        user=user,
        name="Private List",
        owner=user,
        content_house=house,
        public=False,
    )

    # Clone it normally
    private_clone = private_list.clone()
    assert private_clone.public is False
    assert private_clone.name == "Private List (Clone)"


@pytest.mark.django_db
def test_can_add_lists_to_in_progress_campaign(client):
    """Test that lists can be added to a campaign after it starts with confirmation."""
    from n23.core.models.invitation import CampaignInvitation

    campaign_owner = User.objects.create_user(
        username="campaign_owner", password="password"
    )
    list_owner = User.objects.create_user(username="list_owner", password="password")
    house = ContentHouse.objects.create(name="Test House")
    client.login(username="campaign_owner", password="password")

    # Create campaign and list
    campaign = Campaign.objects.create_with_user(
        user=campaign_owner,
        name="Test Campaign",
        owner=campaign_owner,
    )

    list1 = List.objects.create_with_user(
        user=campaign_owner,
        name="List 1",
        owner=campaign_owner,
        content_house=house,
    )

    # Add list to campaign before starting
    campaign.lists.add(list1)

    # Start the campaign
    campaign.start_campaign()
    assert campaign.is_in_progress

    # Create another list to try to add (owned by different user)
    list2 = List.objects.create_with_user(
        user=list_owner,
        name="List 2",
        owner=list_owner,
        content_house=house,
    )
    list2.public = True
    list2.save()

    # Try to access add lists page - should be accessible
    response = client.get(reverse("core:campaign-add-lists", args=[campaign.id]))
    assert response.status_code == 200

    # Try to POST a new list - should create invitation and redirect
    response = client.post(
        reverse("core:campaign-add-lists", args=[campaign.id]), {"list_id": list2.id}
    )
    assert response.status_code == 302  # Redirects after creating invitation

    # Verify invitation was created
    invitation = CampaignInvitation.objects.get(campaign=campaign, list=list2)
    assert invitation.status == CampaignInvitation.PENDING

    # Check campaign view shows "Add Lists" button
    response = client.get(reverse("core:campaign", args=[campaign.id]))
    assert response.status_code == 200
    assert b"Add Gangs" in response.content


@pytest.mark.django_db
def test_prevent_duplicate_list_in_campaign(client):
    """Test that a list can't be added to a campaign if it's already there."""
    user = User.objects.create_user(username="testuser", password="password")
    house = ContentHouse.objects.create(name="Test House")
    client.login(username="testuser", password="password")

    # Create list and campaign
    original_list = List.objects.create_with_user(
        user=user,
        name="Test List",
        owner=user,
        content_house=house,
    )

    campaign = Campaign.objects.create_with_user(
        user=user,
        name="Test Campaign",
        owner=user,
    )

    # Add list to campaign (but don't start it yet)
    campaign.lists.add(original_list)

    # Access add lists page - should work since campaign hasn't started
    response = client.get(reverse("core:campaign-add-lists", args=[campaign.id]))
    assert response.status_code == 200

    # Original list should not be available since it's already added
    assert original_list not in response.context["lists"]


@pytest.mark.django_db
def test_list_with_campaign_mode_but_no_campaign(client):
    """Test that a list with campaign mode but no campaign doesn't cause errors."""
    user = User.objects.create_user(username="testuser", password="password")
    house = ContentHouse.objects.create(name="Test House")
    client.login(username="testuser", password="password")

    # Create a list with campaign mode status but no associated campaign
    # This simulates the error condition from the issue
    campaign_list = List.objects.create_with_user(
        user=user,
        name="Campaign List without Campaign",
        owner=user,
        content_house=house,
        status=List.CAMPAIGN_MODE,
        # Intentionally not setting campaign=... here
    )

    # Verify the list is in campaign mode but has no campaign
    assert campaign_list.is_campaign_mode
    assert campaign_list.campaign is None

    # Access the list detail page - this should NOT cause an error
    response = client.get(reverse("core:list", args=[campaign_list.id]))
    assert response.status_code == 200

    # The page should render successfully and contain the list name
    assert b"Campaign List without Campaign" in response.content

    # Should NOT show campaign-only UI (the campaign Actions/Assets cards) since
    # there's no campaign.
    assert b"list-card-actions" not in response.content
    assert b"list-card-assets" not in response.content


@pytest.mark.django_db
def test_summary_cards_collapse_state_from_url(client, user, list_with_campaign):
    """Campaign summary cards collapse by default; they open only for ?<card>_open=1."""
    client.force_login(user)
    url = reverse("core:list", args=[list_with_campaign.id])

    # Default: cards present (with URL-sync hooks) but not expanded.
    html = client.get(url).content.decode()
    assert 'id="list-card-actions"' in html
    assert 'data-gy-collapse-url="actions_open"' in html
    assert "list-card-collapse show" not in html

    # Explicit open via the "1" value.
    html_open = client.get(url + "?actions_open=1").content.decode()
    assert "list-card-collapse show" in html_open

    # A non-"1" value must NOT open the card (guards against a truthy-string bug
    # where ?actions_open=0 would expand it).
    html_zero = client.get(url + "?actions_open=0").content.decode()
    assert "list-card-collapse show" not in html_zero


@pytest.mark.django_db
def test_summary_cards_not_collapsible_in_print(client, user, list_with_campaign):
    """Print output renders the card bodies without a collapse wrapper or toggles."""
    client.force_login(user)
    html = client.get(
        reverse("core:list-print", args=[list_with_campaign.id])
    ).content.decode()
    assert "list-card-collapse" not in html
    assert 'data-bs-toggle="collapse"' not in html
