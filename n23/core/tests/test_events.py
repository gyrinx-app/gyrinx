from unittest.mock import Mock, patch

import pytest
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.test import override_settings

from gyrinx.analytics.models import (
    Event,
    EventField,
    EventVerb,
    fingerprint_session,
    get_client_ip,
    log_event,
)
from gyrinx.analytics.nouns import PlatformNoun
from gyrinx.request_context import bind_request_correlation, reset_request_correlation
from n23.content.models import ContentHouse
from n23.core.events import EventNoun
from n23.core.models import List


@pytest.mark.django_db
def test_event_model_creation():
    """Test basic Event model creation."""
    user = User.objects.create_user(username="testuser")
    event = Event.objects.create(
        owner=user,
        noun=EventNoun.LIST,
        verb=EventVerb.CREATE,
        ip_address="192.168.1.1",
        session_fingerprint="a" * 64,
        context={"list_name": "Test List"},
    )

    assert event.owner == user
    assert event.noun == EventNoun.LIST
    assert event.verb == EventVerb.CREATE
    assert event.ip_address == "192.168.1.1"
    assert event.session_fingerprint == "a" * 64
    assert event.context == {"list_name": "Test List"}
    assert str(event).startswith("testuser create list at")


@pytest.mark.django_db
def test_event_with_object_reference():
    """Test Event creation with object reference."""
    user = User.objects.create_user(username="testuser")
    house = ContentHouse.objects.create(name="Test House")
    list_obj = List.objects.create(owner=user, name="Test List", content_house=house)

    event = Event.objects.create(
        owner=user,
        noun=EventNoun.LIST,
        verb=EventVerb.UPDATE,
        object_id=list_obj.pk,
        object_type=ContentType.objects.get_for_model(List),
    )

    assert event.object_id == list_obj.pk
    assert event.object_type == ContentType.objects.get_for_model(List)
    assert event.object == list_obj


@pytest.mark.django_db
def test_log_event_utility():
    """Test the log_event utility function."""
    user = User.objects.create_user(username="testuser")
    house = ContentHouse.objects.create(name="Test House")
    list_obj = List.objects.create(owner=user, name="Test List", content_house=house)

    event = log_event(
        user=user,
        noun=EventNoun.LIST,
        verb=EventVerb.CREATE,
        object=list_obj,
        ip_address="192.168.1.1",
        list_name="Test List",
        fighter_count=5,
    )

    assert event.owner == user
    assert event.noun == EventNoun.LIST
    assert event.verb == EventVerb.CREATE
    assert event.object_id == list_obj.pk
    assert event.object_type == ContentType.objects.get_for_model(List)
    assert event.ip_address == "192.168.1.1"
    assert event.context == {"list_name": "Test List", "fighter_count": 5}


@pytest.mark.django_db
def test_log_event_persists_bound_request_correlation(user):
    token = bind_request_correlation("a" * 32, "b" * 32)
    try:
        event = log_event(user=user, noun=EventNoun.LIST, verb=EventVerb.CREATE)
    finally:
        reset_request_correlation(token)

    assert event.request_id == "a" * 32
    assert event.trace_id == "b" * 32


@pytest.mark.django_db
def test_log_event_without_object():
    """Test log_event without an object reference."""
    user = User.objects.create_user(username="testuser")

    event = log_event(
        user=user,
        noun=PlatformNoun.USER,
        verb=EventVerb.UPDATE,
        ip_address="192.168.1.1",
        field=EventField.PASSWORD,
    )

    assert event.owner == user
    assert event.noun == PlatformNoun.USER
    assert event.verb == EventVerb.UPDATE
    assert event.object_id is None
    assert event.object_type is None
    assert event.field == EventField.PASSWORD
    assert event.context == {}


@pytest.mark.django_db
def test_log_event_with_request_and_session():
    """Test log_event with request object containing session."""
    user = User.objects.create_user(username="testuser")

    # Mock request object with session
    mock_request = Mock()
    mock_request.session.session_key = "test-session-456"
    mock_request.META = {"REMOTE_ADDR": "192.168.1.2"}

    event = log_event(
        user=user,
        noun=EventNoun.LIST,
        verb=EventVerb.CREATE,
        request=mock_request,
    )

    assert event.owner == user
    assert event.noun == EventNoun.LIST
    assert event.verb == EventVerb.CREATE
    assert event.session_fingerprint == fingerprint_session("test-session-456")
    assert event.session_fingerprint != "test-session-456"
    assert event.ip_address == "192.168.1.2"


