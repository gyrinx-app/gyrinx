class ContentRule:
    objects = None


class ContentSkill:
    objects = None


def fighter_rules(lst):
    packs = lst.packs.all()
    ContentRule.objects.with_packs(lst.packs.all(), include_archived_items=True)
    ContentSkill.objects.with_packs(packs, include_archived_items=True)
    ContentRule.objects.with_packs(packs=lst.packs.all(), include_archived_items=True)
    ContentRule.objects.with_packs(lst.packs.all(), True)
    helper(lst.packs.all())


def helper(packs):
    ContentRule.objects.with_packs(packs, include_archived_items=True)


def owner_library(pack):
    ContentRule.objects.with_packs([pack])
    packs = [pack]
    ContentRule.objects.with_packs(packs)
