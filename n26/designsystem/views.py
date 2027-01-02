import json
from pathlib import Path
from typing import NotRequired, TypedDict
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect, render
from django.template.context_processors import csrf
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.clickjacking import xframe_options_sameorigin

from n26.core import icons
from n26.core.brand_icons import BRAND_ICONS
from n26.core.forms import EditCampaignForm

from . import catalog, introspect, pages, printlab, refinement, sampledata, tokens
from .forms import (
    UNSAFE_HTML,
    RichTextForm,
    bound_signup_form,
    create_gang_context,
)

ICON_PAGE_SIZE = 120


def _base_context(page=None):
    return {
        "gallery_page": pages.PAGES[page] if page else None,
        "comparison_title": pages.COMPARISON.title,
        "kit_version": introspect.kit_version(),
    }


@staff_member_required
def index(request):
    return render(
        request,
        "designsystem/index.html",
        _base_context("index") | {"levels": catalog.LEVELS},
    )


@staff_member_required
def component(request, slug):
    found = catalog.get(slug)
    if found is None:
        raise Http404(f"No component {slug!r}")

    ordered = catalog.COMPONENTS
    position = ordered.index(found)
    cotton_demo = request.GET.get("cotton")
    if cotton_demo is not None and not any(
        d.slug == cotton_demo for d in found.paired_demos
    ):
        raise Http404("Unknown paired example")

    return render(
        request,
        "designsystem/component.html",
        _base_context()
        | {
            "component": found,
            "cotton_demo": cotton_demo,
            "apis": introspect.react_apis() if found.react_names else {},
            "previous": ordered[position - 1] if position else None,
            "next": ordered[position + 1] if position + 1 < len(ordered) else None,
        }
        | _demo_context(request, found, found.demos),
    )


def _demo_context(request, found, examples, gallery_samples=None):
    needs_rich_text = any("c-n26.rich-text" in demo.source for demo in examples)
    icon_context = {}
    if found.slug == "icon" and gallery_samples is not None:
        # Embedded examples block form submissions and pagination.
        icon_context = {
            "icon_names": ("users", "swords", "dice-6", "skull"),
            "icon_page": None,
        }
    elif found.slug == "icon":
        icon_query = request.GET.get("q", "").strip()
        icon_names = icons.names()
        matching_icons = [
            name for name in icon_names if icon_query.casefold() in name.casefold()
        ]
        icon_paginator = Paginator(matching_icons, ICON_PAGE_SIZE)
        icon_page = icon_paginator.get_page(request.GET.get("page"))
        icon_context = {
            "icon_names": icon_page.object_list,
            "icon_page": icon_page,
            "icon_page_numbers": icon_paginator.get_elided_page_range(
                icon_page.number, on_each_side=2, on_ends=1
            ),
            "icon_ellipsis": icon_paginator.ELLIPSIS,
            "icon_query": icon_query,
            "icon_result_count": len(matching_icons),
            "icon_total": len(icon_names),
            "brand_icon_names": BRAND_ICONS,
        }
    samples = gallery_samples or _samples()
    return {
        **samples,
        "gang_preview": lambda: sampledata.gang_sheet_preview(request, samples),
        "needs_rich_text": needs_rich_text,
        **icon_context,
    }


def _samples():
    return {
        "page_obj": Paginator(range(96), 10).page(4),
        "signup_form": bound_signup_form(),
        **create_gang_context(),
        "rich_text_form": RichTextForm(),
        "unsafe_html": UNSAFE_HTML,
        "model_card": sampledata.model_card(),
        "card_texture_examples": sampledata.card_texture_examples,
        "model_card_editable": sampledata.model_card_editable(),
        "model_card_digital": sampledata.model_card_digital(),
        "model_card_unwritten": sampledata.model_card_unwritten(),
        "model_card_founding": sampledata.model_card_founding(),
        "model_card_actions_waiting": sampledata.model_card_actions_waiting(),
        "model_card_written": sampledata.model_card_written(),
        "model_card_in_recovery": sampledata.model_card_in_recovery(),
        "model_card_dead": sampledata.model_card_dead(),
        "model_card_pet": sampledata.model_card_pet(),
        "model_card_in_the_stash": sampledata.model_card_in_the_stash(),
        "model_card_header_short": sampledata.model_card_header_short(),
        "model_card_header_long_name": sampledata.model_card_header_long_name(),
        "model_card_header_long_owner": sampledata.model_card_header_long_owner(),
        "model_card_header_long_both": sampledata.model_card_header_long_both(),
        "model_card_header_badged": sampledata.model_card_header_badged(),
        **sampledata.context(),
    }


