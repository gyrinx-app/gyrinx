import { CardRow, type View } from "./RosterView";
import { useRef, type ReactNode } from "react";
import {
    Button,
    ColorSwatch,
    Icon,
    SectionHeading,
    SheetMember,
    Text,
} from "../../ui";
import { groupStyle, type Group } from "./cardLayout";
import type { Actions } from "./useSheet";
import type { Member, Sheet } from "./sheet";

export function runs(sheet: Sheet, showGroups = true) {
    const hidden = new Set(sheet.layout?.masked);
    const groups = new Map(
        sheet.layout?.groups?.flatMap((group) =>
            group.ids.map((id) => [id, group] as const),
        ),
    );
    // The sheet supplies active, dead and departed cards separately. An attachment
    // follows its owner across that boundary without changing its own status.
    const attached = new Map<string, Member[]>();
    const owners: Member[] = [];
    for (const member of sheet.members) {
        const id = member.card.stored.id;
        if (hidden.has(id)) continue;
        const root = sheet.layout?.roots[id] ?? id;
        if (root === id) owners.push(member);
        else {
            const children = attached.get(root) ?? [];
            children.push(member);
            attached.set(root, children);
        }
    }
    const rows: {
        group?: Group;
        section: "dead" | "left" | undefined;
        members: Member[];
    }[] = [];
    for (const member of owners) {
        const { id, status } = member.card.stored;
        const group = showGroups ? groups.get(id) : undefined;
        const members = [member, ...(attached.get(id) ?? [])];
        const section =
            status === "dead" || status === "left" ? status : undefined;
        const last = rows.at(-1);
        if (!last || group !== last.group || section !== last.section)
            rows.push({ group, section, members });
        else last.members.push(...members);
    }
    return rows;
}

export function Roster({
    sheet,
    actions,
    blocked,
    panels,
    empty,
    view,
}: {
    sheet: Sheet;
    actions: Actions;
    blocked: boolean;
    panels: Record<string, "lore" | "notes">;
    empty: ReactNode;
    view: View;
}) {
    const tabs = useRef<Record<string, "card" | "lore" | "notes">>({
        ...panels,
    });
    const rows = runs(sheet, view.showGroups);
    function render(member: Member) {
        const id = member.card.stored.id;
        return (
            <SheetMember
                key={id}
                member={member}
                linkHeader
                csrfToken={sheet.csrfToken}
                initialPanel={tabs.current[id]}
                onPanelChange={(value) => {
                    tabs.current[id] = value;
                }}
                openStatus={actions.openStatus}
                pending={actions.pending}
                frozen={blocked}
            />
        );
    }
    function label(group?: Group) {
        if (!group) return null;
        const swatch =
            group.colour && (!group.outline || view.layout === "row") ? (
                <ColorSwatch color={`var(--color-${group.colour}-500)`} />
            ) : null;
        return sheet.layout?.href ? (
            <Button
                variant="ghost"
                compact
                size="sm"
                className="max-w-full wrap-anywhere whitespace-normal!"
                aria-label={"Edit " + group.name}
                onClick={() => actions.decide("cards", group.ids[0])}
            >
                {swatch}
                {group.name} <Icon name="pencil" className="size-3 shrink-0" />
            </Button>
        ) : (
            <SectionHeading level={2} variant="strong">
                {swatch}
                {group.name}
            </SectionHeading>
        );
    }
    const single =
        view.layout === "row" ||
        (view.layout === "groups" && !rows.some((r) => r.group));
    const living = rows.filter((r) => !r.section);
    const labels = living.flatMap((row) => row.members.map(() => row.group));
    const divider = (section: "dead" | "left") => (
        <Text
            as="div"
            variant="caption"
            key={section}
            className="col-span-full flex items-center gap-3 py-2"
        >
            <span className="h-px flex-1 bg-box-border" aria-hidden="true" />
            <SectionHeading level={2} variant="strong">
                {section === "dead" ? "Dead/Destroyed" : "Left gang"}
            </SectionHeading>
            <span className="h-px flex-1 bg-box-border" aria-hidden="true" />
        </Text>
    );
    return (
        <section
            id="roster"
            data-single-card={
                (rows.length === 1 && rows[0].members.length === 1) || undefined
            }
            tabIndex={-1}
            aria-label="Roster"
            className="n26-roster-grid"
        >
            {single && living.length > 0 && (
                <CardRow
                    label="Active roster"
                    cards={living.flatMap((row) => row.members.map(render))}
                    heading={(index) => label(labels[index])}
                />
            )}
            {rows.flatMap(({ group, section, members }) => {
                const cards = members.map(render);
                if (section)
                    return view.layout === "grid"
                        ? [divider(section), ...cards]
                        : [
                              divider(section),
                              <CardRow
                                  key={section + "-cards"}
                                  label={
                                      section === "dead"
                                          ? "Dead or destroyed"
                                          : "Left gang"
                                  }
                                  cards={cards}
                              />,
                          ];
                if (single) return [];
                if (view.layout === "groups")
                    return [
                        <section
                            key={
                                group
                                    ? "group-" + group.ids[0]
                                    : members[0].card.stored.id
                            }
                            className={`col-span-full min-w-0 ${group?.outline ? "border-2 px-2 pt-1 pb-2" : ""}`}
                            style={
                                group?.outline ? groupStyle(group) : undefined
                            }
                        >
                            <CardRow
                                cards={cards}
                                label={group?.name ?? "Ungrouped cards"}
                                heading={() => label(group)}
                            />
                        </section>,
                    ];
                if (!group) return cards;
                return [
                    <section
                        key={"group-" + group.ids[0]}
                        aria-label={group.name}
                        className={`col-span-full min-w-0 ${group.outline ? "border-2 px-2 pt-1 pb-2" : ""}`}
                        style={group.outline ? groupStyle(group) : undefined}
                    >
                        <div className="mb-1 flex min-w-0 items-center">
                            {label(group)}
                        </div>
                        <div className="n26-roster-grid">{cards}</div>
                    </section>,
                ];
            })}
            {!rows.length &&
                (sheet.members.length ? (
                    <Text as="p" variant="supporting">
                        All cards are hidden.
                    </Text>
                ) : (
                    empty
                ))}
        </section>
    );
}
