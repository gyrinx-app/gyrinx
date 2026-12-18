"""Behaviour of the callout cotton components.

Covers cotton/{callout,box,note,messages,errors}.html.

Components must be exercised via ``render_to_string``. Cotton compiles in the
template loader, so ``Template("<c-callout>x</c-callout>")`` passes the tag
through verbatim. Each probe template needs a unique filename: Django's
``cached.Loader`` would otherwise reuse the first body for every case.
"""

import uuid
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django import forms
from django.conf import settings
from django.contrib import messages as messages_constants
from django.contrib.messages.storage.base import Message
from django.template.loader import render_to_string

TEMPLATE_DIR = Path(settings.BASE_DIR) / "gyrinx" / "templates"


@pytest.fixture
def render(tmp_path):
    """Render a snippet from a uniquely-named on-disk template."""
    written = []

    def _render(source, context=None):
        name = f"_cotton_test_{uuid.uuid4().hex}.html"
        path = TEMPLATE_DIR / name
        path.write_text(source, encoding="utf-8")
        written.append(path)
        return render_to_string(name, context or {})

    yield _render
    for path in written:
        path.unlink(missing_ok=True)


def _soup(html):
    return BeautifulSoup(html, "html.parser")


def _root(html):
    return _soup(html).find(True)


def _classes(element):
    return set(element.get("class") or [])


def callout(render, source, context=None):
    return _soup(render(source, context)).find("div", class_="alert")


# --------------------------------------------------------------------------
# c-callout
# --------------------------------------------------------------------------


def test_confirm_alert_with_heading(render):
    """heading is lead text in a strong; the slot is still rendered beside it."""
    alert = callout(
        render, '<c-callout heading="Are you sure?"><span>detail</span></c-callout>'
    )
    heading = alert.find("strong")
    assert heading is not None and heading.get_text(strip=True) == "Are you sure?"
    detail = alert.find("span")
    assert detail is not None and detail.find_parent("strong") is not heading


def test_icon_override(render):
    """icon replaces the variant default rather than sitting beside it."""
    icons = callout(render, '<c-callout icon="bi-dice-6">Rolled</c-callout>').find_all(
        "i"
    )
    assert len(icons) == 1
    classes = _classes(icons[0])
    assert "bi-dice-6" in classes and "bi-info-circle" not in classes
    assert icons[0].get("aria-hidden") == "true"


def test_iconless_alert_renders_the_slot_without_an_icon(render):
    """icon="none" still shows the slot and does not invent an icon."""
    alert = callout(render, '<c-callout icon="none"><small>E</small></c-callout>')
    assert alert.find("i") is None
    slot = alert.find("small")
    assert slot is not None and slot.get_text(strip=True) == "E"


def test_body_class_flex_row(render):
    """body_class lands on the inner body, not the alert root."""
    alert = callout(
        render,
        '<c-callout body_class="d-flex justify-content-between flex-grow-1">'
        "<span>XP</span></c-callout>",
    )
    body = alert.find("span").parent
    wanted = {"d-flex", "justify-content-between", "flex-grow-1"}
    assert body is not alert and wanted <= _classes(body)
    assert not (wanted & _classes(alert))


def test_dismissible_alert(render):
    """A dismissible callout exposes a close control Bootstrap can dismiss."""
    alert = callout(render, "<c-callout dismissible>Saved</c-callout>")
    assert "Saved" in alert.get_text()
    button = alert.find("button")
    assert button is not None and button.get("type") == "button"
    assert button.get("data-bs-dismiss") == "alert"
    assert "btn-close" in _classes(button)
    assert "alert-dismissible" in _classes(alert)
    assert (button.get("aria-label") or "").strip() or button.get_text(strip=True)


@pytest.mark.parametrize(
    "variant,icon",
    [
        ("success", "bi-check-lg"),
        ("danger", "bi-exclamation-triangle"),
        ("warning", "bi-exclamation-triangle"),
        ("info", "bi-info-circle"),
        ("secondary", "bi-info-circle"),
        ("primary", "bi-info-circle"),
    ],
)
def test_icon_follows_the_variant(render, variant, icon):
    """The variant picks the alert colour and one icon."""
    alert = callout(render, f'<c-callout variant="{variant}">x</c-callout>')
    assert f"alert-{variant}" in _classes(alert)
    icons = alert.find_all("i")
    assert len(icons) == 1
    assert icon in _classes(icons[0])
    assert icons[0].get("aria-hidden") == "true"