def _gallery_entry(request, samples, component, example=None, implementation=""):
    examples = (example,) if example else component.demos
    href = reverse("designsystem:component", args=[component.slug])
    if not examples:
        return {"name": component.slug, "href": href, "examples": []}
    first = examples[0]
    cotton_demo = first.slug if implementation == "Cotton" else None
    if example:
        href = first.detail_url(component.slug, cotton_demo=cotton_demo)
    document = None
    if component.slug not in {
        "campaign-gangs",
        "campaign-assets",
        "view-campaign-sheet",
    }:
        document = render_to_string(
            "designsystem/view_preview.html",
            _demo_context(request, component, [first], samples)
            | {
                "component": component,
                "preview_demo": first,
                "cotton_demo": cotton_demo,
            },
        )
    return {
        "document": document,
        "implementation": implementation,
        "showTitle": bool(example),
        "fullWidth": component.full_width_preview,
        "name": component.slug,
        "href": href,
        "variants": reverse(
            "designsystem:gallery", query={"component": component.slug}
        ),
        "examples": [
            {
                "slug": demo.slug,
                "title": demo.title,
                "implementation": (
                    "React" if demo.react_example and not cotton_demo else "Cotton"
                ),
                "preview": reverse(
                    "designsystem:example",
                    args=[component.slug, demo.slug],
                    query={"react": "1"}
                    if demo.react_example and not cotton_demo
                    else None,
                ),
                "source": demo.detail_url(
                    component.slug, cotton_demo=cotton_demo, code=True
                ),
            }
            for demo in examples
        ],
    }


def _comparison(request, samples, component):
    return {
        "heading": component.title,
        "anchor": component.slug,
        "href": reverse("designsystem:component", args=[component.slug]),
        "total": len(component.demos),
        "pairs": [
            [
                _gallery_entry(request, samples, component, demo, implementation)
                for implementation in ("React", "Cotton")
            ]
            for demo in component.paired_demos
        ],
    }


@staff_member_required
def gallery(request):
    samples = _samples() | {"request": request} | csrf(request)
    selected = request.GET.get("component")
    compare = request.GET.get("compare") == "1"
    found = catalog.get(selected) if selected is not None else None
    if selected is not None and found is None:
        raise Http404("Unknown component")
    if found:
        level = found.family.level
    else:
        key = request.GET.get("level", catalog.PRIMITIVES.anchor)
        level = next((item for item in catalog.LEVELS if item.anchor == key), None)
        if level is None:
            raise Http404("Unknown level")

    paired = level.paired_components
    if found:
        paired = [found] if found in paired else []
    levels = catalog.LEVELS
    if compare:
        groups = [_comparison(request, samples, item) for item in paired]
        levels = [item for item in catalog.LEVELS if item.paired_components]
    elif found:
        groups = [
            {
                "heading": found.title,
                "anchor": found.slug,
                "panels": found.family.panels,
                "entries": [
                    _gallery_entry(request, samples, found, demo)
                    for demo in found.demos or (None,)
                ],
            }
        ]
    else:
        groups = [
            {
                "heading": " · ".join(filter(None, [family.scope, family.name])),
                "anchor": family.anchor,
                "panels": family.panels,
                "entries": [
                    _gallery_entry(request, samples, item) for item in family.components
                ],
            }
            for family in level.families
        ]
    context = _base_context("gallery")
    if found:
        title = found.title
        context["gallery_page"] = pages.GalleryPage(
            f"{level.name} / {title}", title, ""
        )
        destinations = (
            [
                {
                    "name": name,
                    "href": f"?component={found.slug}"
                    + ("&compare=1" if paired_mode else ""),
                    "current": compare == paired_mode,
                }
                for paired_mode, name in (
                    (False, "All examples"),
                    (True, pages.COMPARISON.title),
                )
            ]
            if paired
            else []
        )
    else:
        if compare:
            context["gallery_page"] = pages.COMPARISON
        destinations = [
            {
                "name": item.name,
                "href": f"?level={item.anchor}" + ("&compare=1" if compare else ""),
                "current": item == level,
            }
            for item in levels
        ]
    return render(
        request,
        "designsystem/gallery.html",
        context
        | {
            "destinations": destinations,
            "level": level,
            "selected": found,
            "compare": compare,
            "can_compare": bool(paired),
            "gallery_props": {"groups": groups, "single": bool(found)},
        },
    )


