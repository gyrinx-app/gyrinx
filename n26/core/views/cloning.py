"""Copy a gang or one of its models from a named form."""

from django.http import Http404
from django.urls import reverse

from n26.core.views.creation import (
    attempt,
    complete,
    creation_page,
    render_creation,
    require_recovery,
)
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
    submission,
):
    """Project the named clone form for the clone-form island.

    The island posts the name field this form validates.
    """
    from django.middleware.csrf import get_token

    value = form["name"].value()
    return {
        **submission.props,
        "title": title,
        "lead": lead,
        "action": action,
        "csrfToken": get_token(request),
        "submitLabel": submit_label,
        "cancelUrl": cancel_url,
        "gangsUrl": reverse("n26-gangs"),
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


def _unavailable(request, *, form_class, model=False):
    """A removed source can only confirm a previous copy or record a refusal."""
    from n26.core.operations import Refusal

    require_recovery(request)
    form = form_class(request.POST if request.method == "POST" else None)

    def refuse(_reviewed):
        raise Refusal("The original is no longer available. No copy was made.")

    submission = attempt(request, form, refuse, unavailable=True)
    if submission.response is not None:
        return submission.response
    if created := submission.created:
        target = (
            reverse("n26-edit-fighter", args=[created.miniature.pk])
            if created.miniature
            else reverse("n26-gang", args=[created.gang.pk])
        )
        return complete(request, submission, target, "Your earlier save was confirmed.")

    gangs = reverse("n26-gangs")
    return render_creation(
        request,
        "n26/clone_gang.html",
        {
            "clone_form": _clone_form_props(
                request,
                form,
                submission=submission,
                title="Check a model copy" if model else "Check a gang copy",
                lead="The original is no longer available.",
                action=request.path,
                submit_label="Retry save",
                cancel_url=gangs,
                section_title="New model" if model else "New gang",
                field_id="model-name" if model else "gang-name",
                breadcrumbs=[_crumb("Gangs", gangs), _crumb("Clone")],
            ),
        },
    )


@creation_page
def clone_gang(request, pk):
    """Copy a shared gang into a new gang owned by the reader."""
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.cloning import clone_name
    from n26.core.creation import Created
    from n26.core.forms import CloneGangForm
    from n26.core.operations import clone_gang as perform_clone

    try:
        source = _any_gang_or_404(request, pk)
    except Http404:
        return _unavailable(request, form_class=CloneGangForm)
    form = CloneGangForm(
        request.POST if request.method == "POST" else None,
        initial={"name": clone_name(source.name)},
    )

    def copy(_reviewed):
        return Created(
            perform_clone(
                source,
                name=form.cleaned_data["name"],
                owner=request.user,
                actor=request.user,
            )
        )

    submission = attempt(request, form, copy)
    if submission.response is not None:
        return submission.response
    if created := submission.created:
        cloned = created.gang
        if submission.applied:
            record(
                request,
                N26Noun.GANG,
                EventVerb.CLONE,
                cloned,
                source_gang_id=str(source.pk),
                source_gang_name=source.name,
            )
        return complete(
            request,
            submission,
            reverse("n26-gang", args=[cloned.pk]),
            f"Cloned {source.name} as {cloned.name}.",
        )

    gang_url = reverse("n26-gang", args=[source.pk])
    return render_creation(
        request,
        "n26/clone_gang.html",
        {
            "source": source,
            "form": form,
            "clone_form": _clone_form_props(
                request,
                form,
                submission=submission,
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


@creation_page
def clone_fighter(request, pk):
    """Copy one of the reader's models inside its gang."""
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.cloning import clone_name
    from n26.core.creation import copy_model, model_quote
    from n26.core.forms import CloneFighterForm

    try:
        source = _own_miniature_or_404(request, pk)
    except Http404:
        return _unavailable(request, form_class=CloneFighterForm, model=True)
    gang = source.membership.gang
    form = CloneFighterForm(
        request.POST if request.method == "POST" else None,
        initial={"name": clone_name(source.name)},
    )

    def quote():
        if request.method == "GET":
            return model_quote(source)
        try:
            return model_quote(_own_miniature_or_404(request, pk))
        except Http404:
            return None

    submission = attempt(
        request,
        form,
        lambda reviewed: copy_model(
            request.user, source, form.cleaned_data["name"], reviewed
        ),
        quote=quote,
    )
    if submission.response is not None:
        return submission.response
    if created := submission.created:
        cloned = created.miniature
        assert cloned is not None
        if submission.applied:
            record(
                request,
                N26Noun.MODEL,
                EventVerb.CLONE,
                cloned,
                source_model_id=str(source.pk),
                source_model_name=source.name,
                gang_id=str(gang.pk),
            )
        return complete(
            request,
            submission,
            reverse("n26-edit-fighter", args=[cloned.pk]),
            f"Cloned {source.name} as {cloned.name}.",
        )

    gang_url = reverse("n26-gang", args=[gang.pk])
    edit_url = reverse("n26-edit-fighter", args=[source.pk])
    return render_creation(
        request,
        "n26/clone_fighter.html",
        {
            "source": source,
            "gang": gang,
            "form": form,
            "clone_form": _clone_form_props(
                request,
                form,
                submission=submission,
                title=f"Clone {source.name}",
                lead=("The new model will have the same equipment and current state."),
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
