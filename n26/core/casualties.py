"""Automatic placement of dead fighters and destroyed vehicles on the gang sheet."""


def casualty_group(groups):
    return next((group for group in groups if group.get("casualties")), None)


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
        layout["groups"].append(group)
        index = 0 if group["pin"] == "top" else len(order)
    order[index:index] = ids


def _remember(layout, key, group):
    places = layout.setdefault("returns", {})
    index = layout["order"].index(key)
    # Count earlier vacancies so several cards can return in any order.
    for reserved in sorted(place["index"] for place in places.values()):
        if reserved <= index:
            index += 1
    if group:
        ids = group["ids"]
        for place in places.values():
            previous = place["group"]
            if previous and key in previous["ids"] and set(ids) <= set(previous["ids"]):
                ids = previous["ids"]
        group = {**group, "ids": ids}
    places[key] = {
        "index": index,
        "group": group,
        "pin": layout["pins"].pop(key, None),
    }


def _restore(layout, key, place):
    order = layout["order"]
    groups = layout["groups"]
    if place["pin"]:
        layout["pins"][key] = place["pin"]
    missing = layout["returns"]
    index = place["index"] - sum(p["index"] < place["index"] for p in missing.values())
    previous = place["group"]
    if previous:
        peers = [item for item in previous["ids"] if item not in missing]
        for group in groups:
            if group.get("casualties") or not set(peers).intersection(group["ids"]):
                continue
            offset = min(peers.index(key), len(group["ids"]))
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
    if previous and peers == [key]:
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
