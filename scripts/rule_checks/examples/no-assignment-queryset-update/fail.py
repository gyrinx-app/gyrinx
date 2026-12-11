"""Assignment queryset writes. scripts/lint_ast.sh requires matches."""


class _Queryset:
    def update(self, *args, **kwargs):
        return None

    def bulk_update(self, *args, **kwargs):
        return None

    def filter(self, *args, **kwargs):
        return self

    def exclude(self, *args, **kwargs):
        return self

    def using(self, *args, **kwargs):
        return self


class Assignment:
    objects = _Queryset()


class models:
    Assignment = Assignment


class _Models:
    Assignment = Assignment


class _Core:
    models = _Models()


class n26:
    core = _Core()


class Gang:
    objects = _Queryset()


def rewrite(rows):
    Assignment.objects.update(archived=True)
    Assignment.objects.bulk_update(rows, ["name"])
    Assignment.objects.filter(archived=False).update(archived=True)
    Assignment.objects.exclude(pk=1).bulk_update(rows, ["name"])
    models.Assignment.objects.filter(pk=1).update(archived=True)
    n26.core.models.Assignment.objects.using("default").update(archived=True)
    Assignment.objects.filter(pk__in=Gang.objects.values("pk")).update(archived=True)