@staff_member_required
@xframe_options_sameorigin
def example(request, slug, variant):
    found = catalog.get(slug)
    if found is None:
        raise Http404("Unknown component")
    demo = next((item for item in found.demos if item.slug == variant), None)
    react = request.GET.get("react") == "1"
    if demo is None or (react and not demo.react_example):
        raise Http404("Unknown example")
    return render(
        request,
        "designsystem/view_preview.html",
        _demo_context(request, found, [demo])
        | {
            "component": found,
            "preview_demo": demo,
            "cotton_demo": demo.slug if demo.template_name and not react else None,
        },
    )


@staff_member_required
def theming(request):
    return render(
        request,
        "designsystem/theming.html",
        _base_context("theming")
        | {
            "buckets": tokens.BUCKETS,
            "presets": tokens.PRESETS,
            "presets_json": json.dumps(tokens.PRESETS),
        },
    )


class _SampleWeapon(TypedDict):
    pk: str
    label: str
    qualifier: str
    notes: list[str]
    help: str
    staged: bool
    url: NotRequired[str]
    search: NotRequired[str]


@staff_member_required
def react_ui(request):
    return render(
        request,
        "designsystem/react_ui.html",
        _base_context("react_ui")
        | {
            "components": sorted(catalog.REACT_COMPONENTS.items()),
            "standalone": catalog.standalone_react_names(),
            "apis": introspect.react_apis(),
        },
    )


@staff_member_required
def react_demo(request):
    rows: list[_SampleWeapon] = [
        {
            "pk": "sample-lasgun",
            "label": "Lasgun",
            "qualifier": "House",
            "notes": ["15cr"],
            "help": "Basic weapon",
            "staged": False,
        },
        {
            "pk": "sample-autopistol",
            "label": "Autopistol",
            "qualifier": "",
            "notes": ["10cr"],
            "help": "Pistol",
            "staged": False,
        },
        {
            "pk": "sample-lasgun-staged",
            "label": "Lasgun",
            "qualifier": "Trading post",
            "notes": ["15cr"],
            "help": "Needs review",
            "staged": True,
        },
    ]
    for row in rows:
        row["url"] = reverse("authoring-leaf", args=["weapon"])
        row["search"] = " ".join(
            [
                row["label"],
                row["qualifier"],
                row["help"],
                *row["notes"],
                "staged" if row["staged"] else "",
            ]
        ).lower()
    directory = Path(__file__).resolve().parent
    return render(
        request,
        "designsystem/react.html",
        _base_context("react")
        | {
            "demo": {
                "rows": rows,
                "pluralLabel": "sample weapons",
                "bulkActionUrl": None,
            },
            "entry_source": (
                directory.parent / "frontend/islands/authoring-list/entry.tsx"
            ).read_text(),
            "template_source": (
                directory / "templates/designsystem/react_example.html"
            ).read_text(),
        },
    )


@staff_member_required
def reorder_demo(request):
    directory = Path(__file__).resolve().parent
    frontend = directory.parent / "frontend"
    return render(
        request,
        "designsystem/reorder.html",
        _base_context("reorder")
        | {
            "demo": {},
            "component_source": (
                frontend / "islands/reorder-demo/ReorderDemo.tsx"
            ).read_text(),
            "adapter_source": (frontend / "ui/reorder/Reorder.tsx").read_text(),
            "entry_source": (frontend / "islands/reorder-demo/entry.tsx").read_text(),
            "template_source": (
                directory / "templates/designsystem/reorder_example.html"
            ).read_text(),
        },
    )


@staff_member_required
def tactic_card_preview(request):
    from n26.core.colours import GANG_COLOURS

    return render(
        request,
        "designsystem/tactic_card_preview.html",
        _base_context("tactic_card_preview")
        | {
            "demo": {"colours": GANG_COLOURS},
            "source": (
                Path(__file__).resolve().parent.parent
                / "frontend/islands/gang-tactics/CardDemo.tsx"
            ).read_text(),
        },
    )


