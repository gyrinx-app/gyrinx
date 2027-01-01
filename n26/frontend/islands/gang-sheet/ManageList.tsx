import type { Queue } from "./CardDepartures";
import { useState } from "react";
import {
    BulkSelection,
    Button,
    ButtonGroup,
    Checkbox,
    ColorSwatch,
    Icon,
    MenuAction,
    MenuButton,
    MenuSeparator,
    SectionHeading,
    Stack,
    Text,
} from "../../ui";
import {
    ReorderDropLine,
    ReorderItem,
    ReorderScope,
    ReorderRowTarget,
} from "../../ui/reorder";
import {
    blocks,
    canonical,
    compareCards,
    drop,
    groupByProfile,
    groupKey,
    groupEnd,
    move,
    newGroup,
    nudge,
    panelLabels,
    panels,
    step,
    type Panel,
    visibility,
    ungroup,
    type Arrangement,
    type Group,
    type Pin,
    type Sort,
} from "./cardLayout";
import type { Layout, Sheet } from "./sheet";

function Arrows({
    up,
    down,
    label = "Move",
}: {
    up?: () => void;
    down?: () => void;
    label?: string;
}) {
    return (
        <ButtonGroup>
            <Button
                size="sm"
                compact
                aria-label={label + " up"}
                title={label + " up"}
                disabled={!up}
                onClick={up}
            >
                <span className="n26-icon-only">
                    <Icon name="arrow-up" />
                </span>
            </Button>
            <Button
                size="sm"
                compact
                aria-label={label + " down"}
                title={label + " down"}
                disabled={!down}
                onClick={down}
            >
                <span className="n26-icon-only">
                    <Icon name="arrow-down" />
                </span>
            </Button>
        </ButtonGroup>
    );
}

function Visibility({
    hidden,
    label,
    toggle,
}: {
    hidden: boolean;
    label: string;
    toggle: () => void;
}) {
    const action = (hidden ? "Show " : "Hide ") + label;
    return (
        <Button
            size="sm"
            variant="ghost"
            compact
            title={action}
            aria-label={action}
            onClick={toggle}
        >
            <Icon
                name={hidden ? "eye-off" : "eye"}
                tone={hidden ? "current" : "muted"}
            />
        </Button>
    );
}

type Props = {
    queue: Queue;
    stage: (ids: string[], kind?: "refund" | "delete") => void;
    sheet: Sheet;
    layout: Layout;
    draft: Arrangement;
    disabled: boolean;
    change: (value: Arrangement) => void;
    edit: (group: Group) => void;
    regroup: (step: {
        groups: Group[];
        partial: boolean;
        next: Arrangement;
    }) => void;
};

function ProfileAction({
    draft,
    chosen,
    profileName,
    apply,
}: {
    draft: Arrangement;
    chosen: string[];
    profileName: (id: string) => string;
    apply: (plan: ReturnType<typeof groupByProfile>) => void;
}) {
    const plan = groupByProfile(draft, chosen, profileName);
    return (
        <MenuAction disabled={plan.next === draft} onClick={() => apply(plan)}>
            Group by profile
        </MenuAction>
    );
}

const sortLabels: Record<Sort, string> = {
    default: "Default order",
    profile: "Sort by profile",
    name: "Sort by name",
    rating: "Sort by rating",
};

function SortActions({
    draft,
    sheet,
    layout,
    change,
}: Pick<Props, "draft" | "sheet" | "layout" | "change">) {
    return (Object.keys(sortLabels) as Sort[]).map((kind) => {
        const sorted = canonical(
            draft,
            compareCards(kind, sheet.members, layout.default),
        );
        return (
            <MenuAction
                key={kind}
                disabled={sorted.order.every((id, i) => id === draft.order[i])}
                onClick={() => change(sorted)}
            >
                {sortLabels[kind]}
            </MenuAction>
        );
    });
}

