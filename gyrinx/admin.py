from collections.abc import Callable

from django.contrib import admin
from polymorphic.admin import (
    StackedPolymorphicInline,
)


class GyAdmin(admin.ModelAdmin):
    def __init__(self, model, admin_site):
        names: list[str | Callable[..., str | bool]] = []
        for field in model._meta.fields:
            if field.name not in ["created", "modified", "id"]:
                names.append(field.name)
        self.list_display = names
        self.initial_list_display = self.list_display.copy()
        super().__init__(model, admin_site)


class GyTabularInline(admin.TabularInline):
    show_change_link = True

    def __init__(self, parent_model, admin_site):
        super().__init__(parent_model, admin_site)


class GyStackedInline(admin.StackedInline):
    show_change_link = True

    def __init__(self, parent_model, admin_site):
        super().__init__(parent_model, admin_site)


class GyStackedPolymorphicInline(StackedPolymorphicInline, GyStackedInline): ...