def test_unknown_variant_degrades_rather_than_blanking(render):
    alert = callout(render, '<c-callout variant="bogus">Still here</c-callout>')
    assert alert is not None
    assert "Still here" in alert.get_text()
    assert alert.find("i") is not None


def test_caller_class_does_not_replace_the_variant(render):
    """Caller utilities join the alert; they do not replace the variant."""
    alert = callout(
        render, '<c-callout variant="warning" class="mb-0 fs-7">x</c-callout>'
    )
    classes = _classes(alert)
    assert "alert-warning" in classes
    assert {"mb-0", "fs-7"} <= classes


def test_role_defaults_to_alert_and_is_not_duplicated(render):
    out = render("<c-callout>x</c-callout>")
    assert out.count("role=") == 1
    assert 'role="alert"' in out


def test_caller_role_replaces_rather_than_duplicating(render):
    """A hardcoded role would emit twice and the browser would drop the caller's."""
    out = render('<c-callout role="status">x</c-callout>')
    assert out.count("role=") == 1
    assert 'role="status"' in out and 'role="alert"' not in out


# --------------------------------------------------------------------------
# c-box
# --------------------------------------------------------------------------


def test_compact_box_uses_tighter_padding(render):
    default = _classes(_root(render("<c-box>x</c-box>")))
    compact = _classes(_root(render("<c-box compact>x</c-box>")))
    assert "p-3" in default and "p-2" not in default
    assert "p-2" in compact and "p-3" not in compact


def test_box_never_acquires_a_variant(render):
    """A variant prop must not turn the neutral box into a second alert."""
    out = render('<c-box variant="danger">x</c-box>')
    assert "x" in out
    assert "alert" not in out
    assert "bg-danger" not in out and "border-danger" not in out


def test_box_forwards_id_and_style(render):
    box = _root(render('<c-box id="traits" style="max-height:16rem">x</c-box>'))
    assert box.get("id") == "traits"
    assert "max-height:16rem" in (box.get("style") or "")
    assert box.get_text(strip=True) == "x"


# --------------------------------------------------------------------------
# c-note
# --------------------------------------------------------------------------


def test_note_icon_class_colours_the_icon_only(render):
    """icon_class paints the icon. It does not tint the note border."""
    note = _root(render('<c-note icon="warning" icon_class="text-warning">x</c-note>'))
    icon = note.find("i")
    assert {"bi-exclamation-triangle", "text-warning"} <= _classes(icon)
    classes = _classes(note)
    assert "border-warning" not in classes
    assert not any(name.startswith("bg-warning") for name in classes)


def test_note_tint_is_opt_in(render):
    plain = _classes(_root(render('<c-note variant="warning">x</c-note>')))
    tinted = _classes(_root(render('<c-note variant="warning" tinted>x</c-note>')))
    assert "border-warning" in plain and "bg-warning-subtle" not in plain
    assert {"border-warning", "bg-warning-subtle"} <= tinted


def test_note_roomy_uses_roomier_padding(render):
    default = _classes(_root(render('<c-note icon="warning">x</c-note>')))
    roomy = _classes(_root(render('<c-note roomy icon="warning">x</c-note>')))
    assert "p-2" in default and "p-3" not in default
    assert "p-3" in roomy and "p-2" not in roomy


def test_note_align_is_a_prop_not_a_class(render):
    """Two align-items utilities would let Bootstrap source order pick the winner."""
    classes = _classes(
        _root(render('<c-note icon="archive" align="center">x</c-note>'))
    )
    assert "align-items-center" in classes and "align-items-start" not in classes


def test_note_action_slot_stays_outside_the_body(render):
    """The action is a sibling of the body, so it is not trapped in the prose."""
    root = _root(
        render(
            '<c-note icon="archive" align="center" heading="Archived.">'
            '<c-slot name="action"><a href="/u">Unarchive</a></c-slot></c-note>'
        )
    )
    link = root.find("a", href="/u")
    icon = root.find("i")
    body = root.find("strong").parent
    assert icon is not None and "bi-archive" in _classes(icon)
    assert link is not None and link.parent is root
    assert body.name == "div" and body.parent is root and link not in body.descendants
    assert body.get_text(strip=True) == "Archived."
    assert link.get_text(strip=True) == "Unarchive"


