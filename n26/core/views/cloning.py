"""Copy a gang or one of its models from a named form."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse

from n26.core.views.permissions import _any_gang_or_404, _own_miniature_or_404


def _owner_crumb(user):
    """The owner's name and badge, or None when the gang has no owner.

    Gang.owner may be empty. person_link reads the username, so that case
    stays out of the trail and the page still renders.
    """
    if user is None:
        return None
    from n26.core.people import person_link

    badges = {}
    person = person_link(user, badges)
    person["badge"] = badges.get(person.get("badge"))
    return {"label": "", "person": person}


def _trail(*crumbs):
    return [crumb for crumb in crumbs if crumb is not None]


def _crumb(label, href=""):
    crumb = {"label": label, "person": None}
    if href:
        crumb["href"] = href
    return crumb


def _clone_form_props(
    request,
    form,
    *,
    title,
    lead,
    action,
    submit_label,
    cancel_url,
    section_title,
    field_id,
    breadcrumbs,
):
    """Project the named clone form for the clone-form island.

    The island posts the name field this form validates.
    """
    from django.middleware.csrf import get_token

    value = form["name"].value()
    return {
        "title": title,
        "lead": lead,
        "action": action,
        "csrfToken": get_token(request),
        "submitLabel": submit_label,
        "cancelUrl": cancel_url,
        "sectionTitle": section_title,
        "fieldId": field_id,
        "name": {
            "label": form["name"].label,
            "value": "" if value is None else str(value),
            "errors": list(form["name"].errors),
            "maxLength": form.fields["name"].max_length,
        },
        "errors": list(form.non_field_errors()),
        "breadcrumbs": breadcrumbs,
    }


@login_required
def clone_gang(request, pk):
    """Copy a shared gang into a new gang owned by the reader."""
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.cloning import clone_name
    from n26.core.forms import CloneGangForm
    from n26.core.operations import Refusal
    from n26.core.operations import clone_gang as perform_clone

    source = _any_gang_or_404(request, pk)
    if request.method == "POST":
        form = CloneGangForm(request.POST)
        if form.is_valid():
            try:
                cloned = perform_clone(
                    source,
                    name=form.cleaned_data["name"],
                    owner=request.user,
                    actor=request.user,
                )
            except Refusal as refusal:
                form.add_error(None, str(refusal))
            else:
                record(
                    request,
                    N26Noun.GANG,
                    EventVerb.CLONE,
                    cloned,
                    source_gang_id=str(source.pk),
                    source_gang_name=source.name,
                )
                messages.success(request, f"Cloned {source.name} as {cloned.name}.")
                return redirect("n26-gang", pk=cloned.pk)
    else:
        form = CloneGangForm(initial={"name": clone_name(source.name)})

    gang_url = reverse("n26-gang", args=[source.pk])
    return render(
        request,
        "n26/clone_gang.html",
        {
            "source": source,
            "form": form,
            "clone_form": _clone_form_props(
                request,
                form,
                title=f"Clone {source.name}",
                lead=(
                    "The new gang will have the same models, equipment and "
                    "current credits."
                ),
                action=reverse("n26-clone-gang", args=[source.pk]),
                submit_label="Clone gang",
                cancel_url=gang_url,
                section_title="New gang",
                field_id="gang-name",
                breadcrumbs=_trail(
                    _owner_crumb(source.owner),
                    _crumb(source.name, gang_url),
                    _crumb("Clone"),
                ),
            ),
        },
    )


@login_required
def clone_fighter(request, pk):
    """Copy one of the reader's models inside its gang."""
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.cloning import clone_name
    from n26.core.forms import CloneFighterForm
    from n26.core.operations import Refusal, operation

    source = _own_miniature_or_404(request, pk)
    gang = source.membership.gang
    if request.method == "POST":
        form = CloneFighterForm(request.POST)
        if form.is_valid():
            try:
                with operation(gang, actor=request.user) as op:
                    cloned = op.clone_miniature(
                        source,
                        name=form.cleaned_data["name"],
                    )
            except Refusal as refusal:
                form.add_error(None, str(refusal))
            else:
                record(
                    request,
                    N26Noun.MODEL,
                    EventVerb.CLONE,
                    cloned,
                    source_model_id=str(source.pk),
                    source_model_name=source.name,
                    gang_id=str(gang.pk),
                )
                messages.success(request, f"Cloned {source.name} as {cloned.name}.")
                return redirect("n26-edit-fighter", pk=cloned.pk)
    else:
        form = CloneFighterForm(initial={"name": clone_name(source.name)})

    gang_url = reverse("n26-gang", args=[gang.pk])
    edit_url = reverse("n26-edit-fighter", args=[source.pk])
    return render(
        request,
        "n26/clone_fighter.html",
        {
            "source": source,
            "gang": gang,
            "form": form,
            "clone_form": _clone_form_props(
                request,
                form,
                title=f"Clone {source.name}",
                lead=(
                    "The new model will have the same equipment and current "
                    "state. The gang will pay the same amount for the copy."
                ),
                action=reverse("n26-clone-fighter", args=[source.pk]),
                submit_label="Clone model",
                cancel_url=edit_url,
                section_title="New model",
                field_id="model-name",
                breadcrumbs=_trail(
                    _owner_crumb(gang.owner),
                    _crumb(gang.name, gang_url),
                    _crumb(source.name, edit_url),
                    _crumb("Clone"),
                ),
            ),
        },
    )
