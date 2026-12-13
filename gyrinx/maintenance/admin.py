from datetime import date

from django.contrib import admin
from django.urls import path

from gyrinx.maintenance.models import Backfill
from gyrinx.maintenance.registry import (
    MaintenanceOperation,
    all_operations,
    operations,
    register_operation,
)
from gyrinx.maintenance.views import (
    backfill_cancel_view,
    backfill_detail_view,
    maintenance_index_view,
    scrub_event_sessions_view,
    superuser_only,
    write_pause_view,
)

__all__ = ["BackfillAdmin", "MaintenanceAdminSite", "OperationFilter"]


register_operation(
    MaintenanceOperation(
        operation="scrub_event_sessions",
        name="Clear legacy Event session keys",
        description="Clear the session keys recorded before audit events used fingerprints.",
        view=scrub_event_sessions_view,
        added=date(2026, 11, 7),
    )
)


class OperationFilter(admin.SimpleListFilter):
    title = "operation"
    parameter_name = "operation"

    def lookups(self, request, model_admin):
        registered = {op.operation: op.name for op in all_operations()}
        seen = (
            model_admin.model.objects.order_by()
            .values_list("operation", flat=True)
            .distinct()
        )
        return sorted(
            ((slug, registered.get(slug, slug)) for slug in seen),
            key=lambda pair: pair[1],
        )

    def queryset(self, request, queryset):
        value = self.value()
        return queryset.filter(operation=value) if value else queryset


@admin.register(Backfill)
class BackfillAdmin(admin.ModelAdmin):
    list_display = [
        "operation_name",
        "status",
        "triggered_by",
        "list_id_scope",
        "created",
    ]
    list_filter = [OperationFilter, "status"]
    readonly_fields = [
        "operation_name",
        "triggered_by",
        "list_id_scope",
        "summary",
        "error",
        "created",
        "modified",
    ]
    fields = readonly_fields + ["status"]

    @admin.display(description="Operation", ordering="operation")
    def operation_name(self, obj):
        return obj.operation_label

    def has_add_permission(self, request):
        return False


# The live admin site class is whatever was installed before this module.
# ty sees that expression as ``type[AdminSite]``, which is not a class base.
class MaintenanceAdminSite(admin.site.__class__):  # ty: ignore[unsupported-base]
    index_template = "admin/maintenance/admin_index.html"

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "maintenance/",
                self.admin_view(superuser_only(maintenance_index_view)),
                name="maintenance_index",
            ),
            path(
                "maintenance/write-pauses/<slug:scope>/",
                self.admin_view(superuser_only(write_pause_view)),
                name="maintenance_write_pause",
            ),
            path(
                "maintenance/backfill/<uuid:pk>/",
                self.admin_view(superuser_only(backfill_detail_view)),
                name="maintenance_backfill_detail",
            ),
            path(
                "maintenance/backfill/<uuid:pk>/cancel/",
                self.admin_view(superuser_only(backfill_cancel_view)),
                name="maintenance_backfill_cancel",
            ),
        ]
        for op in operations():
            wrapped = self.admin_view(superuser_only(op.view))
            wrapped.write_scope = op.write_scope
            custom.append(path(op.route, wrapped, name=op.url_name))
        return custom + urls


admin.site.__class__ = MaintenanceAdminSite
