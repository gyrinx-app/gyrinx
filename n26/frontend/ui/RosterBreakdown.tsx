import { useEffect, useId, useRef, useState } from "react";
import cotton from "../generated/cotton.json";
import { buttonClasses } from "./Button";
import { useAnchoredPlacement, useDismiss } from "./anchoredPanel";
import { Glyph } from "./glyph";
import { Tabs } from "./Tabs";
import { Tooltip } from "./Tooltip";

export type RosterSummaryData = {
    count: number;
    rating: number;
    groups: Array<{ profile: string; category: string; count: number }>;
    models: Array<{ name: string; rating: number }>;
};

const recipe = cotton.gangFigures;

function RosterTable({
    caption,
    columns,
    rows,
    total,
}: {
    caption: string;
    columns: string[];
    rows: Array<Array<string | number>>;
    total: string | number;
}) {
    const columnClasses =
        columns.length === 3
            ? [recipe.name, recipe.category, recipe.number]
            : [recipe.name, recipe.number];
    return (
        <table className={recipe.table}>
            <caption className="sr-only">{caption}</caption>
            <thead className="sr-only">
                <tr>
                    {columns.map((name) => (
                        <th key={name} scope="col">
                            {name}
                        </th>
                    ))}
                </tr>
            </thead>
            <tbody>
                {rows.map((row, index) => (
                    <tr key={index}>
                        {row.map((cell, column) => (
                            <td key={column} className={columnClasses[column]}>
                                {cell}
                            </td>
                        ))}
                    </tr>
                ))}
            </tbody>
            <tfoot>
                <tr className={recipe.totalRow}>
                    <td
                        className={recipe.totalLabel}
                        colSpan={columns.length - 1}
                    >
                        Total
                    </td>
                    <td className={recipe.totalNumber}>{total}</td>
                </tr>
            </tfoot>
        </table>
    );
}

function focusSelectedTab(panel: HTMLDivElement | null) {
    panel
        ?.querySelector<HTMLButtonElement>('[role="tab"][aria-selected="true"]')
        ?.focus();
}

export function RosterBreakdown({ roster }: { roster: RosterSummaryData }) {
    const id = useId();
    const root = useRef<HTMLDivElement>(null);
    const trigger = useRef<HTMLButtonElement>(null);
    const panel = useRef<HTMLDivElement>(null);
    const focusRequested = useRef(false);
    const [open, setOpen] = useState(false);
    const [tab, setTab] = useState("profiles");
    useDismiss(root, trigger, open, () => setOpen(false));
    const style = useAnchoredPlacement({
        open,
        trigger,
        panel,
        width: "content",
        minWidth: "18rem",
        gap: 4,
        clampHeight: true,
    });
    useEffect(() => {
        if (open && focusRequested.current) {
            focusSelectedTab(panel.current);
            focusRequested.current = false;
        }
    }, [open]);

    const label = `Roster breakdown: ${roster.count} ${roster.count === 1 ? "model" : "models"} in the gang`;
    return (
        <div ref={root} className="shrink-0">
            <Tooltip label="Models in the gang">
                <button
                    ref={trigger}
                    type="button"
                    className={`${buttonClasses({ size: "sm" })} h-12 min-w-11 !px-1`}
                    aria-label={label}
                    aria-haspopup="dialog"
                    aria-expanded={open}
                    aria-controls={open ? id : undefined}
                    onKeyDown={(event) => {
                        if (event.altKey || event.ctrlKey || event.metaKey)
                            return;
                        if (
                            event.key === "ArrowDown" ||
                            event.key === "ArrowUp"
                        ) {
                            event.preventDefault();
                            if (open) focusSelectedTab(panel.current);
                            else {
                                focusRequested.current = true;
                                setOpen(true);
                            }
                        }
                    }}
                    onClick={(event) => {
                        focusRequested.current = !open && event.detail === 0;
                        setOpen(!open);
                    }}
                >
                    <span className={recipe.rosterGrid}>
                        <Glyph
                            name="users"
                            className="size-4"
                            strokeWidth={1.8}
                        />
                        <span className={recipe.rosterCount}>
                            {roster.count}
                        </span>
                        <Glyph
                            name="chevron-down"
                            className="size-3"
                            strokeWidth={2.5}
                        />
                    </span>
                </button>
            </Tooltip>
            {open && (
                <div
                    ref={panel}
                    id={id}
                    role="dialog"
                    aria-label="Roster breakdown"
                    className={`${cotton.actionMenu.panel} fixed`}
                    style={style}
                >
                    <div className={recipe.rosterBody}>
                        <Tabs
                            label="Roster breakdown"
                            size="sm"
                            value={tab}
                            onChange={setTab}
                            tabs={[
                                {
                                    id: "profiles",
                                    label: "Profiles",
                                    content: (
                                        <RosterTable
                                            caption="Models by profile"
                                            columns={[
                                                "Profile",
                                                "Rank",
                                                "Models",
                                            ]}
                                            rows={roster.groups.map((group) => [
                                                group.profile,
                                                group.category,
                                                group.count,
                                            ])}
                                            total={roster.count}
                                        />
                                    ),
                                },
                                {
                                    id: "ratings",
                                    label: "Ratings",
                                    content: (
                                        <RosterTable
                                            caption="Model ratings"
                                            columns={["Model", "Rating"]}
                                            rows={roster.models.map((model) => [
                                                model.name,
                                                `${model.rating}¢`,
                                            ])}
                                            total={`${roster.rating}¢`}
                                        />
                                    ),
                                },
                            ]}
                        />
                    </div>
                </div>
            )}
        </div>
    );
}
