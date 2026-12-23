"""Compose and preview reusable audiences in Django admin."""

from django import forms
from django.conf import settings
from django.contrib import admin
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count
from django.http import Http404, JsonResponse
from django.urls import path
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_POST

from gyrinx.accounts.audience_rules import criteria, validate_rules
from gyrinx.accounts.audiences import preview_audience
from gyrinx.accounts.models import Audience, AudienceAward, AudienceBadge


class RulesWidget(forms.Textarea):
    template_name = "accounts/audience_editor.html"

    class Media:
        css = {"all": ("accounts/audience_editor.css",)}
        js = ("accounts/audience_editor.js",)

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        context["criteria"] = criteria()
        return context


class RulesField(forms.JSONField):
    widget = RulesWidget

    def validate(self, value):
        super().validate(value)
        validate_rules(value, group_ids=Group.objects.values_list("id", flat=True))


class AudienceForm(forms.ModelForm):
    rules = RulesField(label="Conditions")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance._state.adding:
            self.fields["rules"].widget.attrs["data-audience"] = str(self.instance.pk)

    class Meta:
        model = Audience
        fields = ("name", "enabled", "rules")


class PreviewForm(forms.Form):
    rules = RulesField()
    audience_id = forms.UUIDField(required=False)
    search = forms.CharField(required=False, max_length=150)
    username = forms.CharField(required=False, max_length=150)


class AudienceAccess(admin.ModelAdmin):
    """Keep the admin read-only during the compatibility rollout."""

    def has_add_permission(self, request):
        return settings.AUDIENCE_WRITES_ENABLED and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return settings.AUDIENCE_WRITES_ENABLED and super().has_change_permission(
            request, obj
        )

    def has_delete_permission(self, request, obj=None):
        return settings.AUDIENCE_WRITES_ENABLED and super().has_delete_permission(
            request, obj
        )


@admin.register(Audience)
class AudienceAdmin(AudienceAccess):
    form = AudienceForm
    fields = ("name", "enabled", "rules", "refreshed_at")
    readonly_fields = ("refreshed_at",)
    list_display = ("name", "enabled", "member_count", "refreshed_at")
    list_filter = ("enabled",)
    search_fields = ("name",)

    def has_add_permission(self, request):
        return self._can_read_accounts(request) and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return self._can_read_accounts(request) and super().has_change_permission(
            request, obj
        )

    def has_view_permission(self, request, obj=None):
        return self._can_read_accounts(request) and super().has_view_permission(
            request, obj
        )

    @staticmethod
    def _can_read_accounts(request):
        # Even a match count can disclose group membership or Patreon status.
        return request.user.has_perms(
            ("auth.view_user", "auth.view_group", "accounts.view_userprofile")
        )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(member_count=Count("memberships"))

    @admin.display(description="Members", ordering="member_count")
    def member_count(self, obj):
        return obj.member_count

    def get_urls(self):
        return [
            path(
                "preview/",
                self.admin_site.admin_view(self.preview),
                name="accounts_audience_preview",
            ),
            *super().get_urls(),
        ]

    @method_decorator(require_POST)
    def preview(self, request):
        if request.POST.get("audience_id"):
            obj = self.get_object(request, request.POST["audience_id"])
            if obj is None:
                raise Http404
            if not self.has_change_permission(request, obj):
                raise PermissionDenied
        elif not self.has_add_permission(request):
            raise PermissionDenied
        form = PreviewForm(request.POST)
        if not form.is_valid():
            errors = [str(error) for field in form.errors.values() for error in field]
            return JsonResponse({"error": " ".join(errors)}, status=400)
        try:
            return JsonResponse(preview_audience(**form.cleaned_data))
        except ValidationError as exc:
            return JsonResponse({"error": " ".join(exc.messages)}, status=400)


@admin.register(AudienceBadge)
class AudienceBadgeAdmin(AudienceAccess):
    list_display = ("badge", "audience", "mode")
    list_filter = ("mode",)
    search_fields = ("badge__title", "audience__name")
    autocomplete_fields = ("audience", "badge")


@admin.register(AudienceAward)
class AudienceAwardAdmin(AudienceAccess):
    list_display = ("user", "badge", "awarded", "revoked")
    list_filter = ("revoked", "badge")
    search_fields = ("user__username", "badge__title")
    readonly_fields = ("user", "badge", "awarded")
    list_select_related = ("user", "badge")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
