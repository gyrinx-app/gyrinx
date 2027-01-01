"""Author alliance offers and terms through the library's write boundary."""

from django.core.exceptions import ValidationError
from django.db import transaction

from n26.library.models.alliances import (
    AllianceInput,
    AllianceOffer,
    AllianceRule,
    AllianceTerms,
)
from n26.write_pause import guarded_write


def require_alliances():
    from n26.flags import ALLIANCES, switched_on

    if not switched_on(ALLIANCES):
        raise ValidationError("Alliances are not available yet.")


def _lock(parent):
    require_alliances()
    try:
        return (
            type(parent).objects.select_for_update().get(pk=parent.pk, archived=False)
        )
    except type(parent).DoesNotExist:
        raise ValidationError("These alliance terms are no longer available.") from None


def _save(content):
    content.full_clean()
    content.save()
    if not content.staged and not content.archived:
        content.check_complete()
    return content


@guarded_write
@transaction.atomic
def create_alliance_offer(slot, role_slot, delegate_role, **kwargs):
    """Manage an existing gang slot and provide its delegate role."""
    require_alliances()
    if "pack" not in kwargs:
        kwargs.setdefault("pack_id", slot.pack_id)
    kwargs.setdefault("staged", True)
    return _save(
        AllianceOffer(
            slot=slot, role_slot=role_slot, delegate_role=delegate_role, **kwargs
        )
    )


@guarded_write
@transaction.atomic
def create_alliance_terms(
    pick, tithe, group=None, strong_with=(), strong_markers=(), **kwargs
):
    """Set the tithe and delegation for an existing pick."""
    require_alliances()
    if "pack" not in kwargs:
        kwargs.setdefault("pack_id", pick.pack_id)
    kwargs.setdefault("staged", True)
    terms = _save(AllianceTerms(pick=pick, tithe=tithe, group=group, **kwargs))
    set_alliance_strength(terms, strong_with=strong_with, strong_markers=strong_markers)
    return terms


def _replace_strength(current, strong_with, strong_markers):
    houses, markers = list(strong_with), list(strong_markers)
    if any(
        item.pack_id != current.pack_id or item.archived for item in [*houses, *markers]
    ):
        raise ValidationError("Choose gang types and picks from the same pack.")
    current.strong_with.set(houses)
    current.strong_markers.set(markers)


@guarded_write
@transaction.atomic
def replace_alliance_terms(terms, *, tithe, group, strong_with, strong_markers):
    """Check live terms against the replacement matches, even if old ones disappeared."""
    current = _lock(terms)
    current.tithe = tithe
    current.group = group
    _replace_strength(current, strong_with, strong_markers)
    return _save(current)


@guarded_write
@transaction.atomic
def set_alliance_strength(terms, *, strong_with, strong_markers):
    current = _lock(terms)
    _replace_strength(current, strong_with, strong_markers)
    current.save(update_fields=["modified"])
    if not current.staged:
        current.check_complete()
    terms.refresh_from_db()
    return terms


def _add(terms, model, **fields):
    parent = _lock(terms)
    if "pack" not in fields:
        fields.setdefault("pack_id", parent.pack_id)
    part = model(terms=parent, **fields)
    part.full_clean()
    part.save()
    if not parent.staged:
        parent.check_complete()
    return part


@guarded_write
@transaction.atomic
def add_alliance_rule(
    terms, side, name, summary, position=0, timing="", action=None, **kwargs
):
    """Add one benefit or drawback to an ally."""
    return _add(
        terms,
        AllianceRule,
        side=side,
        name=name,
        summary=summary,
        position=position,
        timing=timing,
        action=action,
        **kwargs,
    )


@guarded_write
@transaction.atomic
def add_alliance_input(
    terms,
    prompt,
    kind,
    position=0,
    required=True,
    slot=None,
    subtype=None,
    exclude=False,
    profile_type=None,
    asset_type=None,
    target=None,
    purpose="",
    power_picklist=None,
    **kwargs,
):
    """Bind one existing grant or select a live recipient."""
    return _add(
        terms,
        AllianceInput,
        prompt=prompt,
        kind=kind,
        position=position,
        required=required,
        slot=slot,
        subtype=subtype,
        exclude=exclude,
        profile_type=profile_type,
        asset_type=asset_type,
        target=target,
        purpose=purpose,
        power_picklist=power_picklist,
        **kwargs,
    )


@transaction.atomic
def revise_alliance(content, fields):
    """Serialise edits and publication on the same terms as their parts."""
    parent = _lock(
        content
        if isinstance(content, (AllianceOffer, AllianceTerms))
        else content.terms
    )
    content.refresh_from_db()
    if content.archived:
        raise ValidationError("This entry has already been removed.")
    if fields.keys() & {"terms", "terms_id", "pick", "pick_id", "pack", "pack_id"}:
        raise ValidationError("Keep the same alliance and pack.")
    if fields == {"staged": True} and isinstance(
        content, (AllianceTerms, AllianceOffer)
    ):
        content.staged = True
        content.save(update_fields=["staged", "modified"])
        return content
    for name, value in fields.items():
        setattr(content, name, value)
    if isinstance(content, (AllianceTerms, AllianceOffer)):
        return _save(content)
    content.full_clean()
    content.save()
    if not parent.staged and not content.archived:
        parent.check_parts(changed=content)
    return content


@guarded_write
def remove_alliance_part(part):
    """Keep the original ID for agreements made before removal."""
    if not isinstance(part, (AllianceRule, AllianceInput)):
        raise ValueError("Expected an alliance rule or formation input.")
    return revise_alliance(part, {"archived": True})
