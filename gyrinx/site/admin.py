from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import models
from django.shortcuts import redirect, render
from django.urls import path
from django.utils.html import format_html
from django.utils.text import slugify
from simple_history.admin import SimpleHistoryAdmin

from gyrinx.forms import choice_field
from gyrinx.site.flags import enabled
from gyrinx.site.models import (
    ChangelogEntry,
    ChangelogEntryTag,
    FeatureFlag,
    Notification,
    NotificationType,
    notify_many,
)
from gyrinx.site.registry import broadcast_audiences, get_broadcast_audience
from gyrinx.site.wrapped_messages import SAMPLES, WrappedMessage
from gyrinx.widgets import TinyMCEWithUpload

User = get_user_model()

__all__ = [
    "ChangelogEntryAdmin",
    "ChangelogEntryTagAdmin",
    "NotificationAdmin",
    "NotificationAdminForm",
    "BroadcastForm",
]


class NotificationAdminForm(forms.ModelForm):
    class Meta:
        model = Notification
        fields = "__all__"
        labels = {"owner": "Recipient"}


class BroadcastForm(forms.Form):
    subject = forms.CharField(max_length=255)
    content = forms.CharField(widget=TinyMCEWithUpload, required=False)
    notification_type = forms.ChoiceField(
        choices=NotificationType.choices, initial=NotificationType.GENERAL
    )
    audience = forms.ChoiceField(choices=())
    send_as_system = forms.BooleanField(
        required=False,
        initial=True,
        label="Send as Gyrinx (system)",
        help_text="Show a Gyrinx badge instead of your username. Uncheck to attribute it to yourself.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        audiences = broadcast_audiences()
        choice_field(self.fields["audience"]).choices = [
            (a.key, a.label) for a in audiences
        ]
        qualifiers = []
        for audience in audiences:
            if audience.field_name and audience.field:
                field = audience.field()
                field.required = False
                self.fields[audience.field_name] = field
                qualifiers.append(audience.field_name)
        self.order_fields(
            ["subject", "content", "notification_type", "audience", *qualifiers]
        )

    def clean(self):
        cleaned = super().clean()
        assert cleaned is not None
        audience_key = cleaned.get("audience")
        audience = get_broadcast_audience(
            audience_key if isinstance(audience_key, str) else ""
        )
        if audience and audience.field_name and not cleaned.get(audience.field_name):
            self.add_error(audience.field_name, audience.field_required_error)
        return cleaned

    def get_recipients(self):
        audience = get_broadcast_audience(self.cleaned_data["audience"])
        # clean() already rejected an unknown audience key.
        assert audience is not None
        return audience.recipients(self.cleaned_data)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    form = NotificationAdminForm
    change_list_template = "admin/gyrinxsite/notification/change_list.html"
    formfield_overrides = {models.TextField: {"widget": TinyMCEWithUpload}}
    list_display = [
        "subject",
        "owner",
        "notification_type",
        "is_read",
        "archived",
        "show_as_banner",
        "created",
    ]
    list_filter = [
        "notification_type",
        "is_read",
        "archived",
        "show_as_banner",
        "created",
    ]
    search_fields = ["subject", "content", "owner__username"]
    autocomplete_fields = ["owner", "sender"]
    readonly_fields = ["created", "modified", "read_at"]

    def save_model(self, request, obj, form, change):
        if not change and obj.owner_id is None:
            obj.owner = request.user
        super().save_model(request, obj, form, change)

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "broadcast/",
                self.admin_site.admin_view(self.broadcast_view),
                name="gyrinxsite_notification_broadcast",
            ),
        ]
        return custom + urls

    def broadcast_view(self, request):
        if not request.user.is_superuser:
            raise PermissionDenied

        if request.method == "POST":
            form = BroadcastForm(request.POST)
            if form.is_valid():
                sender = None if form.cleaned_data["send_as_system"] else request.user
                count = notify_many(
                    form.get_recipients().iterator(),
                    subject=form.cleaned_data["subject"],
                    content=form.cleaned_data["content"],
                    sender=sender,
                    notification_type=form.cleaned_data["notification_type"],
                )
                messages.success(request, f"Sent {count} notifications.")
                return redirect("admin:gyrinxsite_notification_changelist")
        else:
            form = BroadcastForm()

        context = {
            **self.admin_site.each_context(request),
            "title": "Broadcast notification",
            "form": form,
            "opts": self.model._meta,
        }
        return render(request, "admin/gyrinxsite/notification/broadcast.html", context)


@admin.register(ChangelogEntryTag)
class ChangelogEntryTagAdmin(admin.ModelAdmin):
    list_display = ("name", "colour")
    search_fields = ("name",)


@admin.register(ChangelogEntry)
class ChangelogEntryAdmin(admin.ModelAdmin):
    list_display = ("date", "title", "tag_names")
    list_filter = ("tags",)
    ordering = ("-date", "-created")
    search_fields = ("title",)
    filter_horizontal = ("tags",)
    formfield_overrides = {
        models.TextField: {"widget": TinyMCEWithUpload},
    }

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("tags")

    @admin.display(description="Tags")
    def tag_names(self, obj):
        return ", ".join(tag.name for tag in obj.tags.all())


class FeatureFlagForm(forms.ModelForm):
    slug = forms.CharField(
        max_length=50,
        label="Slug",
        help_text=(
            "What the code asks for. Cleaned to lower-case letters, digits "
            "and dashes; fixed once the row exists."
        ),
    )

    class Meta:
        model = FeatureFlag
        fields = "__all__"

    def clean_slug(self):
        slug = slugify(self.cleaned_data["slug"])
        if not slug:
            raise forms.ValidationError("A slug needs at least one letter or digit.")
        return slug


@admin.register(FeatureFlag)
class FeatureFlagAdmin(admin.ModelAdmin):
    form = FeatureFlagForm
    list_display = ["name", "slug", "availability", "group"]
    list_filter = ["availability"]
    search_fields = ["name", "slug"]
    list_select_related = ["group"]

    def get_readonly_fields(self, request, obj=None):
        fixed = list(super().get_readonly_fields(request, obj))
        if obj and "slug" not in fixed:
            fixed.append("slug")
        return fixed


@admin.register(WrappedMessage)
class WrappedMessageAdmin(SimpleHistoryAdmin):
    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and enabled(
            "wrapped", request.user
        )

    list_display = ("category", "speaker", "message")
    readonly_fields = ("category", "available_fields", "sample")
    fields = (
        "category",
        "speaker",
        "introduction",
        "available_fields",
        "message",
        "sample",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="Message fields")
    def available_fields(self, obj):
        return " ".join("{" + key + "}" for key in SAMPLES[obj.category])

    class Media:
        js = ("platform/js/wrapped.js",)

    @admin.display(description="Example with sample records")
    def sample(self, obj):
        import json

        sample = SAMPLES[obj.category]
        return format_html(
            '<span data-wrapped-sample="{}">{}</span>',
            json.dumps(sample),
            obj.render(sample),
        )
