import type { CSSProperties } from "react";
import type { Layout, Member, Sheet } from "./sheet";

export type Pin = "" | "top" | "bottom";
export type Group = {
    casualties?: true;
    ids: string[];
    name: string;
    colour: string;
    pin: Pin;
    hidden: boolean;
    outline: boolean;
};
export type Panel = "actions" | "stash" | "campaign";
export type Arrangement = {
    order: string[];
    groups: Group[];
    hidden: string[];
    pins: Record<string, Pin>;
    panels: Panel[];
};
export const panelLabels = {
    stash: "Stash",
    actions: "Actions",
    campaign: "Campaign",
};
export const defaultPanels: Panel[] = ["stash", "actions", "campaign"];
export function panels(
    sheet: Sheet,
    order = sheet.layout?.panels ?? defaultPanels,
) {
    return order.filter(
        (key) =>
            key === "stash" ||
            (key === "campaign" ? sheet.campaign : sheet.activities),
    );
}

export function initialLayout(layout: Layout, reset = false): Arrangement {
    return {
        order: reset ? layout.default : layout.order,
        groups: (reset ? layout.defaultGroups : layout.groups) ?? [],
        hidden: (!reset && layout.hidden) || [],
        pins: (!reset && layout.pins) || {},
        panels: (!reset && layout.panels) || defaultPanels,
    };
}

export function groupStyle(group: Group): CSSProperties {
    const tint = group.colour
        ? `var(--color-${group.colour}-500)`
        : "var(--color-box-border)";
    return {
        borderColor: tint,
        backgroundColor: group.colour
            ? `color-mix(in srgb, ${tint} 10%, transparent)`
            : undefined,
    };
}

export const groupEnd = (group: Group) => "tail-" + group.ids[0];
export const groupKey = (group: Group) => "group-" + group.ids[0];
export function blocks(draft: Arrangement) {
    const groups = new Map(
        draft.groups.flatMap((group) =>
            group.ids.map((id) => [id, group] as const),
        ),
    );
    return draft.order.flatMap((id) => {
        const group = groups.get(id);
        return group && id !== group.ids[0]
            ? []
            : [
                  {
                      key: group ? groupKey(group) : id,
                      group,
                      ids: group?.ids ?? [id],
                  },
              ];
    });
}

export function ungroup(draft: Arrangement, selected: string[]): Arrangement {
    const chosen = new Set(selected);
    return {
        ...draft,
        groups: draft.groups.flatMap((group) => {
            if (!group.ids.some((id) => chosen.has(id))) return [group];
            const ids = group.ids.filter((id) => !chosen.has(id));
            return ids.length < (group.casualties ? 1 : 2)
                ? []
                : [{ ...group, ids }];
        }),
    };
}

export function combine(draft: Arrangement, group: Group): Arrangement {
    const rest = ungroup(draft, group.ids);
    const first = draft.order.findIndex((id) => group.ids.includes(id));
    const order = draft.order.filter((id) => !group.ids.includes(id));
    // Pull a partial selection out beside the remaining group.
    const neighbour = rest.groups.find((g) => g.ids.includes(order[first]));
    const at = neighbour ? order.indexOf(neighbour.ids[0]) : first;
    order.splice(at, 0, ...group.ids);
    return canonical({ ...rest, order, groups: [...rest.groups, group] });
}

export function newGroup(ids: string[], name = ""): Group {
    return { ids, name, colour: "", pin: "", hidden: false, outline: true };
}

export function groupByProfile(
    draft: Arrangement,
    selected: string[],
    profileName: (id: string) => string,
) {
    const ids = draft.order.filter(
        (id) => !selected.length || selected.includes(id),
    );
    const profiles = new Map<string, string[]>();
    ids.forEach((id) => {
        const name = profileName(id);
        profiles.set(name, [...(profiles.get(name) ?? []), id]);
    });
    // A matching group keeps its position and settings. Check the full
    // profile too, since long names can share a truncated group label.
    const retained: Group[] = [];
    const replaced: Group[] = [];
    let extended = false;
    for (const group of draft.groups) {
        const name = profileName(group.ids[0]);
        const additions = profiles.get(name);
        if (
            !group.casualties &&
            additions &&
            group.name === name.slice(0, 60) &&
            group.ids.every((id) => profileName(id) === name)
        ) {
            const members = [...new Set([...group.ids, ...additions])];
            extended ||= members.length !== group.ids.length;
            retained.push({ ...group, ids: members });
            profiles.delete(name);
        } else if (group.ids.some((id) => ids.includes(id))) {
            replaced.push(group);
        } else {
            retained.push(group);
        }
    }
    if (!extended && !profiles.size && !replaced.length)
        return { next: draft, replaced };
    let next = canonical({ ...draft, groups: retained });
    for (const [name, members] of profiles) {
        next = combine(next, newGroup(members, name.slice(0, 60)));
    }
    return { next, replaced };
}

