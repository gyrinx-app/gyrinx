"""Ledger creates this rule owns. scripts/lint_ast.sh requires matches."""


class _Queryset:
    def create(self, *args, **kwargs):
        return None

    def get_or_create(self, *args, **kwargs):
        return None

    def update_or_create(self, *args, **kwargs):
        return None

    def bulk_create(self, *args, **kwargs):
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
    LedgerEntry = LedgerEntry
    LedgerEvent = LedgerEvent


class _Models:
    Assignment = Assignment
    LedgerEntry = LedgerEntry
    LedgerEvent = LedgerEvent


class _Core:
    models = _Models()


class n26:
    core = _Core()


def write(rows):
    Assignment.objects.create(archived=False)
    LedgerEntry.objects.create(paid=0)
    LedgerEvent.objects.create(kind="granted")
    Assignment.objects.bulk_create(rows)
    LedgerEvent.objects.filter(pk=1).get_or_create(kind="granted")
    models.LedgerEntry.objects.update_or_create(paid=0)
    n26.core.models.Assignment.objects.using("default").create(archived=False)