@pytest.mark.django_db
def test_log_event_with_request_no_session():
    """Test log_event with request but no session (e.g., API calls)."""
    user = User.objects.create_user(username="testuser")

    # Mock request object without session
    mock_request = Mock()
    mock_request.session = None
    mock_request.META = {"REMOTE_ADDR": "192.168.1.3"}

    event = log_event(
        user=user,
        noun=PlatformNoun.USER,
        verb=EventVerb.VIEW,
        request=mock_request,
    )

    assert event.owner == user
    assert event.session_fingerprint is None
    assert event.ip_address == "192.168.1.3"


@pytest.mark.django_db
@patch("gyrinx.analytics.models.track")
def test_event_logging_to_stream(mock_track):
    """Test that events are logged to the log stream."""
    user = User.objects.create_user(username="testuser")

    event = Event.objects.create(
        owner=user,
        noun=EventNoun.LIST,
        verb=EventVerb.CREATE,
        ip_address="192.168.1.1",
        session_fingerprint="b" * 64,
        context={"list_name": "Test List"},
    )

    # Check that logger.info was called
    mock_track.assert_called_once()

    # Verify the log message
    call_args = mock_track.call_args.args
    call_kwargs = mock_track.call_args.kwargs
    assert call_args[0] == "event_create_list"

    # Verify the extra data contains JSON
    event_data = dict(call_kwargs)
    assert event_data["id"] == str(event.id)
    assert event_data["username"] == "testuser"
    assert event_data["noun"] == EventNoun.LIST
    assert event_data["verb"] == EventVerb.CREATE
    assert event_data["ip_address"] == "192.168.1.1"
    assert event_data["session_fingerprint"] == "b" * 64
    assert "session_id" not in event_data
    assert event_data["field"] is None
    assert event_data["context"] == {"list_name": "Test List"}


@pytest.mark.django_db
@patch("gyrinx.analytics.models.track")
def test_event_redacts_secret_context_before_storage_and_streaming(mock_track):
    user = User.objects.create_user(username="testuser")
    event = Event.objects.create(
        owner=user,
        noun=PlatformNoun.USER,
        verb=EventVerb.LOGIN,
        context={
            "login_method": "email",
            "session_key": "bearer-value",
            "password1": "first-password",
            "new_password2": "second-password",
            "oldpassword": "old-password",
            "csrfmiddlewaretoken": "csrf-secret",
            "apiKey": "api-secret",
            "nested": [{"auth_token": "another-bearer-value"}],
            "nested_tuple": ({"auth_token": "tuple-bearer-value"},),
        },
    )

    expected = {
        "login_method": "email",
        "session_key": "[redacted]",
        "password1": "[redacted]",
        "new_password2": "[redacted]",
        "oldpassword": "[redacted]",
        "csrfmiddlewaretoken": "[redacted]",
        "apiKey": "[redacted]",
        "nested": [{"auth_token": "[redacted]"}],
        "nested_tuple": [{"auth_token": "[redacted]"}],
    }
    assert Event.objects.get(pk=event.pk).context == expected
    assert mock_track.call_args.kwargs["context"] == expected


@pytest.mark.django_db
def test_event_noun_choices():
    """Test EventNoun enum values."""
    assert EventNoun.LIST == "list"
    assert EventNoun.LIST_FIGHTER == "list_fighter"
    assert EventNoun.CAMPAIGN == "campaign"
    assert EventNoun.BATTLE == "battle"
    assert EventNoun.EQUIPMENT_ASSIGNMENT == "equipment_assignment"
    assert EventNoun.SKILL_ASSIGNMENT == "skill_assignment"
    assert PlatformNoun.USER == "user"
    assert EventNoun.UPLOAD == "upload"
    assert EventNoun.FIGHTER_ADVANCEMENT == "fighter_advancement"
    assert EventNoun.CAMPAIGN_ACTION == "campaign_action"
    assert EventNoun.CAMPAIGN_RESOURCE == "campaign_resource"
    assert EventNoun.CAMPAIGN_ASSET == "campaign_asset"


@pytest.mark.django_db
def test_event_verb_choices():
    """Test EventVerb enum values."""
    assert EventVerb.CREATE == "create"
    assert EventVerb.UPDATE == "update"
    assert EventVerb.DELETE == "delete"
    assert EventVerb.ARCHIVE == "archive"
    assert EventVerb.RESTORE == "restore"
    assert EventVerb.VIEW == "view"
    assert EventVerb.CLONE == "clone"
    assert EventVerb.JOIN == "join"
    assert EventVerb.LEAVE == "leave"
    assert EventVerb.ASSIGN == "assign"
    assert EventVerb.UNASSIGN == "unassign"
    assert EventVerb.ACTIVATE == "activate"
    assert EventVerb.DEACTIVATE == "deactivate"
    assert EventVerb.SUBMIT == "submit"
    assert EventVerb.APPROVE == "approve"
    assert EventVerb.REJECT == "reject"
    assert EventVerb.IMPORT == "import"
    assert EventVerb.EXPORT == "export"
    assert EventVerb.LOGIN == "login"
    assert EventVerb.LOGOUT == "logout"
    assert EventVerb.SIGNUP == "signup"