@staff_member_required
def react_model_preview(request):
    from dataclasses import replace

    from n26.core.model_card_display import model_card_props
    from n26.core.model_preview import model_preview_props

    cards = sampledata.model_preview_cards()
    stored_examples = []
    for stored in sampledata.model_card_equip_examples():
        stored.counters = [
            replace(line, adjust_href="", assignment_id=f"gallery-counter-{index}")
            for index, line in enumerate(stored.counters)
        ]
        stored.equipment = [
            replace(line, id=f"gallery-gear-{index}")
            for index, line in enumerate(stored.equipment)
        ]
        stored_examples.append(
            {
                "card": stored,
                "props": {
                    "card": model_card_props(
                        stored, rename_href="#rename", status_href="#status"
                    )
                },
            }
        )
    return render(
        request,
        "designsystem/react_model_preview.html",
        _base_context()
        | {
            "examples": [
                {"card": card, "props": model_preview_props(card)} for card in cards
            ],
            "stored_examples": stored_examples,
        },
    )


@staff_member_required
def card_lab(request):
    from .cardlab import examples

    return render(
        request, "designsystem/card_lab.html", _base_context("card_lab") | examples()
    )


@staff_member_required
def texture_lab(request):
    from .cardlab import examples

    # The lab textures cards of different heights, so take varied examples.
    fighters = [case["selections"][0]["visitor"] for case in examples()["lab"]["cases"]]
    return render(
        request,
        "designsystem/texture_lab.html",
        _base_context("texture_lab") | {"lab": {"fighters": fighters[:3]}},
    )


@staff_member_required
def print_lab(request):
    options = printlab.Options.from_request(request)
    return render(
        request,
        "designsystem/print_lab.html",
        _base_context("print_lab")
        | {
            "options": options,
            "pages": printlab.PAGES,
            "orientations": printlab.ORIENTATIONS,
            "specimens": printlab.SPECIMENS,
            "sheet_url": f"{reverse('designsystem:print_sheet')}?{options.query}",
        },
    )


@staff_member_required
@xframe_options_sameorigin
def print_sheet(request):
    return render(
        request,
        "designsystem/print_sheet.html",
        printlab.sheet_context(printlab.Options.from_request(request)),
    )


@staff_member_required
def sample_fragment(request):
    return render(
        request,
        "designsystem/sample_fragment.html",
        {"card": sampledata.model_card()},
    )


FORM_EXAMPLES = {
    "reference": "Hierarchy reference",
    "campaign": "Edit campaign",
    "gang": "Create a gang",
}
FORM_SURFACES = {
    "page": "Page background",
    "form": "One card",
    "sections": "Section cards",
}


def _form_preview_context(request, demo):
    example = request.GET.get("form", "reference")
    surface = request.GET.get("surface", "sections")
    if example not in FORM_EXAMPLES or surface not in FORM_SURFACES:
        raise Http404("Unknown form preview")

    gallery_form = None
    editor_media = None
    if example == "campaign":
        gallery_form = EditCampaignForm(
            initial={
                "name": "The Sump Road",
                "budget": 1000,
                "summary": "<p>Meet at the east gate before the opening battle.</p>",
            }
        )
        widget = gallery_form.fields["summary"].widget
        config = widget.mce_attrs.copy()
        config.pop("images_upload_handler", None)
        config.update(automatic_uploads=False, paste_data_images=False)
        widget.mce_attrs = config
        editor_media = gallery_form.media
    if example != "reference":
        demo = f"designsystem/form_preview/{example}.html"

    return {
        "form_preview": True,
        "form_preview_example": example,
        "form_preview_surface": surface,
        "form_preview_examples": FORM_EXAMPLES,
        "form_preview_surfaces": FORM_SURFACES,
        "demo_template": demo,
        "form_preview_campaign": gallery_form,
        "form_preview_editor_media": editor_media,
        "needs_rich_text": example != "gang",
    }


@staff_member_required
def view_preview(request, slug):
    found = catalog.get(slug)
    if found is None:
        raise Http404(f"No view {slug!r}")
    # A standalone React demo may precede the page template in a mixed entry.
    demo = next(
        (item for item in found.demos if item.template_name or found.react_only), None
    )
    if demo is None:
        raise Http404(f"No view {slug!r}")
    return render(
        request,
        "designsystem/view_preview.html",
        _demo_context(request, found, [demo])
        | {
            "component": found,
            "preview_demo": demo if found.react_only else None,
            "demo_template": demo.template_name,
            **(
                _form_preview_context(request, demo.template_name)
                if slug == "form-page"
                else {}
            ),
        },
    )


_SHELL_BANNER = {
    "id": "3f47d1a0-0000-4000-8000-000000000001",
    "colour": "info",
    "text": "The site banner sits above the nav, where it cannot be missed.",
    "cta_text": "Read the notes",
    "cta_url": "#",
}


