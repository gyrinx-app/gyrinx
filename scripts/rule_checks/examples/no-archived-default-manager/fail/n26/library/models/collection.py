from django.db import models
from django.db.models import Q


class CollectionManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().exclude(Q(archived=True)).filter(staged=False)
