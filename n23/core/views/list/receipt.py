"""Gang and fighter rating receipt.

The numbers come from the cost balance sheet, so a fighter's lines add up to
``cost_int()`` and the gang total adds up to the list total. A dirty list is
refreshed the same way as the list page. The staff reconciliation checks stay
on the debug balance sheet.
"""

from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse

from gyrinx import messages
from gyrinx.tracing import traced
from n23.core.cost.balance_sheet import build_balance_sheet
from n23.core.models.list import List
from n23.core.views.list.common import get_clean_list_or_404


@traced("list_receipt")
def list_receipt(request, id):
    """Itemised rating for a list and each of its fighters."""
    lst = get_clean_list_or_404(List, id=id)
    if lst.is_cloning:
        messages.info(
            request,
            f"{lst.name} is still joining the campaign and will appear shortly.",
        )
        target = (
            reverse("core:campaign", args=(lst.campaign_id,))
            if lst.campaign_id
            else reverse("core:lists")
        )
        return HttpResponseRedirect(target)

    return render(
        request,
        "core/list_receipt.html",
        {
            "list": lst,
            "sheet": build_balance_sheet(lst, sources=False, actions=False),
        },
    )
