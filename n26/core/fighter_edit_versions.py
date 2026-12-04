"""Compare and advance the shared version of a fighter's editable details."""

from django.http import JsonResponse

from n26.core.edit_revisions import (
    bump_edit_version,
    confirm_edit_version,
    edit_version,
)


def stale_fighter_details(request, miniature, *, as_json):
    if not as_json:
        return None
    revision = edit_version(miniature, "details")
    if request.POST.get("revision") == revision:
        return None
    return JsonResponse(
        {
            "errors": {
                "__all__": [
                    "The model changed while you were editing. Review your changes and save again."
                ]
            },
            "revision": revision,
        },
        status=409,
    )


def save_fighter_details_version(miniature):
    miniature.refresh_from_db(fields=["edit_versions"])
    revision = bump_edit_version(miniature, "details")
    miniature.save(update_fields=["edit_versions"])
    return revision


def check_fighter_details(request, gang, pk):
    from n26.core.operations import operation
    from n26.core.views.permissions import _own_miniature_or_404

    section = request.POST.get("field")
    expected = request.POST.get("revision")
    if section not in {"notes", "lore", "picture", "details"} or not expected:
        return JsonResponse(
            {"errors": {"__all__": ["Choose a model edit to check."]}}, status=422
        )
    with operation(gang, actor=request.user):
        miniature = _own_miniature_or_404(request, pk)
        unchanged, revision = confirm_edit_version(miniature, section, expected)
    return JsonResponse({"revision": revision, "unchanged": unchanged})
