from functools import partial

from django.conf import settings
from django.contrib import admin
from django.contrib.flatpages.admin import FlatPageAdmin as BaseFlatPageAdmin
from django.contrib.flatpages.forms import FlatpageForm
from django.contrib.flatpages.models import FlatPage
from django.contrib.sites.models import Site
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpRequest
from django.urls import reverse
from django.utils.html import format_html

from gyrinx.pages.access import accessible_flatpages
from gyrinx.pages.models import FlatPageOptions, FlatPageVisibility
from gyrinx.pages.tasks import prepare_flatpage_images
from gyrinx.widgets import TinyMCEWithUpload


class FlatPageVisibilityInline(admin.TabularInline):
    model = FlatPageVisibility
    extra = 0


def rich_text_widget(*, rows, height):
    return TinyMCEWithUpload(
        attrs={"cols": 120, "rows": rows},
        mce_attrs={
            "height": height,
            "image_class_list": [
                {"title": "Automatic", "value": ""},
                {"title": "Use for link previews", "value": "link-preview"},
                {"title": "Exclude from link previews", "value": "no-preview"},
            ],
            "external_link_list_url": reverse("tinymce-linklist"),
            "menu": {
                "edit": {
                    "title": "Edit",
                    "items": "undo redo | cut copy paste pastetext | selectall | searchreplace",
                },
                "view": {
                    "title": "View",
                    "items": "code revisionhistory | visualaid visualchars visualblocks | spellchecker | preview fullscreen | showcomments",
                },
                "insert": {
                    "title": "Insert",
                    "items": "image link media addcomment pageembed codesample inserttable | math | charmap emoticons hr | pagebreak nonbreaking anchor tableofcontents | insertdatetime",
                },
                "format": {
                    "title": "Format",
                    "items": "bold italic underline strikethrough superscript subscript codeformat | styles blocks fontfamily fontsize align lineheight | forecolor backcolor | language | removeformat",
                },
                "tools": {
                    "title": "Tools",
                    "items": "spellchecker spellcheckerlanguage | a11ycheck code wordcount",
                },
                "table": {
                    "title": "Table",
                    "items": "inserttable | cell row column | advtablesort | tableprops deletetable",
                },
            },
            "textpattern_patterns": [
                {"start": "# ", "replacement": "<h1>%</h1>"},
                {"start": "## ", "replacement": "<h2>%</h2>"},
                {"start": "### ", "replacement": "<h3>%</h3>"},
                {"start": "#### ", "replacement": "<h4>%</h4>"},
                {"start": "##### ", "replacement": "<h5>%</h5>"},
                {"start": "###### ", "replacement": "<h6>%</h6>"},
                {
                    "start": r"\*\*([^\*]+)\*\*",
                    "replacement": "<strong>%</strong>",
                },
                {"start": r"\*([^\*]+)\*", "replacement": "<em>%</em>"},
            ],
        },
    )


class FlatPageOptionsInline(admin.StackedInline):
    model = FlatPageOptions
    exclude = ("show_contents",)
    extra = 1
    max_num = 1
    can_delete = False

    def formfield_for_dbfield(
        self, db_field, request: HttpRequest | None = None, **kwargs
    ):
        # Django binds request with partial(). Callers that pass only the
        # field, including the introduction editor test, omit it.
        if db_field.name == "introduction":
            return db_field.formfield(
                widget=rich_text_widget(rows=8, height="20vh"), required=False
            )
        # The stub requires HttpRequest. Callers omit request, and Django accepts None.
        return super().formfield_for_dbfield(
            db_field,
            request,  # ty: ignore[invalid-argument-type]
            **kwargs,
        )


class FlatPageAdminForm(FlatpageForm):
    def clean(self):
        # Hold the same site locks as first publication before Django checks
        # URL uniqueness. Admin keeps this transaction open through save_related.
        sites = self.cleaned_data.get("sites")
        if sites is not None and transaction.get_connection().in_atomic_block:
            list(sites.order_by("pk").select_for_update())
        cleaned = super().clean()
        # A TinyMCE tab may still be open when Plate publishes its first revision.
        if "content" not in self.fields and any(
            key in self.data for key in ("content", "title", "template_name")
        ):
            raise ValidationError(
                "This page now uses Plate. Copy your edits before reloading."
            )
        return cleaned


