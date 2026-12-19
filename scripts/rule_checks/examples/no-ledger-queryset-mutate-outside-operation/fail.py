"""Ledger queryset writes this rule owns. scripts/lint_ast.sh requires matches."""


class _Queryset:
    def update(self, *args, **kwargs):
        return None

    def bulk_update(self, *args, **kwargs):
        return None

    def delete(self, *args, **kwargs):
        return None

    def filter(self, *args, **kwargs):
        return self

    def using(self, *args, **kwargs):
        return self


class Assignment:
    objects = _Queryset()


class LedgerEntry:
    objects = _Queryset()


class LedgerEvent:
    objects = _Queryset()


class models:
    Assignment = Assignment
    LedgerEvent = LedgerEvent


class _Models:
    Assignment = Assignment
    LedgerEvent = LedgerEvent


class _Core:
    models = _Models()


class n26:
    core = _Core()


def write(rows):
    Assignment.objects.delete()
    Assignment.objects.filter(archived=True).delete()
    models.Assignment.objects.filter(pk=1).delete()
    n26.core.models.Assignment.objects.using("default").delete()
    LedgerEntry.objects.update(paid=0)
    LedgerEntry.objects.filter(pk=1).update(paid=0)
    LedgerEvent.objects.bulk_update(rows, ["note"])
    LedgerEvent.objects.filter(pk=1).delete()
    models.LedgerEvent.objects.filter(kind="granted").update(note="")