@pytest.mark.django_db
def test_event_subnoun_enum():
    """Test EventSubNoun enum values."""
    assert EventField.PASSWORD == "password"
    assert EventField.EMAIL == "email"


@pytest.mark.django_db
def test_create_list_view_logs_event(client, user, content_house):
    """Test that creating a list via the view logs an event."""
    from django.urls import reverse

    client.force_login(user)

    # Clear any existing events
    Event.objects.all().delete()

    # Create a list via the view
    response = client.post(
        reverse("core:lists-new"),
        {
            "name": "My Test Gang",
            "content_house": content_house.id,
            "public": True,
        },
    )

    # Should redirect after successful creation
    assert response.status_code == 302

    # Check that the list was created
    lst = List.objects.get(name="My Test Gang")
    assert lst.owner == user
    assert lst.content_house == content_house

    # Check that an event was logged
    assert Event.objects.count() == 1
    event = Event.objects.first()
    assert event.owner == user
    assert event.noun == EventNoun.LIST
    assert event.verb == EventVerb.CREATE
    assert event.object_id == lst.id
    assert event.object_type.model == "list"
    assert event.context["list_name"] == "My Test Gang"
    assert event.context["content_house"] == content_house.name
    assert event.context["public"] is True

    # Two editions write to this table, so the row has to say which one it
    # came from. Nothing in the view passes it — it follows from the noun.
    assert event.edition == "n23"

    # Check that session ID was captured
    assert event.session_fingerprint is not None


@pytest.mark.django_db
@patch("gyrinx.analytics.models.Event.objects.create")
@patch("gyrinx.analytics.models.logger")
def test_log_event_error_handling(mock_logger, mock_create):
    """Test that log_event handles errors gracefully."""
    user = User.objects.create_user(username="testuser")

    # Make Event.objects.create raise an exception
    mock_create.side_effect = Exception("Database error password=secret")

    # This should not raise an exception
    result = log_event(
        user=user,
        noun=PlatformNoun.USER,
        verb=EventVerb.UPDATE,
        field=EventField.PASSWORD,
        password="secret",
    )

    # Should return None when error occurs
    assert result is None

    # Verify create was attempted
    assert mock_create.called
    assert "secret" not in str(mock_logger.error.call_args)


@pytest.mark.django_db
@patch("gyrinx.analytics.models.track")
@patch("gyrinx.analytics.models.logger")
def test_event_save_logging_error_handling(mock_logger, mock_track):
    """Test that Event.save handles logging errors gracefully."""
    user = User.objects.create_user(username="testuser")

    # Make json.dumps fail by causing logger.info to raise
    mock_track.side_effect = Exception("Logging error")

    # This should not raise an exception
    event = Event.objects.create(
        owner=user,
        noun=PlatformNoun.USER,
        verb=EventVerb.LOGIN,
    )

    # Event should still be created successfully
    assert event.id is not None
    assert Event.objects.count() == 1

    # Streaming exceptions may echo payload values, so only their type is logged.
    mock_logger.error.assert_called_once_with(
        "Failed to log event to stream", extra={"error_type": "Exception"}
    )


@override_settings(TRUSTED_X_FORWARDED_FOR_HOPS=2)
def test_get_client_ip_with_x_forwarded_for():
    """Test get_client_ip with X-Forwarded-For header."""
    mock_request = Mock()
    mock_request.META = {
        "HTTP_X_FORWARDED_FOR": "192.168.1.100, 10.0.0.1, 172.16.0.1",
        "REMOTE_ADDR": "10.0.0.1",
    }

    ip = get_client_ip(mock_request)
    assert ip == "10.0.0.1"


@override_settings(TRUSTED_X_FORWARDED_FOR_HOPS=2)
def test_get_client_ip_with_single_x_forwarded_for():
    """Test get_client_ip with single IP in X-Forwarded-For."""
    mock_request = Mock()
    mock_request.META = {
        "HTTP_X_FORWARDED_FOR": "192.168.1.100",
        "REMOTE_ADDR": "10.0.0.1",
    }

    ip = get_client_ip(mock_request)
    assert ip == "10.0.0.1"


