"""Creates this rule does not own. scripts/lint_ast.sh requires no matches."""


class _Queryset:
    def create(self, *args, **kwargs):
        return None

    def get_or_create(self, *args, **kwargs):
        return None

    def bulk_create(self, *args, **kwargs):
        return None

    def filter(self, *args, **kwargs):
        return self

    def get(self, *args, **kwargs):
        return None


class Assignment:
    objects = _Queryset()


class LedgerEntry:
    objects = _Queryset()


class LedgerEvent:
    objects = _Queryset()


class DefaultAssignment:
    objects = _Queryset()


class ListFighterEquipmentAssignment:
    objects = _Queryset()


class Gang:
    objects = _Queryset()


def reads():
    Assignment.objects.filter(archived=False)
    Assignment.objects.get(pk=1)
    LedgerEntry.objects.filter(paid=0)
    LedgerEvent.objects.get(pk=1)


def other_models(rows):
    DefaultAssignment.objects.create(position=0)
    ListFighterEquipmentAssignment.objects.create(archived=False)
    ListFighterEquipmentAssignment.objects.bulk_create(rows)
    Gang.objects.create(name="Orlock")
    Gang.objects.filter(pk__in=Assignment.objects.filter(archived=False)).create(
        name="Renamed"
    )


def stored_queryset():
    pending = Assignment.objects
    pending.create(archived=False)
