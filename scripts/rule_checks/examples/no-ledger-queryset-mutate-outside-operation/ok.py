"""Writes this rule does not own. scripts/lint_ast.sh requires no matches."""


class _Queryset:
    def update(self, *args, **kwargs):
        return None

    def bulk_update(self, *args, **kwargs):
        return None

    def delete(self, *args, **kwargs):
        return None

    def filter(self, *args, **kwargs):
        return self

    def get(self, *args, **kwargs):
        return None

    def values(self, *args, **kwargs):
        return self


class Assignment:
    objects = _Queryset()

    def delete(self):
        return None

    def save(self):
        return None


class LedgerEntry:
    objects = _Queryset()

    def save(self):
        return None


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
    LedgerEntry.objects.get(pk=1)
    LedgerEvent.objects.filter(kind="granted")


def other_models():
    DefaultAssignment.objects.filter(pk=1).delete()
    ListFighterEquipmentAssignment.objects.filter(pk=1).update(archived=True)
    ListFighterEquipmentAssignment.objects.filter(pk=1).delete()
    Gang.objects.filter(pk__in=Assignment.objects.values("gang_root_id")).delete()
    Gang.objects.filter(pk__in=LedgerEvent.objects.filter(pk=1)).update(name="Orlock")


def stored_queryset():
    pending = Assignment.objects.filter(archived=True)
    pending.delete()
    events = LedgerEvent.objects.filter(pk=1)
    events.update(note="")
    events.delete()


def instance_write(assignment, entry):
    assignment.delete()
    assignment.save()
    entry.save()


def assignment_update_is_another_rule():
    Assignment.objects.filter(pk=1).update(archived=True)
    Assignment.objects.bulk_update([], ["name"])
