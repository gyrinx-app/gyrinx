from django.db import models


class ContentManager(models.Manager):
    def unarchived(self):
        return self.get_queryset().filter(archived=False)

    def selectable(self):
        return self.get_queryset().unarchived()
