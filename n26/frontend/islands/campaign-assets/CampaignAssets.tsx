import { CampaignViewLink } from "./CampaignViewLink";
import { useHoldingDialog } from "../../ui/AssetGang";
import { useEffect, useId, useRef, useState, type MouseEvent } from "react";
import {
    ActionMenu,
    applyCampaignChanges,
    Card,
    Text,
    SplitRow,
    InlineGroup,
    SectionHeading,
    openCampaignRoll,
    useCampaignChanges,
    IncomeTooltip,
    Link,
    SortableTable,
    useCampaignDialogRequests,
    runCampaignDialog,
    type TableView,
} from "../../ui";
import {
    assetGroups,
    GROUPS,
    readView,
    viewHref,
    type CampaignAssetsProps,
} from "./table";

// The success message appears on the next frame. Check the row after
// that layout, without moving someone who has already left the action.
function revealHolding(target: HTMLElement) {
    let frame = requestAnimationFrame(() => {
        frame = requestAnimationFrame(() => {
            if (document.activeElement !== target) return;
            const { left, top, width, height } = target.getBoundingClientRect();
            const hit = document.elementFromPoint?.(
                left + width / 2,
                top + height / 2,
            );
            if (!target.contains(hit ?? null))
                target.scrollIntoView?.({ block: "center", inline: "nearest" });
        });
    });
    return () => cancelAnimationFrame(frame);
}

