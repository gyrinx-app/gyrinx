"""Homepage signup preflight. Final validation stays with allauth."""

from datetime import timedelta
from ipaddress import IPv6Address, ip_address, ip_network
from math import ceil

from allauth.account.adapter import get_adapter
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.http.request import split_domain_port
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST
from django_recaptcha import client

from gyrinx.account_forms import SignupForm
from gyrinx.accounts.models import UsernameCheckBudget

BURST = 6
REFILL = timedelta(minutes=2)


def _network_key(ip):
    address = ip_address(ip)
    if isinstance(address, IPv6Address):
        address = address.ipv4_mapped or ip_network(f"{address}/64", strict=False)
    return salted_hmac("username-check", str(address), algorithm="sha256").hexdigest()


@transaction.atomic
def _consume(network):
    # Each accepted request adds one refill interval to the time the bucket
    # will be full. Lock the row only for accounting, never during verification.
    bucket, created = UsernameCheckBudget.objects.select_for_update().get_or_create(
        network=network, defaults={"full_at": timezone.now}
    )
    now = timezone.now()
    if created:
        UsernameCheckBudget.objects.filter(
            full_at__lt=now - timedelta(hours=1)
        ).delete()
    next_full = max(now, bucket.full_at) + REFILL
    wait = next_full - now - BURST * REFILL
    if wait > timedelta(0):
        return ceil(wait.total_seconds())
    bucket.full_at = next_full
    bucket.save(update_fields=["full_at"])
    return 0


def _verified(request, token, ip):
    if not settings.RECAPTCHA_PRIVATE_KEY or not token or len(token) > 8192:
        return False
    result = client.submit(token, settings.RECAPTCHA_PRIVATE_KEY, ip)
    host, _ = split_domain_port(request.get_host())
    return (
        result.is_valid
        and result.action == "check_username"
        and result.extra_data.get("hostname") == host
        and float(result.extra_data.get("score", 0))
        >= settings.RECAPTCHA_REQUIRED_SCORE
    )


@never_cache
@require_POST
@csrf_protect
@sensitive_post_parameters()
def check_username(request):
    adapter = get_adapter()
    if not adapter.is_open_for_signup(request):
        return JsonResponse({}, status=403)
    ip = adapter.get_client_ip(request)
    network = _network_key(ip)
    key = f"username-check:{network}"
    # Repeated requests on a blocked worker need neither SQL nor a Google call.
    retry_at = cache.get(key)
    wait = ceil((retry_at - timezone.now()).total_seconds()) if retry_at else 0
    if wait <= 0:
        wait = _consume(network)
        if wait:
            cache.set(key, timezone.now() + timedelta(seconds=wait), timeout=wait)
    if wait:
        return JsonResponse({}, status=429, headers={"Retry-After": str(wait)})

    try:
        verified = _verified(request, request.POST.get("token"), ip)
    except OSError, ValueError, TypeError, KeyError:
        return JsonResponse({}, status=503)
    if not verified:
        return JsonResponse({}, status=403)

    try:
        username = SignupForm().fields["username"].clean(request.POST.get("username"))
        adapter.clean_username(username)
    except ValidationError:
        return JsonResponse({"available": False})
    return JsonResponse({"available": True})
