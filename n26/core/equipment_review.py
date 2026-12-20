"""Facts from the owned copy and all grants affected by an equipment change."""

from django.db.models import Prefetch, prefetch_related_objects

from n26.core.card import hydrate_rows
from n26.core.gang_sheet_changes import SheetChanged, review_signature
from n26.core.models import Assignment
from n26.core.operations import FieldRefusal, refund_of
from n26.core.owned import is_built_in_profile, is_possession, thing_key
from n26.library.models import marked_name


def load_contents(item):
    """Batch both kinds of dependent at each depth for the existing pricing rules.

    A grant can be both a child and a consequence. Follow the same paths as
    subtree(), including archived intermediates that still have live grants.
    """
    rows = Assignment.objects.select_related("ledger_entry").order_by("pk")
    pending = [item]
    seen = {item.pk}
    while pending:
        prefetch_related_objects(
            pending,
            Prefetch("children", queryset=rows),
            Prefetch("caused", queryset=rows),
        )
        children = {}
        for row in pending:
            for child in (*row.children.all(), *row.caused.all()):
                if child.pk not in seen:
                    children.setdefault(child.pk, child)
        pending = list(children.values())
        seen.update(children)
    contents, _ = refund_of(item)
    hydrate_rows(contents)
    return contents


def contents_of(item, parts):
    contents = []
    attached = []
    for row in sorted(parts, key=lambda row: row.pk):
        entry = getattr(row, "ledger_entry", None)
        thing = row.assignable
        contents.append(
            (
                row.pk,
                row.parent_id,
                row.caused_by_id,
                thing_key(thing),
                str(thing),
                row.rating,
                entry.paid if entry else 0,
                entry.trade_points if entry else 0,
                entry.activity_id if entry else None,
                entry.spent_by_id if entry else None,
            )
        )
        if row.pk != item.pk and is_possession(thing) and not is_built_in_profile(row):
            attached.append(marked_name(thing))
    return contents, tuple(attached)


def fighter_revision(host, item, contents, panel):
    """Exclude presentation and navigation. Edit and Equip share the same terms."""
    kind = panel["kind"]
    model = host.miniature
    return review_signature(
        host.gang,
        "fighter-equipment",
        kind,
        model.pk,
        model.name,
        model.status_revision,
        item.pk,
        host.gang.credits_unlimited,
        host.gang.credits if kind in {"accessorise", "rechoose"} else None,
        contents,
        panel.get("proceeds"),
        bool(panel.get("keepable")),
        sorted((m.pk, m.name, m.status_revision) for m in panel.get("models", [])),
        sorted((w["pk"], w["label"]) for w in panel.get("weapons", [])),
        sorted((a["pk"], a["name"], a["price"]) for a in panel.get("accessories", [])),
        panel.get("price_preview"),
    )


def validate_fighter_panel(panel, data) -> int | None:
    """Return the quoted price for accessory purchases, including free accessories."""
    if not panel or panel.get("review") != data["equipment_review"]:
        raise SheetChanged(
            "The equipment, price or available choices changed. Review the model before trying again."
        )
    kind = panel["kind"]
    if kind == "accessorise":
        for accessory in panel["accessories"]:
            if data.get("accessory") == accessory["pk"]:
                return accessory["price"]
        raise FieldRefusal("accessory", "Choose an accessory for this weapon.")
    elif kind == "rechoose" and "selection" not in data:
        raise FieldRefusal("selection", "Choose the equipment options again.")
    elif kind == "fit":
        if data.get("weapon") not in {w["pk"] for w in panel["weapons"]}:
            raise FieldRefusal("weapon", "Choose a weapon on this model.")
    elif kind == "reassign" and data.get("to") != "stash":
        if data.get("to") != "model" or data.get("miniature") not in {
            str(model.pk) for model in panel["models"]
        }:
            raise FieldRefusal("miniature", "Choose another model.")
    elif kind == "sell" and panel.get("keepable"):
        if data.get("accessories") not in {"stash", "sell"}:
            raise FieldRefusal("accessories", "Choose whether to keep the accessories.")
    return None
