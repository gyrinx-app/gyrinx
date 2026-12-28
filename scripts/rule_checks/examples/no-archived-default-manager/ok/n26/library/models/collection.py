from django.db import models


class CollectionManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset()