class FlatPageAdmin(BaseFlatPageAdmin):
    form = FlatPageAdminForm
    readonly_fields = ("plate_editor",)

    def get_queryset(self, request):
        pages = super().get_queryset(request)
        # Admin wraps change requests in a transaction. Serialise the page read
        # with Plate before deciding which fields the form may write.
        if request.method == "POST" and transaction.get_connection().in_atomic_block:
            return pages.select_for_update()
        return pages

    @admin.display(description="Page editor")
    def plate_editor(self, obj):
        return format_html(
            '<a href="{}">Edit in Plate</a>',
            reverse("flatpage-edit", args=[obj.pk]),
        )

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        if not obj:
            return fieldsets
        converted = hasattr(obj, "document")
        link = (
            not obj.template_name
            and settings.FLATPAGE_EDITOR_ENABLED
            and self.has_change_permission(request, obj)
            and accessible_flatpages(site_id=settings.SITE_ID, user=request.user)
            .filter(pk=obj.pk)
            .exists()
        )
        result = []
        for name, options in fieldsets:
            fields = list(options["fields"])
            if converted:
                fields = [
                    field
                    for field in fields
                    if field not in {"content", "template_name"}
                ]
            if link and "title" in fields:
                fields.insert(fields.index("title") + 1, "plate_editor")
            result.append((name, {**options, "fields": fields}))
        return result

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if obj and hasattr(obj, "document"):
            return (*fields, "title")
        return fields

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # The introduction, sites and visibility rules are saved with the page.
        transaction.on_commit(
            partial(prepare_flatpage_images.enqueue, form.instance.pk), robust=True
        )

    def formfield_for_dbfield(
        self, db_field, request: HttpRequest | None = None, **kwargs
    ):
        if db_field.name == "content":
            return db_field.formfield(
                widget=rich_text_widget(rows=30, height="66vh"),
                help_text=(
                    "Link previews use the first suitable upload with an alternative description. "
                    "Use a still landscape image at least 600 × 315 pixels. "
                    "To choose an image, set Class to “Use for link previews”. "
                    "If you change your choice, set the previous image back to “Automatic”."
                ),
            )
        # The stub requires HttpRequest. Callers omit request, and Django accepts None.
        return super().formfield_for_dbfield(
            db_field,
            request,  # ty: ignore[invalid-argument-type]
            **kwargs,
        )

    inlines = [FlatPageOptionsInline, FlatPageVisibilityInline]


admin.site.unregister(FlatPage)
admin.site.register(FlatPage, FlatPageAdmin)


@admin.display(description="Only Visible to Groups")
def groups_name(obj):
    return ", ".join([group.name for group in obj.groups.all()])


@admin.register(FlatPageVisibility)
class FlatPageVisibilityAdmin(admin.ModelAdmin):
    list_display = ("page", groups_name)
    search_fields = ("page__title", "groups__name")
    ordering = ("page__title",)
    actions = None

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.prefetch_related("groups").select_related("page")

    def _lock_audience(self, page_ids):
        # Match FlatPageAdmin's lock order. Saves lock the page and child
        # publication locks the site before reading ancestor visibility.
        pages = FlatPage.objects.filter(pk__in=page_ids)
        list(pages.order_by("pk").select_for_update())
        list(
            Site.objects.filter(pk__in=pages.values("sites"))
            .order_by("pk")
            .select_for_update()
        )

    def save_model(self, request, obj, form, change):
        self._lock_audience({obj.page_id, form.initial.get("page")})
        super().save_model(request, obj, form, change)

    def delete_model(self, request, obj):
        self._lock_audience({obj.page_id})
        super().delete_model(request, obj)
