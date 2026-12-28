class ContentAttribute:
    objects = None


def test_subscribed_list_sees_pack_attribute(lst):
    ContentAttribute.objects.with_packs(lst.packs.all())
