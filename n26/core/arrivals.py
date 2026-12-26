from urllib.parse import parse_qs, urlencode, urlsplit

from django.urls import reverse

from n26.library.staged import sees_staged

MAX_ASKS = 20


def any_interstitials(*, include_staged=True):
    from n26.library.models import InterstitialSlot

    rows = InterstitialSlot.objects.all()
    if not include_staged:
        rows = rows.filter(staged=False, interstitial__staged=False)
    return rows.exists()


def arrived(gang, written):
    from n26.core.card import build_gang_card, build_modifier_index, carriers
    from n26.core.effects import compute, compute_gang
    from n26.core.render import GANG_SLOT_HOST

    if not written:
        return []
    gang_card = build_gang_card(gang)
    cards = gang_card.members
    index = build_modifier_index(carriers(gang_card, *cards.values()))
    computed = [(GANG_SLOT_HOST, compute_gang(gang_card, index))]
    computed.extend((str(pk), compute(card, index)) for pk, card in cards.items())
    found = []
    for host, done in computed:
        for slot in done.choices:
            anchor = getattr(slot.anchor, "assignment", None)
            if anchor is None or slot.identity is None:
                continue
            if str(anchor.pk) in written:
                found.append((host, slot))
    return found


def interstitials_on(slot_pks, *, include_staged=False):
    from n26.library.models import InterstitialSlot

    if not slot_pks:
        return {}
    rows = (
        InterstitialSlot.objects.filter(slot_id__in=slot_pks)
        .select_related("interstitial")
        .order_by("interstitial__position", "interstitial__name", "position")
    )
    if not include_staged:
        rows = rows.filter(staged=False, interstitial__staged=False)
    found = {}
    for row in rows:
        found.setdefault(row.slot_id, []).append(row)
    return found


def asking(gang, written, *, include_staged=False, hosts=None):
    from n26.core.render import is_tier_ladder, slot_key

    open_slots = [
        (host, slot)
        for host, slot in arrived(gang, written)
        if slot.slot is not None and slot.max_picks > 0 and not slot.is_resolved
        if not is_tier_ladder(slot)
        if hosts is None or host in hosts
    ]
    if not open_slots:
        return []
    carrying = interstitials_on(
        {slot.slot.pk for _, slot in open_slots}, include_staged=include_staged
    )
    return [
        slot_key(slot, host) for host, slot in open_slots if slot.slot.pk in carrying
    ]


def next_url(gang, keys, back):
    asked = []
    for key in keys:
        if key and key not in asked:
            asked.append(key)
    if len(asked) > MAX_ASKS:
        back = next_url(gang, asked[MAX_ASKS:], back)
        asked = asked[:MAX_ASKS]
    return (
        reverse("n26-next", args=[gang.pk])
        + "?"
        + urlencode([*(("ask", key) for key in asked), ("next", back)])
    )


def _already_asking(gang, back):
    parts = urlsplit(back)
    if parts.path != reverse("n26-next", args=[gang.pk]):
        return None
    query = parse_qs(parts.query)
    return query.get("ask", []), query.get("next", [""])[0]


def arriving(request, gang, op, *, hosts=None):
    if not op.written or not any_interstitials():
        return []
    shown = sees_staged(request.user)
    if not shown and not any_interstitials(include_staged=False):
        return []
    return asking(gang, op.written, include_staged=shown, hosts=hosts)


def toward(gang, keys, back):
    standing = _already_asking(gang, back)
    if standing is not None:
        asked, back = standing
        keys = [*asked, *(key for key in keys if key not in asked)]
    return next_url(gang, keys, back)


def onward(request, gang, op, back, *, hosts=None):
    keys = arriving(request, gang, op, hosts=hosts)
    if not keys:
        return back
    return toward(gang, keys, back)