def test_get_client_ip_with_x_real_ip():
    """Test get_client_ip with X-Real-IP header."""
    mock_request = Mock()
    mock_request.META = {"HTTP_X_REAL_IP": "192.168.1.200", "REMOTE_ADDR": "10.0.0.1"}

    ip = get_client_ip(mock_request)
    assert ip == "10.0.0.1"


def test_get_client_ip_fallback_to_remote_addr():
    """Test get_client_ip falls back to REMOTE_ADDR when no proxy headers."""
    mock_request = Mock()
    mock_request.META = {"REMOTE_ADDR": "192.168.1.1"}

    ip = get_client_ip(mock_request)
    assert ip == "192.168.1.1"


def test_get_client_ip_with_no_request():
    """Test get_client_ip with no request returns None."""
    ip = get_client_ip(None)
    assert ip is None


@override_settings(TRUSTED_X_FORWARDED_FOR_HOPS=2)
def test_get_client_ip_with_spaces_in_header():
    """Test get_client_ip handles spaces in X-Forwarded-For."""
    mock_request = Mock()
    mock_request.META = {
        "HTTP_X_FORWARDED_FOR": " 192.168.1.100 , 10.0.0.1 ",
        "REMOTE_ADDR": "10.0.0.1",
    }

    ip = get_client_ip(mock_request)
    assert ip == "192.168.1.100"


@pytest.mark.django_db
@override_settings(TRUSTED_X_FORWARDED_FOR_HOPS=2)
def test_log_event_with_x_forwarded_for():
    """Test log_event extracts IP from X-Forwarded-For header."""
    user = User.objects.create_user(username="testuser")

    mock_request = Mock()
    mock_request.session.session_key = "test-session"
    mock_request.META = {
        "HTTP_X_FORWARDED_FOR": "203.0.113.8, 192.168.1.100, 10.0.0.1",
        "REMOTE_ADDR": "10.0.0.1",
    }

    event = log_event(
        user=user,
        noun=PlatformNoun.USER,
        verb=EventVerb.LOGIN,
        request=mock_request,
    )

    assert event.ip_address == "192.168.1.100"


@override_settings(TRUSTED_X_FORWARDED_FOR_HOPS=2)
def test_get_client_ip_rejects_malformed_trusted_entry():
    mock_request = Mock()
    mock_request.META = {
        "HTTP_X_FORWARDED_FOR": "203.0.113.8, forged, 10.0.0.1",
        "REMOTE_ADDR": "192.0.2.4",
    }
    assert get_client_ip(mock_request) == "192.0.2.4"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "user_agent",
    [
        "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Amazonbot/0.1; +https://developer.amazon.com/support/amazonbot) Chrome/119.0.6045.214 Safari/537.36",
        "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
        "Mozilla/5.0 (Linux; Android 5.0) AppleWebKit/537.36 (compatible; Bytespider; spider-feedback@bytedance.com)",
        "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    ],
)
def test_log_event_skips_crawler_user_agents(user_agent):
    """Crawler requests must not be recorded as engagement events."""
    from django.test import RequestFactory

    request = RequestFactory().get("/", HTTP_USER_AGENT=user_agent)
    result = log_event(
        user=None, noun=EventNoun.LIST_FIGHTER, verb=EventVerb.VIEW, request=request
    )
    assert result is None
    assert Event.objects.count() == 0


@pytest.mark.django_db
def test_bot_user_agent_cannot_suppress_login_audit(user):
    from django.test import RequestFactory

    request = RequestFactory().post(
        "/accounts/login/", HTTP_USER_AGENT="Mozilla/5.0 SQLSpider/1.5"
    )
    event = log_event(
        user=user, noun=PlatformNoun.USER, verb=EventVerb.LOGIN, request=request
    )

    assert event is not None
    assert Event.objects.filter(pk=event.pk).exists()


@pytest.mark.django_db
def test_log_event_records_normal_user_agents():
    """An ordinary browser UA still produces an event."""
    from django.test import RequestFactory

    request = RequestFactory().get(
        "/",
        HTTP_USER_AGENT="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Safari/605.1.15",
    )
    user = User.objects.create_user(username="humanuser")
    result = log_event(
        user=user, noun=EventNoun.LIST_FIGHTER, verb=EventVerb.VIEW, request=request
    )
    assert result is not None
    assert Event.objects.count() == 1


@pytest.mark.django_db
def test_log_event_without_request_still_records():
    """Internal calls that pass no request are unaffected by the bot filter."""
    user = User.objects.create_user(username="internaluser")
    result = log_event(user=user, noun=EventNoun.LIST, verb=EventVerb.CREATE)
    assert result is not None
