from django.db import models


class CampaignManager(models.Manager):
    def involving(self, user):
        return self.get_queryset().filter(owner=user, archived=False)