export function CampaignAssets(
    initial: CampaignAssetsProps & {
        refresh?: () => Promise<void>;
        onOpenDialog?: (href: string) => Promise<void>;
    },
) {
    const [props, setInventory] = useState<CampaignAssetsProps>(initial);
    const returnRow = useRef<{
        id: string;
        neighbour?: string;
        saved: boolean;
    } | null>(null);
    const holding = useHoldingDialog(
        ({ table, changes }) => {
            if (returnRow.current) returnRow.current.saved = true;
            if (changes) {
                if (!applyCampaignChanges(changes))
                    setError("Saved. Reload the campaign to see the changes.");
                return;
            }
            if (
                !table ||
                typeof table !== "object" ||
                !("entries" in table) ||
                !Array.isArray(table.entries)
            ) {
                setError("Saved. Reload the campaign to see the changes.");
                return;
            }
            setInventory(table as CampaignAssetsProps);
            if (initial.refresh)
                void runCampaignDialog(initial.refresh).catch(() =>
                    setError(
                        "Saved. Reload the campaign to refresh gang totals.",
                    ),
                );
        },
        { refresh: initial.refresh },
    );
    const [view, setView] = useState<TableView>({
        sort: props.sort,
        group: props.group,
    });
    const [search, setSearch] = useState(window.location.search);
    const [error, setError] = useState("");
    const [opening, setOpening] = useState(false);
    const openingRef = useRef(false);
    const alive = useRef(true);
    const { pending, requests } = useCampaignDialogRequests();
    const id = useId();
    const section = useRef<HTMLElement>(null);
    useEffect(() => {
        // Loading disables the trigger. Regrouping can replace its entire row.
        if (!returnRow.current || opening || pending || holding.dialog) return;
        const { id, neighbour, saved } = returnRow.current;
        returnRow.current = null;
        const heading =
            document.getElementById(id) ??
            (neighbour ? document.getElementById(neighbour) : null);
        // A handover can remove the player's menu while the holding remains.
        const target =
            heading
                ?.closest("tr")
                ?.querySelector<HTMLButtonElement>("button[aria-haspopup]") ??
            heading?.querySelector("a[href]") ??
            section.current?.querySelector<HTMLElement>(
                "a[href],button:not(:disabled)",
            );
        if (!target) return;
        if (
            document.activeElement !== document.body &&
            document.activeElement !== target
        )
            return;
        target.focus({ preventScroll: saved });
        if (saved) return revealHolding(target);
    }, [opening, pending, holding.dialog, error]);
    useEffect(() => {
        alive.current = true;
        function restore() {
            if (props.href) setView(readView(window.location.search));
            setSearch(window.location.search);
        }
        window.addEventListener("popstate", restore);
        window.addEventListener("n26:location-changed", restore);
        return () => {
            alive.current = false;
            window.removeEventListener("popstate", restore);
            window.removeEventListener("n26:location-changed", restore);
        };
    }, [props.href]);
    const hrefFor = (href: string) => viewHref(href, view, search);
    function change(next: TableView) {
        if (openingRef.current || requests.current.size) return;
        setView(next);
        if (props.href) {
            const state = { ...window.history.state, htmx: false };
            window.history.replaceState(state, "", window.location.href);
            window.history.pushState(
                state,
                "",
                viewHref(window.location.href, next),
            );
            window.dispatchEvent(new Event("n26:location-changed"));
        }
    }
    async function open(
        event: MouseEvent<HTMLTableCellElement>,
        rowId: string,
    ) {
        const link = (event.target as Element).closest<HTMLAnchorElement>(
            "a[href]",
        );
        if (
            !link ||
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey
        )
            return;
        const href = link.getAttribute("href")!;
        const action = props.entries
            .flatMap((entry) => entry.actions)
            .find((action) => action.dialog && hrefFor(action.href) === href);
        if (!action) return;
        event.preventDefault();
        if (openingRef.current || requests.current.size) return;
        const rows = Array.from(
            section.current?.querySelectorAll('th[scope="row"]') ?? [],
        );
        const index = rows.findIndex((el) => el.id === rowId);
        returnRow.current = {
            id: rowId,
            neighbour: (rows[index + 1] ?? rows[index - 1])?.id,
            saved: false,
        };
        event.currentTarget
            .querySelector<HTMLButtonElement>("button[aria-haspopup]")
            ?.focus({ preventScroll: true });
        openingRef.current = true;
        setOpening(true);
        setError("");
        try {
            await runCampaignDialog(() =>
                (initial.onOpenDialog ?? holding.open)(href),
            );
        } catch {
            if (alive.current)
                setError(
                    "The form could not load. Reload the page and try again.",
                );
        } finally {
            openingRef.current = false;
            if (alive.current) setOpening(false);
        }
    }
    useCampaignChanges(({ assets }) => {
        const update = assets.find((table) => table.typeId === props.typeId);
        if (update) {
            setInventory(update as CampaignAssetsProps);
            setError("");
        }
    });
    const header = (
        <SplitRow>
            <div className="min-w-0 flex-1 basis-full wrap-anywhere sm:basis-0">
                <SectionHeading level={3} variant="group">
                    {props.plural}
                </SectionHeading>
                {props.holdingCount && (
                    <Text variant="supporting">{props.holdingCount}</Text>
                )}
                {props.description && (
                    <Text variant="supporting" className="mt-1">
                        {props.description}
                    </Text>
                )}
            </div>
            {(props.rollHref || props.addHref) && (
                <InlineGroup>
                    {props.rollHref && (
                        <CampaignViewLink
                            href={props.rollHref}
                            variant="primary"
                            className="max-w-full"
                            label={"Roll " + props.plural.toLowerCase()}
                            dialog
                            onOpenDialog={openCampaignRoll}
                        />
                    )}
                    {props.addHref && (
                        <CampaignViewLink
                            href={props.addHref}
                            variant="default"
                            className="max-w-full"
                            label={"Add " + props.plural.toLowerCase()}
                        />
                    )}
                </InlineGroup>
            )}
        </SplitRow>
    );
    const columns = [
        { token: "name", label: props.label },
        { token: "income", label: "Income", className: "text-right" },
        { token: "holder", label: "Held by" },
        { token: "boon", label: "Boon", sortable: false },
        {
            token: "actions",
            label: "Actions",
            sortable: false,
            hiddenLabel: true,
            className: "w-0",
        },
    ];
    return (
        <section ref={section} className="min-w-0 wrap-anywhere">
            <Card flush header={header}>
                {holding.dialog}
                <SortableTable
                    mobileCards
                    id={id}
                    label={`${props.plural} inventory`}
                    view={view}
                    columns={columns}
                    groupOptions={GROUPS}
                    groups={assetGroups(props, view)}
                    onViewChange={change}
                    viewHref={(next) =>
                        props.href ? viewHref(props.href, next, search) : "#"
                    }
                    disabled={pending || opening}
                    error={error}
                    empty={`No ${props.plural.toLowerCase()} yet.`}
                    renderRows={(entries, groupId) => (
                        <tbody key={groupId ?? "all"} className="max-md:block">
                            {entries.map((entry) => {
                                const rowId = `${id}-entry-${entry.id}`;
                                const headers = (index: number) =>
                                    [
                                        rowId,
                                        `${id}-col-${index === 4 ? "actions" : index}`,
                                        groupId,
                                    ]
                                        .filter(Boolean)
                                        .join(" ");
                                return (
                                    <tr
                                        key={entry.id}
                                        className="max-md:grid max-md:grid-cols-[minmax(0,1fr)_auto_auto] max-md:items-center max-md:py-2 max-md:hover:bg-transparent! max-md:[&>td]:py-1! max-md:[&>th]:py-1!"
                                    >
                                        <th
                                            id={rowId}
                                            scope="row"
                                            headers={[`${id}-col-0`, groupId]
                                                .filter(Boolean)
                                                .join(" ")}
                                            className="min-w-32 max-w-48 whitespace-normal! [overflow-wrap:anywhere] max-md:min-w-0 max-md:max-w-none max-md:pr-1!"
                                        >
                                            <Link
                                                href={hrefFor(entry.href)}
                                                tone="current"
                                                className="font-semibold text-ink-900 dark:text-ink-100"
                                            >
                                                {entry.name}
                                            </Link>
                                            {entry.assetName && (
                                                <span className="block text-xs font-normal text-muted">
                                                    {entry.assetName}
                                                </span>
                                            )}
                                        </th>
                                        <td
                                            headers={headers(1)}
                                            className="text-right tabular-nums whitespace-nowrap max-md:px-1!"
                                        >
                                            <IncomeTooltip {...entry.income} />
                                        </td>
                                        <td
                                            headers={headers(2)}
                                            className={`w-1/3 min-w-40 max-w-64 [overflow-wrap:anywhere] max-md:col-span-full max-md:w-auto max-md:max-w-none ${!entry.held && view.group ? "max-md:hidden" : ""}`}
                                        >
                                            {entry.held ? (
                                                <Link href={entry.holderHref}>
                                                    {entry.holder}
                                                </Link>
                                            ) : (
                                                <Text as="span" variant="muted">
                                                    Unclaimed
                                                </Text>
                                            )}
                                        </td>
                                        <td
                                            headers={headers(3)}
                                            className={`min-w-32 max-w-64 break-words text-sm [overflow-wrap:anywhere] max-md:col-span-full max-md:max-w-none ${entry.boon ? "" : "max-md:hidden"}`}
                                        >
                                            {entry.boon && (
                                                <Text
                                                    as="span"
                                                    variant="muted"
                                                    className="md:hidden"
                                                >
                                                    Boon ·{" "}
                                                </Text>
                                            )}
                                            {entry.boon || "—"}
                                        </td>
                                        <td
                                            headers={headers(4)}
                                            className="w-12 text-right max-md:col-start-3 max-md:row-start-1 max-md:w-auto max-md:pl-1!"
                                            onClick={(event) =>
                                                void open(event, rowId)
                                            }
                                        >
                                            {entry.actions.length > 0 && (
                                                <fieldset
                                                    disabled={
                                                        pending || opening
                                                    }
                                                    className="contents"
                                                >
                                                    <ActionMenu
                                                        label={`Actions for ${entry.name}`}
                                                        variant="ghost"
                                                        align="end"
                                                        items={entry.actions.map(
                                                            (action) => ({
                                                                ...action,
                                                                href: hrefFor(
                                                                    action.href,
                                                                ),
                                                            }),
                                                        )}
                                                    />
                                                </fieldset>
                                            )}
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    )}
                />
            </Card>
        </section>
    );
}
