"""Further module-level gyrinx.querysets imports this rule owns."""

import gyrinx.querysets as campaign_search
from gyrinx.querysets import search_queryset as campaign_search_queryset

USED = (campaign_search, campaign_search_queryset)
