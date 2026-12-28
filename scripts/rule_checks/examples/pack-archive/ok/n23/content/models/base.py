class ContentQuerySet:
    def with_packs(self, packs, include_archived_items=False):
        return self.filter(packs=packs, archived=include_archived_items)


class ContentManager:
    def with_packs(self, packs, include_archived_items=False):
        return self.get_queryset().with_packs(
            packs, include_archived_items=include_archived_items
        )