@staff_member_required
def shell_home(request):
    messages.info(request, "Messages land above the content, one alert each.")
    return render(
        request,
        "designsystem/shell/home.html",
        {"banner": _SHELL_BANNER, **sampledata.dashboard_context()},
    )


@staff_member_required
def shell_new_gang(request):
    return render(
        request,
        "designsystem/shell/new_gang.html",
        {
            "banner": _SHELL_BANNER,
            "gang_owner": sampledata.OWNER,
            **create_gang_context(),
        },
    )


@staff_member_required
def shell_hire(request):
    here = reverse("designsystem:shell_hire")
    if request.method == "POST":
        entry = sampledata.hire_entry(request.POST.get("hire"))
        if entry is not None:
            return redirect(f"{here}?{urlencode({'hire': slugify(entry.name)})}")
        return redirect(here)
    messages.success(request, "Hired Vex — Ganger, 80¢.")
    return render(
        request,
        "designsystem/shell/hire.html",
        {
            "banner": _SHELL_BANNER,
            **sampledata.nav_context(),
            "gang_owner": sampledata.OWNER,
            "hire_entry": sampledata.hire_entry(request.GET.get("hire")),
            **create_gang_context(),
            **sampledata.hire_context(),
        },
    )


@staff_member_required
def shell_next(request):
    here = reverse("designsystem:shell_next")
    if request.method == "POST":
        return redirect(here)
    messages.success(request, "Founded The Forgotten.")
    return render(
        request,
        "designsystem/shell/next.html",
        {
            "banner": _SHELL_BANNER,
            **sampledata.nav_context(),
            "screen": sampledata.arrival_screen(),
            "here": here,
            "gang_name": "The Forgotten",
        },
    )


@staff_member_required
def shell_gang(request):
    samples = {
        **sampledata.nav_context(),
        **sampledata.gang_sheet_context(),
        **sampledata.dashboard_context(),
    }
    return render(
        request,
        "designsystem/shell/gang.html",
        {
            "banner": _SHELL_BANNER,
            **samples,
            "gang_preview": sampledata.gang_sheet_preview(request, samples),
        },
    )


@staff_member_required
def shell_campaign(request):
    return render(
        request,
        "designsystem/shell/campaign.html",
        {
            "banner": _SHELL_BANNER,
            **sampledata.nav_context(),
            **sampledata.campaign_sheet_context(),
            **sampledata.dashboard_context(),
        },
    )


@staff_member_required
def shell_print(request):
    return render(
        request,
        "designsystem/shell/print.html",
        {
            "banner": _SHELL_BANNER,
            **sampledata.nav_context(),
            **printlab.sheet_context(printlab.Options.from_request(request)),
            **sampledata.gang_sheet_context(),
        },
    )


@staff_member_required
def shell_shop(request):
    return render(
        request,
        "designsystem/shell/shop.html",
        {
            "banner": _SHELL_BANNER,
            **sampledata.nav_context(),
            **sampledata.trading_post_context(),
        },
    )


@staff_member_required
def token_reference(request):
    return render(
        request,
        "designsystem/tokens.html",
        _base_context("tokens")
        | {
            "buckets": tokens.BUCKETS,
            "weights": tokens.WEIGHTS,
            "sizes": tokens.SIZES,
        },
    )


@staff_member_required
def refinement_lab(request):
    case = refinement.case_for(request.GET.get("case", "density"))
    if case is None:
        raise Http404("No refinement example matches that case.")
    return render(
        request,
        "designsystem/refinement_lab.html",
        _base_context("refinement_lab")
        | {
            "case_tabs": [
                {
                    "label": item.label,
                    "href": f"{reverse('designsystem:refinement_lab')}?case={item.slug}",
                    "current": item == case,
                }
                for item in refinement.CASES
            ],
            "case": case,
            "examples": case.examples(),
            "fighters": refinement.FIGHTERS,
        },
    )


@staff_member_required
def refinement_preview(request):
    case = refinement.case_for(request.GET.get("case", "density"))
    stage = request.GET.get("stage", "after")
    if case is None or stage not in {"before", "after"}:
        raise Http404("No refinement example matches those options.")
    demo = next(demo for demo in case.examples() if demo.slug == f"{case.slug}-{stage}")
    return render(
        request,
        "designsystem/refinement_preview.html",
        {"case": case, "stage": stage, "demo": demo, "fighters": refinement.FIGHTERS},
    )
