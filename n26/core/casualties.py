"""Automatic placement of dead fighters and destroyed vehicles on the gang sheet."""


def casualty_group(groups):
    return next((group for group in groups if group.get("casualties")), None)


def casualty_settings(saved):
    """Read preferences before filtering out departed cards."""
    if group := casualty_group(saved.get("groups", [])):
        return {key: value for key, value in group.items() if key != "ids"}
    return saved.get("empty_casualties", {})


def default_group(ids):
    return {
        "casualties": True,
        "name": "Dead/Destroyed",
        "pin": "bottom",
        "hidden": False,
        "colour": "",
        "outline": False,
        "ids": ids,
    }


def before_bottom_pins(order, groups, pins):
    bottom = {key for key, pin in pins.items() if pin == "bottom"}
    for group in groups:
        bottom.difference_update(group["ids"])
        if group["pin"] == "bottom":
            bottom.update(group["ids"])
    return next((i for i, key in enumerate(order) if key in bottom), len(order))


def collect_cards(layout, ids, settings):
    if not ids:
        return
    group = casualty_group(layout["groups"])
    order = layout["order"]
    if group:
        offset = before_bottom_pins(group["ids"], [], layout["pins"])
        index = order.index(group["ids"][0]) + offset
        group["ids"][offset:offset] = ids
    else:
        group = {**default_group(ids), **settings}
        if group["pin"] == "top":
            index = 0
        elif group["pin"] == "bottom":
            index = len(order)
        else:
            index = before_bottom_pins(order, layout["groups"], layout["pins"])
        layout["groups"].append(group)
    order[index:index] = ids


def _slot(previous, key, current):
    """Anchor a returning card to the closest surviving neighbour."""
    index = previous.index(key)
    for distance in range(1, len(previous)):
        if index + distance < len(previous) and previous[index + distance] in current:
            return current.index(previous[index + distance])
        if index >= distance and previous[index - distance] in current:
            return current.index(previous[index - distance]) + 1
    return min(index, len(current))


def save_returns(layout, saved, default, dead):
    """Keep one roster order with vacancies, independent of where casualties move."""
    places = {
        key: place for key, place in saved.get("returns", {}).items() if key in dead
    }
    previous = saved.get("return_order", saved.get("order", []))
    for key in default:
        if key in dead and key not in previous:
            places[key] = {"group": None, "pin": None}
    if not places:
        return
    order = [key for key in layout["order"] if key not in places]
    for source in (previous, default):
        for key in source:
            if key in places and key not in order:
                order.insert(_slot(source, key, order), key)
    layout["returns"] = places
    layout["return_order"] = order


def _remember(layout, key, group):
    places = layout.setdefault("returns", {})
    layout.setdefault("return_order", layout["order"].copy())
    if group:
        ids = group["ids"]
        for place in places.values():
            previous = place["group"]
            if previous and key in previous["ids"] and set(ids) <= set(previous["ids"]):
                ids = previous["ids"]
        group = {**group, "ids": ids}
    places[key] = {
        "group": group,
        "pin": layout["pins"].pop(key, None),
    }


def _restore(layout, key, place):
    order = layout["order"]
    groups = layout["groups"]
    if place["pin"]:
        layout["pins"][key] = place["pin"]
    previous_order = layout["return_order"]
    missing = layout["returns"]
    if not missing:
        del layout["return_order"]
    active = [item for item in order if item not in missing]
    slot = _slot(previous_order, key, active)
    if slot < len(active):
        index = order.index(active[slot])
    elif active:
        index = order.index(active[-1]) + 1
    else:
        index = before_bottom_pins(order, groups, layout["pins"])
    previous = place["group"]
    if previous:
        peers = previous["ids"]
        candidates = [
            group
            for group in groups
            if not group.get("casualties") and set(peers).intersection(group["ids"])
        ]
        # Groups have no persistent ID. Prefer the original name when peers split.
        matched = [group for group in candidates if group["name"] == previous["name"]]
        if (
            not matched
            and len(candidates) == 1
            and set(candidates[0]["ids"]) <= set(peers)
        ):
            matched = candidates
        if matched:
            group = max(matched, key=lambda g: len(set(peers).intersection(g["ids"])))
            offset = _slot(peers, key, group["ids"])
            index = order.index(group["ids"][0]) + offset
            group["ids"].insert(offset, key)
            order.insert(index, key)
            return
    # A group created during the absence must stay contiguous.
    for group in groups:
        start = order.index(group["ids"][0])
        if start < index < start + len(group["ids"]):
            index = start
            break
    order.insert(index, key)
    if previous and not set(previous["ids"]).intersection(active):
        groups.append({**previous, "ids": [key]})


def change_status(layout, key, dead):
    order = layout["order"]
    if key not in order:
        return
    groups = layout.setdefault("groups", [])
    group = next((g for g in groups if key in g["ids"]), None)
    if (
        not dead
        and key not in layout.get("returns", {})
        and not (group and group.get("casualties"))
    ):
        return
    layout.setdefault("pins", {})
    if dead:
        _remember(layout, key, group)
    order.remove(key)
    if group:
        group["ids"] = [item for item in group["ids"] if item != key]
        if not group["ids"]:
            groups.remove(group)
            if group.get("casualties"):
                layout["empty_casualties"] = {
                    k: v for k, v in group.items() if k != "ids"
                }
    if dead:
        collect_cards(layout, [key], layout.get("empty_casualties", {}))
    else:
        layout["pins"].pop(key, None)
        if place := layout.get("returns", {}).pop(key, None):
            _restore(layout, key, place)
        else:
            order.insert(before_bottom_pins(order, groups, layout["pins"]), key)
    layout["group_version"] = layout.get("group_version", 0) + 1
