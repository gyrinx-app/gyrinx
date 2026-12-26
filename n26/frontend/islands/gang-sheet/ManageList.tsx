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
    type ReorderMove,
} from "../../ui/reorder";
import {
    blocks,
    canonical,
    compareCards,
    drop,
    groupByProfile,
    groupKey,
    move,
    newGroup,
    nudge,
    panelLabels,
    panels,
    visibility,
    ungroup,
    type Arrangement,
    type Group,
    type Pin,
    type Sort,
} from "./cardLayout";
import type { Layout, Sheet } from "./sheet";

function Arrows({ up, down }: { up?: () => void; down?: () => void }) {
    return (
        <ButtonGroup>
            <Button
                size="sm"
                compact
                aria-label="Move up"
                title="Move up"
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
                aria-label="Move down"
                title="Move down"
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
    reset: () => void;
};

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
    reset,
}: Props) {
    const [selected, select] = useState<string[]>([]);

    const { order, groups, hidden, pins } = draft;
    const cards = new Map(
        sheet.members.map(({ card }) => [card.stored.id, card]),
    );
    const items = blocks(draft);
    const all = (ids: string[]) => ids.every((id) => selected.includes(id));
    const chosen = order.filter((id) => selected.includes(id));
    const affected = groups.filter((g) =>
        g.ids.some((id) => selected.includes(id)),
    );
    const touched = selected.length ? affected : groups;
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
    function sort(kind: Sort) {
        change(
            canonical(draft, compareCards(kind, sheet.members, layout.default)),
        );
    }
    function byProfile() {
        const { next, replaced } = groupByProfile(draft, chosen, (id) => {
            const card = cards.get(id)!;
            // Cards omit the profile label when it matches the model name.
            return card.profileName || card.name;
        });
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
        ...rows.map(({ id, name, parent, boundary }) => ({
            id: boundary,
            label:
                parent && boundary !== id
                    ? "Into " + parent.name
                    : "Before " + name,
        })),
        { id: "end", label: "Last" },
        ...rows.map(({ id, name }) => ({
            id: "row-" + id,
            label: "Group with " + name,
            pointer: membership.get(id) ? ("drop" as const) : ("hold" as const),
        })),
    ];
    const sources = rows.map(({ id, name, boundary }) => {
        const movingIds = moving(id);
        const movingGroups = new Set(
            movingIds.map((key) => membership.get(key)),
        );
        const after = order[order.indexOf(movingIds[0]) + 1] ?? "end";
        return {
            id,
            label: name,
            origin: boundary,
            targets: targets
                .filter((t) => {
                    const row = "pointer" in t ? t.id.slice(4) : t.id;
                    const parent = membership.get(row);
                    if (parent && ("pointer" in t || row === groupKey(parent)))
                        return !movingGroups.has(parent);
                    if (movingIds.includes(row)) return false;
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
                                <MenuAction onClick={() => pin("top")}>
                                    Pin to top
                                </MenuAction>
                                <MenuAction onClick={() => pin("bottom")}>
                                    Pin to bottom
                                </MenuAction>
                                <MenuAction onClick={() => pin("")}>
                                    Unpin
                                </MenuAction>
                                <MenuAction
                                    onClick={() =>
                                        change(visibility(draft, chosen, true))
                                    }
                                >
                                    Hide selected
                                </MenuAction>
                                <MenuAction
                                    onClick={() =>
                                        change(visibility(draft, chosen, false))
                                    }
                                >
                                    Show selected
                                </MenuAction>
                                <MenuSeparator />
                            </>
                        )}
                        <MenuAction onClick={byProfile}>
                            Group by profile
                        </MenuAction>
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
                        <MenuAction onClick={() => sort("default")}>
                            Default order
                        </MenuAction>
                        <MenuAction onClick={() => sort("profile")}>
                            Sort by profile
                        </MenuAction>
                        <MenuAction onClick={() => sort("name")}>
                            Sort by name
                        </MenuAction>
                        <MenuAction onClick={() => sort("rating")}>
                            Sort by rating
                        </MenuAction>
                        <MenuSeparator />
                        <MenuAction
                            onClick={() => {
                                reset();
                                select([]);
                            }}
                        >
                            Reset layout
                        </MenuAction>
                        {chosen.length > 0 && layout.previewHref && (
                            <>
                                <MenuSeparator />
                                {chosen.every((id) =>
                                    layout.refundable?.includes(id),
                                ) && (
                                    <MenuAction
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
    const visible = panels(sheet, draft.panels);
    if (visible.length < 2) return null;

    const targets = [
        ...visible.map((id) => ({ id, label: "Before " + panelLabels[id] })),
        { id: "end", label: "Last panel" },
    ];
    const sources = visible.map((id, index) => ({
        id,
        label: panelLabels[id],
        origin: id,
        targets: targets
            .filter(
                (_, position) => position !== index && position !== index + 1,
            )
            .map((target) => target.id),
    }));

    function reorder({ itemId, targetId }: ReorderMove) {
        const ordered = move(visible, [itemId], targetId);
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
            <SectionHeading level={3} variant="compact" className="pt-2 pb-1">
                Gang panels
            </SectionHeading>
            <ReorderScope
                sources={sources}
                targets={targets}
                disabled={disabled}
                onMove={reorder}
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
                                    {handle}
                                    <Text as="span" variant="small">
                                        {panelLabels[id]}
                                    </Text>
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
