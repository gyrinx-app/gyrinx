"""Queryset writes this rule does not own. scripts/lint_ast.sh requires no matches."""


class _Queryset:
    def update(self, *args, **kwargs):
        return None

    def bulk_update(self, *args, **kwargs):
        return None

    def filter(self, *args, **kwargs):
        return self

    def using(self, *args, **kwargs):
        return self


class Assignment:
    objects = _Queryset()


class CampaignCycle:
    objects = _Queryset()


class ListFighterEquipmentAssignment:
    objects = _Queryset()


class DefaultAssignment:
    objects = _Queryset()


class Gang:
    objects = _Queryset()


def stored_queryset(rows):
    pending = Assignment.objects.filter(archived=False)
    pending.update(archived=True)
    pending.bulk_update(rows, ["name"])


def other_models(rows):
    CampaignCycle.objects.bulk_update(rows, ["name"])
    CampaignCycle.objects.filter(pk=1).update(staged=True)
    ListFighterEquipmentAssignment.objects.filter(pk=1).update(archived=True)
    DefaultAssignment.objects.filter(pk=1).update(hidden=None)
    DefaultAssignment.objects.using("default").filter(pk=1).update(hidden=None)
    Gang.objects.filter(pk__in=Assignment.objects.values("gang_root_id")).update(
        name="Renamed"
    )