export type Sort = "default" | "profile" | "rating" | "name";
export function compareCards(kind: Sort, members: Member[], normal: string[]) {
    const cards = new Map(members.map(({ card }) => [card.stored.id, card]));
    return (a: string, b: string) => {
        const first = cards.get(a)!,
            second = cards.get(b)!;
        const byName = first.name.localeCompare(second.name);
        switch (kind) {
            case "default":
                return normal.indexOf(a) - normal.indexOf(b);
            case "name":
                return byName;
            case "profile":
                return (
                    first.profileName.localeCompare(second.profileName) ||
                    byName
                );
            case "rating":
                return second.rating - first.rating || byName;
        }
    };
}

function rank(pin?: Pin) {
    return pin === "top" ? -1 : pin === "bottom" ? 1 : 0;
}

// Sort a group's contents before using its first member to place the group.
export function canonical(
    draft: Arrangement,
    compare: (a: string, b: string) => number = () => 0,
) {
    const byPin = (a: string, b: string) =>
        rank(draft.pins[a]) - rank(draft.pins[b]) || compare(a, b);
    const items = blocks(draft).map((block) => ({
        ...block,
        ids: [...block.ids].sort(byPin),
    }));
    function position(block: (typeof items)[number]) {
        return rank(block.group?.pin ?? draft.pins[block.key]);
    }
    items.sort(
        (a, b) => position(a) - position(b) || compare(a.ids[0], b.ids[0]),
    );
    return {
        ...draft,
        order: items.flatMap((item) => item.ids),
        groups: items.flatMap(({ group, ids }) =>
            group ? [{ ...group, ids }] : [],
        ),
    };
}

export function move<T extends string>(
    order: T[],
    selected: string[],
    before: string,
) {
    const moving = new Set(selected);
    const result = order.filter((id) => !moving.has(id));
    const index =
        before === "end"
            ? result.length
            : result.findIndex((id) => id === before);
    if (index < 0) return order;
    result.splice(index, 0, ...order.filter((id) => moving.has(id)));
    return result;
}

export function step<T extends string>(
    order: T[],
    selected: string[],
    down: boolean,
) {
    const result = down ? [...order].reverse() : [...order];
    const moving = new Set(selected);
    for (let i = 1; i < result.length; i++) {
        if (moving.has(result[i]) && !moving.has(result[i - 1])) {
            [result[i - 1], result[i]] = [result[i], result[i - 1]];
        }
    }
    return down ? result.reverse() : result;
}

// Whole groups move as blocks. Arrows on a partial group move its children.
export function nudge(draft: Arrangement, selected: string[], down: boolean) {
    const items = blocks(draft);
    const ordered = step(
        items.map((i) => i.key),
        items
            .filter((i) => i.ids.every((id) => selected.includes(id)))
            .map((i) => i.key),
        down,
    );
    const order = ordered.flatMap((key) =>
        step(items.find((i) => i.key === key)!.ids, selected, down),
    );
    return regroup(draft, order);
}

function regroup(draft: Arrangement, order: string[]) {
    return canonical({
        ...draft,
        order,
        groups: draft.groups.map((g) => ({
            ...g,
            ids: order.filter((id) => g.ids.includes(id)),
        })),
    });
}

export function drop(draft: Arrangement, selected: string[], before: string) {
    // The gap above a heading is outside the group. The gap below
    // it is inside, even when there is just one member.
    const tail = draft.groups.find((g) => groupEnd(g) === before);
    if (tail) {
        const ids = move(tail.ids, selected, "end");
        const start = draft.order.indexOf(tail.ids[0]);
        const order = [...draft.order];
        order.splice(start, ids.length, ...ids);
        return regroup(draft, order);
    }
    const entry = draft.groups.find((g) => groupKey(g) === before);
    const parent =
        entry ??
        draft.groups.find((g) => g.ids.includes(before) && before !== g.ids[0]);
    const order = move(draft.order, selected, entry?.ids[0] ?? before);
    const groups = draft.groups.flatMap((group) => {
        if (group === parent)
            return [
                {
                    ...group,
                    ids: order.filter(
                        (id) => group.ids.includes(id) || selected.includes(id),
                    ),
                },
            ];
        if (!parent && group.ids.every((id) => selected.includes(id)))
            return [group];
        const ids = group.ids.filter((id) => !selected.includes(id));
        return ids.length ? [{ ...group, ids }] : [];
    });
    return regroup({ ...draft, groups }, order);
}

/** A group mask leaves individual choices intact. Revealing one child of a
 * masked group leaves the other cards out of view. */
export function visibility(
    draft: Arrangement,
    chosen: string[],
    hide: boolean,
    child = false,
) {
    const hidden = new Set(draft.hidden);
    const individual = new Set(chosen);
    const groups = draft.groups.map((group) => {
        if (!child && group.ids.every((id) => individual.has(id))) {
            group.ids.forEach((id) => individual.delete(id));
            return { ...group, hidden: hide };
        }
        if (
            !hide &&
            group.hidden &&
            group.ids.some((id) => individual.has(id))
        ) {
            group.ids.forEach((id) => hidden.add(id));
            return { ...group, hidden: false };
        }
        return group;
    });
    for (const id of individual) {
        if (hide) hidden.add(id);
        else hidden.delete(id);
    }
    return { ...draft, groups, hidden: [...hidden] };
}
