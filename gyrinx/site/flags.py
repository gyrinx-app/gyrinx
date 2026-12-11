from functools import wraps

from django.http import Http404

_known: set[str] = set()


def register_flags(*slugs) -> None:
    _known.update(slugs)


def known_flags() -> frozenset:
    return frozenset(_known)


def enabled(slug, user) -> bool:
    from gyrinx.site.models import FeatureFlag

    if slug not in _known:
        raise ValueError(f"No such feature flag: {slug!r}")

    flag = FeatureFlag.objects.filter(slug=slug).first()
    if flag is None:
        return False
    return flag.open_to(user)


def switched_on(slug) -> bool:
    from gyrinx.site.models import Availability, FeatureFlag

    if slug not in _known:
        raise ValueError(f"No such feature flag: {slug!r}")

    return FeatureFlag.objects.filter(
        slug=slug,
        availability__in=[Availability.ALLOWLIST, Availability.EVERYONE],
    ).exists()


def requires_flag(slug):
    if slug not in _known:
        raise ValueError(f"No such feature flag: {slug!r}")

    def decorate(view):
        @wraps(view)
        def guarded(request, *args, **kwargs):
            if not enabled(slug, request.user):
                raise Http404(f"The {slug} feature is not open to this account")
            return view(request, *args, **kwargs)

        return guarded

    return decorate