export function ManageList({
    queue,
    stage,
    sheet,
    layout,
    draft,
    change,
    disabled,
    edit,
    regroup,
}: Props) {
    const [selected, select] = useState<string[]>([]);

    const { order, groups, hidden, pins } = draft;
    const cards = new Map(
        sheet.members.map(({ card }) => [card.stored.id, card]),
    );
    const items = blocks(draft);
    const all = (ids: string[]) => ids.every((id) => selected.includes(id));
    const chosen = order.filter((id) => selected.includes(id));
    const canRemove =
        chosen.length > 0 &&
        layout.previewHref &&
        chosen.every(
            (id) =>
                cards.get(id)?.stored.status !== "dead" &&
                !layout.protected?.includes(id),
        );
    const affected = groups.filter((g) =>
        g.ids.some((id) => selected.includes(id)),
    );
    const touched = selected.length ? affected : groups;
    // A fully selected group takes a single pin and visibility setting.
    const selection = items.flatMap(({ group, ids }) => {
        if (group && all(ids))
            return [{ pin: group.pin, hidden: group.hidden }];
        return ids
            .filter((id) => selected.includes(id))
            .map((id) => ({
                pin: pins[id] ?? "",
                hidden: !!group?.hidden || hidden.includes(id),
            }));
    });
    const up = nudge(draft, selected, false);
    const down = nudge(draft, selected, true);
    function toggle(ids: string[]) {
        select(
            all(ids)
                ? selected.filter((id) => !ids.includes(id))
                : [...new Set([...selected, ...ids])],
        );
    }
    function pin(value: Pin) {
        const next = { ...pins };
        for (const { ids, group } of items) {
            if (group && all(ids)) continue;
            for (const id of ids.filter((id) => selected.includes(id))) {
                if (value) next[id] = value;
                else delete next[id];
            }
        }
        change(
            canonical({
                ...draft,
                pins: next,
                groups: groups.map((g) =>
                    all(g.ids) ? { ...g, pin: value } : g,
                ),
            }),
        );
    }
    function profileName(id: string) {
        const card = cards.get(id)!;
        // Cards omit the profile label when it matches the model name.
        return card.profileName || card.name;
    }
    function byProfile({ next, replaced }: ReturnType<typeof groupByProfile>) {
        if (replaced.length)
            regroup({
                groups: replaced,
                partial: !!chosen.length && replaced.some((g) => !all(g.ids)),
                next,
            });
        else {
            change(next);
            select([]);
        }
    }
    function outline(value: boolean) {
        change({
            ...draft,
            groups: groups.map((g) =>
                touched.includes(g) ? { ...g, outline: value } : g,
            ),
        });
    }
    function moving(key: string) {
        const ids = groups.find((g) => groupKey(g) === key)?.ids ?? [key];
        return all(ids) ? chosen : ids;
    }
    const rows = items.flatMap(({ key, group, ids }) => [
        ...(group
            ? [
                  {
                      id: key,
                      name: group.name,
                      ids,
                      group,
                      parent: undefined,
                      boundary: ids[0],
                  },
              ]
            : []),
        ...ids.map((id, index) => ({
            id,
            name: cards.get(id)!.name,
            ids: [id],
            group: undefined,
            parent: group,
            boundary: group && index === 0 ? key : id,
        })),
    ]);
    // The heading and its first fighter share a position in the saved
    // order, but dropping above and below the heading has different effects.
    const membership = new Map(
        rows.map((row) => [row.id, row.group ?? row.parent]),
    );
    const targets = [
        ...rows.flatMap(({ id, name, parent, boundary }) => [
            {
                id: boundary,
                label:
                    parent && boundary !== id
                        ? "Into " + parent.name
                        : "Before " + name,
            },
            ...(parent && id === parent.ids.at(-1)
                ? [{ id: groupEnd(parent), label: "Last in " + parent.name }]
                : []),
        ]),
        { id: "end", label: "Last" },
        ...rows.map(({ id, name }) => ({
            id: "row-" + id,
            label: "Group with " + name,
            pointer: membership.get(id) ? ("drop" as const) : ("hold" as const),
        })),
    ];
    const sources = rows.map(({ id, name, boundary }, index) => {
        const movingIds = moving(id);
        const selectedIds = new Set(movingIds);
        const own = membership.get(id);
        const allDead = movingIds.every(
            (key) => cards.get(key)?.stored.status === "dead",
        );
        const inside =
            own && movingIds.every((key) => membership.get(key) === own);
        const after = order[order.indexOf(movingIds[0]) + 1] ?? "end";
        // Crossing either edge can change membership without changing the flat order.
        const outside =
            inside && movingIds.length < own.ids.length
                ? [
                      own.ids[0],
                      order[order.indexOf(own.ids.at(-1)!) + 1] ?? "end",
                  ]
                : [];
        // Dropping on a sibling moves to its position. The gaps either
        // side of a group remain available for moving outside the group.
        const pointerTargets: Record<string, string> = {};
        rows.forEach((row, position) => {
            if (row.group || selectedIds.has(row.id)) return;
            if (row.parent && (!inside || row.parent !== own)) return;
            const next =
                row.parent && row.id === row.parent.ids.at(-1)
                    ? groupEnd(row.parent)
                    : (rows[position + 1]?.boundary ?? "end");
            pointerTargets["row-" + row.id] =
                position < index ? row.boundary : next;
        });
        return {
            id,
            label: name,
            origin: boundary,
            pointerTargets,
            targets: targets
                .filter((t) => {
                    if (t.id.startsWith("tail-"))
                        return (
                            inside &&
                            t.id === groupEnd(own) &&
                            !selectedIds.has(own.ids.at(-1)!)
                        );
                    const row = "pointer" in t ? t.id.slice(4) : t.id;
                    if (!("pointer" in t) && outside.includes(row)) return true;
                    if (selectedIds.has(row)) return false;
                    const parent = membership.get(row);
                    if (
                        parent?.casualties &&
                        !allDead &&
                        ("pointer" in t || row !== parent.ids[0])
                    )
                        return false;
                    if (parent && row === groupKey(parent))
                        return !selectedIds.has(parent.ids[0]);
                    return (
                        "pointer" in t || movingIds.length > 1 || row !== after
                    );
                })
                .map((t) => t.id),
        };
    });
    function relocate(itemId: string, targetId: string) {
        const ids = moving(itemId);
        if (!targetId.startsWith("row-")) {
            change(drop(draft, ids, targetId));
            return;
        }
        const target = targetId.slice(4);
        const existing = membership.get(target);
        if (existing) {
            change(drop(draft, ids, groupKey(existing)));
            return;
        }
        edit(newGroup(order.filter((id) => ids.includes(id) || id === target)));
    }
    return (
        <Stack as="fieldset" spacing="compact" disabled={disabled}>
            <div className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-2 bg-surface py-1 dark:bg-ink-900">
                <BulkSelection
                    compact
                    label="Select all models"
                    selected={chosen.length}
                    total={order.length}
                    onAll={() => select(order)}
                    onNone={() => select([])}
                />
                <div className="flex flex-wrap items-center gap-1">
                    <Arrows
                        up={
                            up.order.join() !== order.join()
                                ? () => change(up)
                                : undefined
                        }
                        down={
                            down.order.join() !== order.join()
                                ? () => change(down)
                                : undefined
                        }
                    />
                    <Button
                        size="sm"
                        compact
                        disabled={chosen.length < 2}
                        onClick={() => edit(newGroup(chosen))}
                    >
                        Group
                    </Button>
                    <MenuButton
                        compactItems
                        label="More card actions"
                        title="More card actions"
                        size="sm"
                        compact
                        trigger={
                            <span className="n26-icon-only">
                                <Icon name="ellipsis" />
                            </span>
                        }
                    >
                        {chosen.length > 0 && (
                            <>
                                {affected.length > 0 && (
                                    <MenuAction
                                        onClick={() =>
                                            change(
                                                canonical(
                                                    ungroup(draft, chosen),
                                                ),
                                            )
                                        }
                                    >
                                        Ungroup
                                    </MenuAction>
                                )}
                                <MenuAction
                                    disabled={selection.every(
                                        (target) => target.pin === "top",
                                    )}
                                    onClick={() => pin("top")}
                                >
                                    Pin to top
                                </MenuAction>
                                <MenuAction
                                    disabled={selection.every(
                                        (target) => target.pin === "bottom",
                                    )}
                                    onClick={() => pin("bottom")}
                                >
                                    Pin to bottom
                                </MenuAction>
                                <MenuAction
                                    disabled={selection.every(
                                        (target) => target.pin === "",
                                    )}
                                    onClick={() => pin("")}
                                >
                                    Unpin
                                </MenuAction>
                                <MenuAction
                                    disabled={selection.every(
                                        (target) => target.hidden,
                                    )}
                                    onClick={() =>
                                        change(visibility(draft, chosen, true))
                                    }
                                >
                                    Hide selected
                                </MenuAction>
                                <MenuAction
                                    disabled={selection.every(
                                        (target) => !target.hidden,
                                    )}
                                    onClick={() =>
                                        change(visibility(draft, chosen, false))
                                    }
                                >
                                    Show selected
                                </MenuAction>
                                <MenuSeparator />
                            </>
                        )}
                        <ProfileAction
                            draft={draft}
                            chosen={chosen}
                            profileName={profileName}
                            apply={byProfile}
                        />
                        {touched.some((g) => !g.outline) && (
                            <MenuAction onClick={() => outline(true)}>
                                Show outlines
                            </MenuAction>
                        )}
                        {touched.some((g) => g.outline) && (
                            <MenuAction onClick={() => outline(false)}>
                                Hide outlines
                            </MenuAction>
                        )}
                        <MenuSeparator />
                        <SortActions
                            draft={draft}
                            sheet={sheet}
                            layout={layout}
                            change={change}
                        />
                        {canRemove && (
                            <>
                                <MenuSeparator />
                                {chosen.every((id) =>
                                    layout.refundable?.includes(id),
                                ) && (
                                    <MenuAction
                                        disabled={chosen.every(
                                            (id) => queue[id] === "refund",
                                        )}
                                        onClick={() => {
                                            stage(chosen, "refund");
                                            select([]);
                                        }}
                                    >
                                        Refund selected
                                    </MenuAction>
                                )}
                                <MenuAction
                                    tone="danger"
                                    disabled={chosen.every(
                                        (id) => queue[id] === "delete",
                                    )}
                                    onClick={() => {
                                        stage(chosen, "delete");
                                        select([]);
                                    }}
                                >
                                    Delete selected
                                </MenuAction>
                            </>
                        )}
                    </MenuButton>
                </div>
            </div>
            <ReorderScope
                sources={sources}
                targets={targets}
                disabled={disabled}
                onMove={({ itemId, targetId }) => relocate(itemId, targetId)}
            >
                <div>
                    {rows.map((row, index) => {
                        const { id, name, ids, group, parent, boundary } = row;
                        const card = cards.get(id);
                        const checked = all(ids);
                        const masked = group?.hidden ?? hidden.includes(id);
                        const pin = group?.pin ?? pins[id];
                        return (
                            <ReorderItem roomy key={id} id={id}>
                                {({ ref, handle }) => (
                                    <div
                                        className={`${group ? "bg-ink-950/5 dark:bg-ink-50/5" : ""} ${parent ? "pl-4" : ""} ${group && index > 0 ? "mt-1" : ""}`}
                                    >
                                        <ReorderDropLine
                                            id={boundary}
                                            align={
                                                index === 0 ? "start" : "center"
                                            }
                                        />
                                        <div
                                            ref={ref}
                                            className="relative flex items-center gap-2 pl-1"
                                        >
                                            {handle}
                                            <Checkbox
                                                id={"model-check-" + id}
                                                aria-label={name}
                                                checked={checked}
                                                onChange={() => toggle(ids)}
                                                ref={(node) => {
                                                    if (node)
                                                        node.indeterminate =
                                                            !!group &&
                                                            !checked &&
                                                            ids.some((key) =>
                                                                selected.includes(
                                                                    key,
                                                                ),
                                                            );
                                                }}
                                            />
                                            {group ? (
                                                <div className="min-w-0 flex-1 py-1">
                                                    <Button
                                                        variant="ghost"
                                                        compact
                                                        size="sm"
                                                        className="max-w-full"
                                                        aria-label={
                                                            "Edit " + name
                                                        }
                                                        onClick={() =>
                                                            edit(group)
                                                        }
                                                    >
                                                        {group.colour && (
                                                            <ColorSwatch
                                                                color={`var(--color-${group.colour}-500)`}
                                                            />
                                                        )}
                                                        <span className="truncate">
                                                            {name}
                                                        </span>{" "}
                                                        <Icon
                                                            name="pencil"
                                                            className="size-3 shrink-0"
                                                        />
                                                    </Button>
                                                </div>
                                            ) : (
                                                <label
                                                    className={`flex min-w-0 flex-1 cursor-pointer flex-wrap items-baseline justify-between gap-x-2 py-2 ${masked || parent?.hidden ? "opacity-60" : ""}`}
                                                    htmlFor={
                                                        "model-check-" + id
                                                    }
                                                >
                                                    <Text
                                                        as="span"
                                                        variant="small"
                                                        className="min-w-0 wrap-anywhere"
                                                    >
                                                        {name}
                                                        {card?.stored.status ===
                                                            "dead" &&
                                                            ` · ${card.stored.statusLabel}`}
                                                    </Text>
                                                    <Text
                                                        as="span"
                                                        variant="caption"
                                                    >
                                                        {queue[id]
                                                            ? queue[id] ===
                                                              "refund"
                                                                ? "Refund"
                                                                : "Delete"
                                                            : card?.profileName}
                                                    </Text>
                                                </label>
                                            )}
                                            {pin && (
                                                <Icon
                                                    name="pin"
                                                    label={"Pinned to " + pin}
                                                    className={
                                                        pin === "bottom"
                                                            ? "size-3 rotate-180"
                                                            : "size-3"
                                                    }
                                                />
                                            )}
                                            {queue[id] ? (
                                                <Button
                                                    size="xs"
                                                    variant="subtle"
                                                    aria-label={"Undo " + name}
                                                    onClick={() => stage([id])}
                                                >
                                                    Undo
                                                </Button>
                                            ) : (
                                                <Visibility
                                                    hidden={
                                                        masked ||
                                                        !!parent?.hidden
                                                    }
                                                    label={name}
                                                    toggle={() =>
                                                        change(
                                                            visibility(
                                                                draft,
                                                                ids,
                                                                !(
                                                                    masked ||
                                                                    parent?.hidden
                                                                ),
                                                                !group,
                                                            ),
                                                        )
                                                    }
                                                />
                                            )}
                                            <ReorderRowTarget
                                                id={"row-" + id}
                                                label={"Group with " + name}
                                            />
                                        </div>
                                        {parent && id === parent.ids.at(-1) && (
                                            <ReorderDropLine
                                                id={groupEnd(parent)}
                                                align="end"
                                            />
                                        )}
                                    </div>
                                )}
                            </ReorderItem>
                        );
                    })}
                    <ReorderDropLine id="end" align="end" />
                </div>
            </ReorderScope>
            <PanelOrder
                sheet={sheet}
                draft={draft}
                disabled={disabled}
                change={change}
            />
        </Stack>
    );
}

