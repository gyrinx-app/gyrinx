"""Compare and advance the shared version of a fighter's editable details."""

from django.http import JsonResponse

from n26.core.edit_revisions import bump_edit_version, edit_version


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
