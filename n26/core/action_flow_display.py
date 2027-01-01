from dataclasses import asdict

from django.contrib.humanize.templatetags.humanize import naturaltime


def action_panel_props(panels):
    return [
        {
            "key": panel.action_id,
            "name": panel.name,
            "timing": panel.timing[:1].upper() + panel.timing[1:],
            "flagged": panel.flagged,
            "menu": [
                {
                    "label": item["label"],
                    "href": item["href"],
                    "tone": item.get("tone", "default"),
                    "separatorBefore": bool(item.get("separator_before")),
                }
                for item in panel.menu
                if item.get("href")
            ],
            "startHref": panel.start_href,
            "prices": [asdict(price) for price in panel.prices],
            "availableUses": panel.available_uses,
            "thresholds": list(panel.earned_thresholds),
            "problem": ""
            if any(draft.problem == panel.problem for draft in panel.drafts)
            else panel.problem,
            "drafts": [
                {
                    "key": draft.key,
                    "href": draft.href,
                    "label": draft.label,
                    "variant": draft.variant,
                    "problem": draft.problem,
                    "threshold": draft.earned_threshold,
                    "when": draft.when.isoformat() if draft.when else "",
                    "whenLabel": naturaltime(draft.when) if draft.when else "",
                }
                for draft in panel.drafts
            ],
        }
        for panel in panels
    ]
