"""Collect feedback from signed-in players on shared and edition pages."""

import logging
from functools import partial
from io import BytesIO
from uuid import uuid4

from django import forms
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from PIL import Image, ImageOps

from gyrinx.editions import edition_for_path
from gyrinx.images import flattened
from gyrinx.site.models import Feedback
from gyrinx.site.tasks import notify_feedback

logger = logging.getLogger(__name__)
MAX_IMAGES = 5
MAX_MB = 5


def source_page(path):
    # Never forward reset links, login tokens or query parameters to Slack.
    if (
        not path
        or len(path) > 1024
        or not path.startswith("/")
        or path.startswith(("//", "/accounts/", "/_debug/", "/feedback/", "/admin/"))
    ):
        return ""
    if (
        ".." in path.split("/")
        or any(c in path for c in "\\?#%")
        or not path.isprintable()
    ):
        return ""
    return path


class ScreenshotInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class Screenshots(forms.FileField):
    widget = ScreenshotInput

    def clean(self, data, initial=None):
        if not data:
            return []
        if len(data) > MAX_IMAGES:
            raise ValidationError(f"Choose up to {MAX_IMAGES} screenshots.")
        images = []
        for upload in data:
            if upload.size > MAX_MB * 1024 * 1024:
                raise ValidationError(
                    f"Each screenshot must be {MAX_MB} MB or smaller."
                )
            try:
                with Image.open(upload, formats=("JPEG", "PNG", "WEBP")) as source:
                    if source.width * source.height > 20_000_000:
                        raise ValidationError(
                            "Choose screenshots smaller than 20 megapixels."
                        )
                    source.thumbnail((2400, 2400))
                    image = flattened(ImageOps.exif_transpose(source))
                    buffer = BytesIO()
                    image.save(buffer, format="JPEG", quality=90)
            except (OSError, ValueError, Image.DecompressionBombError) as exc:
                raise ValidationError(
                    "Choose a readable PNG, JPEG or WebP screenshot."
                ) from exc
            images.append(ContentFile(buffer.getvalue()))
        return images


class FeedbackForm(forms.Form):
    category = forms.ChoiceField(choices=Feedback.Category.choices)
    description = forms.CharField(max_length=5000)
    screenshots = Screenshots(required=False)


def _save(request, form, page, edition):
    files = []
    try:
        for image in form.cleaned_data["screenshots"]:
            files.append(default_storage.save(f"feedback/{uuid4().hex}.jpg", image))
        with transaction.atomic():
            report = Feedback.objects.create(
                user_id=request.user.pk,
                username=request.user.username,
                category=form.cleaned_data["category"],
                description=form.cleaned_data["description"],
                edition=edition,
                page=page,
                screenshots=files,
            )
            if settings.FEEDBACK_SLACK_WEBHOOK_URL:
                transaction.on_commit(
                    partial(notify_feedback.enqueue, report.pk), robust=True
                )
    except Exception:
        for key in files:
            try:
                default_storage.delete(key)
            except Exception:
                logger.exception("Could not remove an unused feedback image.")
        raise


@login_required
@require_http_methods(["GET", "POST"])
def feedback(request):
    page = source_page(request.GET.get("page", ""))
    edition = edition_for_path(page) or request.edition
    form = FeedbackForm()
    if request.method == "POST":
        form = FeedbackForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                _save(request, form, page, edition)
            except Exception:
                logger.exception("Could not save feedback.")
                form.add_error(None, "We could not save your feedback. Try again.")
            else:
                return redirect("feedback-thanks")
        if request.FILES:
            form.add_error(
                "screenshots", "Choose your screenshots again before sending."
            )
    props = {
        "csrfToken": get_token(request),
        "categories": list(Feedback.Category.choices),
        "category": form["category"].value() or "",
        "description": form["description"].value() or "",
        "errors": dict(form.errors),
        "maxImages": MAX_IMAGES,
        "maxMB": MAX_MB,
    }
    return render(request, "platform/feedback.html", {"feedback": props})
