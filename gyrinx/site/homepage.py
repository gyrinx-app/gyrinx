"""Public home shared by visitors to both editions."""

from django.conf import settings
from django.middleware.csrf import get_token
from django.shortcuts import render
from django.urls import reverse

from gyrinx.site.models import ChangelogEntry

FEATURES = (
    (
        "Build and manage your gangs",
        "Build a Necromunda gang, equip your fighters and track their injuries and advances as you play.",
    ),
    (
        "All the latest content as it lands",
        "Find fighters, weapons and wargear for Necromunda Skirmish (N26) and N23. Gyrinx adds new releases as they arrive.",
    ),
    (
        "Take the hassle out of arbitration",
        "Run a campaign, record battles and track territories. Add your own content and house rules.",
    ),
)


def public_homepage(request):
    signup = None
    if settings.ACCOUNT_ALLOW_SIGNUPS:
        signup = {
            "checkUrl": reverse("check-username"),
            "signupUrl": reverse("account_signup"),
            "siteKey": settings.RECAPTCHA_PUBLIC_KEY,
            "csrfToken": get_token(request),
        }
    return render(
        request,
        "platform/homepage.html",
        {
            "carousel": {"trackId": "home-features"},
            "features": FEATURES,
            "signup": signup,
            "updates": ChangelogEntry.live()[:3],
        },
    )
