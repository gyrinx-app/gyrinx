import pytest
from django.contrib.auth.models import AnonymousUser, Group, User
from django.template import Context, Template

from gyrinx.site.templatetags.group_tags import in_group


@pytest.mark.django_db
def test_in_group_filter_with_member():
    """Test that in_group returns True when user is in the group."""
    user = User.objects.create_user(username="testuser", password="testpass")
    group = Group.objects.create(name="Campaigns Alpha")
    user.groups.add(group)

    assert in_group(user, "Campaigns Alpha") is True


@pytest.mark.django_db
def test_in_group_filter_with_non_member():
    """Test that in_group returns False when user is not in the group."""
    user = User.objects.create_user(username="testuser", password="testpass")
    Group.objects.create(name="Campaigns Alpha")  # Group exists but user not in it

    assert in_group(user, "Campaigns Alpha") is False


@pytest.mark.django_db
def test_in_group_filter_with_nonexistent_group():
    """Test that in_group returns False when group doesn't exist."""
    user = User.objects.create_user(username="testuser", password="testpass")

    assert in_group(user, "Nonexistent Group") is False


@pytest.mark.django_db
def test_in_group_filter_with_anonymous_user():
    """Test that in_group returns False for anonymous users."""
    anonymous_user = AnonymousUser()
    Group.objects.create(name="Campaigns Alpha")

    assert in_group(anonymous_user, "Campaigns Alpha") is False


@pytest.mark.django_db
def test_in_group_filter_with_none_user():
    """Test that in_group returns False when user is None."""
    Group.objects.create(name="Campaigns Alpha")

    assert in_group(None, "Campaigns Alpha") is False


@pytest.mark.django_db
def test_in_group_filter_in_template():
    """Test that the in_group filter works correctly in templates."""
    user = User.objects.create_user(username="testuser", password="testpass")
    group = Group.objects.create(name="Campaigns Alpha")
    user.groups.add(group)

    template = Template(
        "{% load group_tags %}"
        '{% if user|in_group:"Campaigns Alpha" %}VISIBLE{% else %}HIDDEN{% endif %}'
    )
    context = Context({"user": user})
    result = template.render(context)

    assert result == "VISIBLE"
