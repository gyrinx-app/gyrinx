from django.db import models


class ContentManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(archived=False)

    def unarchived(self):
        return self.get_queryset().filter(archived=False)
