from django.urls import reverse


def list_url(pk):
    return reverse("core:list", args=[pk])
