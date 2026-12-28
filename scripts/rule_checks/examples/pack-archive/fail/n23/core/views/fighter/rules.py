class ContentRule:
    objects = None


class ContentSkill:
    objects = None


def fighter_rules(lst):
    packs = lst.packs.all()
    ContentRule.objects.with_packs(lst.packs.all())
    ContentSkill.objects.with_packs(packs)
    ContentRule.objects.with_packs(packs=lst.packs.all())
    helper(lst.packs.all())


def helper(packs):
    ContentRule.objects.with_packs(packs)