def test_note_action_slot_does_not_leak_ambient_context(render):
    """`action` is a very common context name (form action URLs).

    Context isolation is off, so an undeclared named slot resolves against the
    parent context. The c-vars default shadows it.
    """
    out = render(
        '<c-note icon="info">Body</c-note>', {"action": "/n23/campaign/1/leak/"}
    )
    assert "/n23/campaign/1/leak/" not in out


# --------------------------------------------------------------------------
# c-messages
# --------------------------------------------------------------------------


def test_message_variant_keys_on_level_tag_not_tags(render):
    """extra_tags must not turn an error into an info alert (#2001)."""
    message = Message(messages_constants.constants.ERROR, "Kaboom", extra_tags="toast")
    out = render("<c-messages />", {"messages": [message]})
    assert "alert-danger" in out
    assert "alert-info" not in out
    assert "Kaboom" in out


def test_messages_are_dismissible_and_use_the_warning_variant(render):
    message = Message(messages_constants.constants.WARNING, "Careful")
    alert = callout(render, "<c-messages />", {"messages": [message]})
    assert "Careful" in alert.get_text()
    assert "alert-warning" in _classes(alert)
    assert "alert-info" not in _classes(alert)
    button = alert.find("button", attrs={"data-bs-dismiss": "alert"})
    assert button is not None


def test_messages_render_nothing_when_empty(render):
    assert render("<c-messages />", {"messages": []}).strip() == ""


# --------------------------------------------------------------------------
# c-errors
# --------------------------------------------------------------------------


class _RejectingForm(forms.Form):
    name = forms.CharField(required=True)
    step = forms.CharField(widget=forms.HiddenInput, required=True)

    def clean(self):
        raise forms.ValidationError("Whole form is bad")


def test_errors_renders_nothing_for_a_clean_form(render):
    """The guard is inside, so the call site has no branch to forget."""
    assert render('<c-errors :form="form" />', {"form": _RejectingForm()}).strip() == ""


def test_errors_renders_non_field_errors(render):
    form = _RejectingForm(data={})
    form.is_valid()
    out = render('<c-errors :form="form" />', {"form": form})
    assert "Whole form is bad" in out
    assert "alert-danger" in out


def test_errors_have_no_margin_utility(render):
    """A margin utility stacks with the vstack gap the estate sites already use."""
    form = _RejectingForm(data={})
    form.is_valid()
    alerts = _soup(render('<c-errors :form="form" />', {"form": form})).find_all(
        "div", class_="alert"
    )
    assert alerts
    margin = ("m-", "mx-", "my-", "mt-", "mb-", "ms-", "me-")
    assert all(
        not name.startswith(margin) for alert in alerts for name in _classes(alert)
    )


def test_errors_surfaces_hidden_field_errors(render):
    """Errors on a hidden field render nowhere else."""
    form = _RejectingForm(data={})
    form.is_valid()
    out = render('<c-errors :form="form" />', {"form": form})
    assert "step" in out and "This field is required" in out


def test_errors_missing_colon_is_loud_not_silent(render):
    """form="{{ form }}" stringifies the form; the marker makes it findable."""
    form = _RejectingForm(data={})
    form.is_valid()
    out = render('<c-errors form="{{ form }}" />', {"form": form})
    assert "COTTON-MISUSE c-errors" in out


# --------------------------------------------------------------------------
# Escaping
# --------------------------------------------------------------------------


PAYLOAD = '"a" onmouseover=alert(1) "'


def test_slot_content_is_autoescaped(render):
    out = render("<c-box>{{ payload }}</c-box>", {"payload": "<script>x</script>"})
    assert "&lt;script&gt;" in out and "<script>" not in out


def test_declared_props_are_autoescaped_even_via_colon(render):
    assert "&quot;" in render('<c-callout :heading="p">x</c-callout>', {"p": PAYLOAD})
    assert "&quot;" in render('<c-note :heading="p">x</c-note>', {"p": PAYLOAD})


def test_static_attribute_form_is_safe(render):
    out = render('<c-callout title="{{ p }}">x</c-callout>', {"p": PAYLOAD})
    assert "&quot;" in out
    assert 'onmouseover=alert(1) "' not in out.replace("&quot;", "Q")


def test_conditional_inside_a_quoted_value_is_safe(render):
    out = render(
        '<c-box class="{% if wide %}h-100{% endif %}">ok</c-box>', {"wide": True}
    )
    assert "h-100" in _classes(_root(out))
    assert "{%" not in out
