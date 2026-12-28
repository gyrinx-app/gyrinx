from django.urls import reverse


def home_url(user):
    return reverse("n26-dashboard" if user else "core:index")


def dice_url():
    return reverse("core:dice")
