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
    ReorderHoldTarget,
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
    step,
    visibility,
    ungroup,
    type Arrangement,
    type Group,
    type Panel,
    type Pin,
    type Sort,
} from "./cardLayout";
import type { Layout, Sheet } from "./sheet";

function Arrows({
    up,
    down,
    label = "",
}: {
    up?: () => void;
    down?: () => void;
    label?: string;
}) {
    const name = label ? " " + label : "";
    return (
        <ButtonGroup>
            <Button
                size="sm"
                compact
                aria-label={"Move" + name + " up"}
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
                aria-label={"Move" + name + " down"}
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
        const next = groupByProfile(draft, chosen, (id) => {
            const card = cards.get(id)!;
            // Cards omit the profile label when it matches the model name.
            return card.profileName || card.name;
        });
        if (touched.length)
            regroup({
                groups: touched,
                partial: !!chosen.length && touched.some((g) => !all(g.ids)),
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
        ...(group ? [{ id: key, name: group.name, ids, group }] : []),
        ...ids.map((id) => ({
            id,
            name: cards.get(id)!.name,
            ids: [id],
            group: undefined,
        })),
    ]);
    const targets = [
        ...order.map((id) => ({ id, label: "Before " + cards.get(id)!.name })),
        { id: "end", label: "Last" },
        ...order.map((id) => ({
            id: "hold-" + id,
            label: "Group with " + cards.get(id)!.name,
            hold: true,
        })),
    ];
    const sources = rows.map(({ id, name, ids }) => {
        const movingIds = moving(id);
        const rest = order.filter((key) => !movingIds.includes(key));
        return {
            id,
            label: name,
            origin: ids[0],
            targets: [
                ...targets
                    .filter(
                        (t) =>
                            !("hold" in t) &&
                            !movingIds.includes(t.id) &&
                            (movingIds.length > 1 ||
                                t.id !==
                                    (order[order.indexOf(movingIds[0]) + 1] ??
                                        "end")),
                    )
                    .map((t) => t.id),
                ...rest.map((key) => "hold-" + key),
            ],
        };
    });
    function relocate(itemId: string, targetId: string) {
        const ids = moving(itemId);
        if (!targetId.startsWith("hold-")) {
            change(drop(draft, ids, targetId));
            return;
        }
        const target = targetId.slice(5);
        const existing = groups.find((g) => g.ids.includes(target));
        const together = order.filter(
            (id) =>
                ids.includes(id) || (existing?.ids ?? [target]).includes(id),
        );
        edit(existing ? { ...existing, ids: together } : newGroup(together));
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
                    {rows.map(({ id, name, ids, group }, index) => {
                        const card = cards.get(id);
                        const parent = groups.find((g) => g.ids.includes(id));
                        const checked = all(ids);
                        const masked = group?.hidden ?? hidden.includes(id);
                        const pin = group?.pin ?? pins[id];
                        const firstChild = parent?.ids[0] === id;
                        return (
                            <ReorderItem roomy key={id} id={id}>
                                {({ ref, handle, active }) => (
                                    <div
                                        className={`${group || parent ? "bg-ink-950/10 dark:bg-black/50" : ""} ${parent ? "pl-4" : ""} ${group && index > 0 ? "mt-1" : ""}`}
                                    >
                                        {!firstChild && (
                                            <ReorderDropLine
                                                id={ids[0]}
                                                align={
                                                    index === 0
                                                        ? "start"
                                                        : "center"
                                                }
                                            />
                                        )}
                                        <div
                                            ref={ref}
                                            className={`relative flex items-center gap-2 pl-1 ${active || checked ? "bg-accent/10" : ""}`}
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
                                                    {sheet.members
                                                        .filter(
                                                            ({
                                                                card: {
                                                                    stored,
                                                                },
                                                            }) =>
                                                                stored.id !==
                                                                    id &&
                                                                layout.roots[
                                                                    stored.id
                                                                ] === id,
                                                        )
                                                        .map(
                                                            ({ card: pet }) => (
                                                                <Text
                                                                    key={
                                                                        pet
                                                                            .stored
                                                                            .id
                                                                    }
                                                                    as="span"
                                                                    variant="caption"
                                                                    className="w-full"
                                                                >
                                                                    + {pet.name}
                                                                </Text>
                                                            ),
                                                        )}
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
                                            {!group && (
                                                <ReorderHoldTarget
                                                    id={"hold-" + id}
                                                    label={"Group with " + name}
                                                />
                                            )}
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

    function shift(id: Panel, down: boolean) {
        return () => reorder(step(visible, [id], down));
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
                onMove={({ itemId, targetId }) =>
                    reorder(move(visible, [itemId], targetId))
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
                                    {handle}
                                    <Text
                                        as="span"
                                        variant="small"
                                        className="flex-1"
                                    >
                                        {panelLabels[id]}
                                    </Text>
                                    <Arrows
                                        label={panelLabels[id]}
                                        up={
                                            index ? shift(id, false) : undefined
                                        }
                                        down={
                                            index + 1 < visible.length
                                                ? shift(id, true)
                                                : undefined
                                        }
                                    />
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