function PanelOrder({
    sheet,
    draft,
    disabled,
    change,
}: Pick<Props, "sheet" | "draft" | "disabled" | "change">) {
    const [selected, select] = useState<Panel[]>([]);
    const visible = panels(sheet, draft.panels);
    if (visible.length < 2) return null;

    const targets = [
        ...visible.map((id) => ({ id, label: "Before " + panelLabels[id] })),
        { id: "end", label: "Last panel" },
    ];
    const moving = (id: string) =>
        selected.some((key) => key === id) ? selected : [id];
    const sources = visible.map((id) => ({
        id,
        label: panelLabels[id],
        origin: id,
        targets: targets
            .filter(
                (t) =>
                    !moving(id).includes(t.id) &&
                    move(visible, moving(id), t.id).join() !== visible.join(),
            )
            .map((t) => t.id),
    }));
    const up = step(visible, selected, false);
    const down = step(visible, selected, true);

    function reorder(ordered: Panel[]) {
        // Keep unavailable panels in their saved positions until they return.
        let index = 0;
        change({
            ...draft,
            panels: draft.panels.map((key) =>
                visible.includes(key) ? ordered[index++] : key,
            ),
        });
    }

    return (
        <div>
            <div className="flex items-center justify-between gap-2 pt-2 pb-1">
                <SectionHeading level={3} variant="compact">
                    Gang panels
                </SectionHeading>
                <Arrows
                    label="Move panels"
                    up={
                        up.join() !== visible.join()
                            ? () => reorder(up)
                            : undefined
                    }
                    down={
                        down.join() !== visible.join()
                            ? () => reorder(down)
                            : undefined
                    }
                />
            </div>
            <ReorderScope
                sources={sources}
                targets={targets}
                disabled={disabled}
                onMove={({ itemId, targetId }) =>
                    reorder(move(visible, moving(itemId), targetId))
                }
            >
                {visible.map((id, index) => (
                    <ReorderItem roomy key={id} id={id}>
                        {({ ref, handle, active }) => (
                            <>
                                <ReorderDropLine
                                    id={id}
                                    align={index === 0 ? "start" : "center"}
                                />
                                <div
                                    ref={ref}
                                    className={`flex items-center gap-2 py-1 pl-1 ${active ? "bg-accent/10" : ""}`}
                                >
                                    {handle ?? (
                                        <span
                                            aria-hidden="true"
                                            className="size-7 shrink-0"
                                        />
                                    )}
                                    <Checkbox
                                        id={"panel-check-" + id}
                                        checked={selected.includes(id)}
                                        onChange={(event) =>
                                            select(
                                                event.target.checked
                                                    ? [...selected, id]
                                                    : selected.filter(
                                                          (key) => key !== id,
                                                      ),
                                            )
                                        }
                                    />
                                    <label
                                        htmlFor={"panel-check-" + id}
                                        className="flex-1 cursor-pointer"
                                    >
                                        <Text as="span" variant="small">
                                            {panelLabels[id]}
                                        </Text>
                                    </label>
                                </div>
                            </>
                        )}
                    </ReorderItem>
                ))}
                <ReorderDropLine id="end" align="end" />
            </ReorderScope>
        </div>
    );
}
