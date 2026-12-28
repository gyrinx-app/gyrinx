from django.db import models


class CampaignManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().unarchived()
