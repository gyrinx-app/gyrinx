import { useState, type ReactNode } from "react";
import {
    ActionBar,
    ActionMenu,
    Artwork,
    ButtonLink,
    ColorName,
    GangListFigures,
    Link,
    Stack,
    StatusText,
    Text,
    UserLink,
    type BadgeMark,
    type GangListFiguresData,
    type SvgNode,
} from "./index";
import { Pagination, type PaginationData } from "./Pagination";
import {
    RecordTableControls,
    type ListingFilter,
    type RecordTableControlsProps,
} from "./RecordTableControls";

export type EmptyCopy = {
    matched: string;
    none: string;
    action: string;
    href: string;
};

type Named = { id: string; name: string; type: string };

function previewQuery(submitted: string, draft: string) {
    // A full-text search may return words in a different order from the query.
    const query = draft.trim().toLowerCase();
    // An empty draft still differs from a submitted search until the next GET.
    return query === submitted.toLowerCase() ? null : query;
}

export function matchingRows<Row extends Named>(
    rows: Row[],
    controls: Pick<RecordTableControlsProps, "query">,
    filter: ListingFilter,
) {
    const query = previewQuery(controls.query, filter.query);
    return rows.filter((row) => {
        const matchesType =
            filter.types === null || filter.types.includes(row.type);
        const matchesSearch =
            !query || `${row.name} ${row.type}`.toLowerCase().includes(query);
        return matchesType && matchesSearch;
    });
}

export function RecordIndex<Row extends Named>({
    filters,
    rows,
    resetHref = filters.action +
        (filters.mineOnly === false ? "?everyone=1" : ""),
    total = rows.length,
    pages,
    empty,
    renderRow,
}: {
    filters: RecordTableControlsProps;
    rows: Row[];
    resetHref?: string;
    total?: number;
    pages?: PaginationData | null;
    empty: EmptyCopy;
    renderRow: (row: Row) => ReactNode;
}) {
    const [filter, setFilter] = useState<ListingFilter>({
        query: filters.query,
        types: null,
    });
    const visible = matchingRows(rows, filters, filter);
    const byType =
        filter.types !== null &&
        filter.types.length < filters.typeOptions.length;
    const draft = previewQuery(filters.query, filter.query);
    const editingSearch = !!filters.query && draft !== null;
    const preview = byType || !!draft;
    const pageOnly = pages && preview;
    const available = pageOnly ? rows.length : total;
    const noun = available === 1 ? filters.singular : filters.noun;
    const noMatches = byType
        ? `No ${filters.noun} on this page match your filters.`
        : editingSearch
          ? "Select Search to update the results."
          : pageOnly
            ? "Use Search to check all pages."
            : empty.matched;

    return (
        <Stack spacing="page">
            <Stack>
                <RecordTableControls {...filters} onFilter={setFilter} />
                <ActionBar
                    surface={false}
                    spaced={false}
                    className="max-w-xl"
                    trailing={
                        editingSearch &&
                        filters.action && (
                            <Text as="span" variant="small">
                                <Link href={resetHref}>Reset search</Link>
                            </Text>
                        )
                    }
                >
                    <StatusText
                        className="min-w-0 flex-1 line-clamp-2 wrap-anywhere"
                        title={editingSearch ? filters.query : undefined}
                    >
                        <Text
                            as="span"
                            variant="compact"
                            className="tabular-nums"
                        >
                            {visible.length}
                        </Text>
                        {visible.length < available && ` of ${available}`}{" "}
                        {noun}
                        {pageOnly && " on this page"}
                        {editingSearch && (
                            <>
                                {" "}
                                for “<bdi>{filters.query}</bdi>”
                            </>
                        )}
                    </StatusText>
                </ActionBar>
                <div className="@container divide-y divide-box-border border-y border-box-border">
                    {visible.map((row) => (
                        <div key={row.id}>{renderRow(row)}</div>
                    ))}
                </div>
                {!visible.length && (
                    <Text variant="supporting" className="py-6 text-center">
                        {preview || filters.query ? (
                            noMatches
                        ) : (
                            <>
                                {empty.none}
                                <Link href={empty.href}>{empty.action}</Link>.
                            </>
                        )}
                    </Text>
                )}
            </Stack>
            {pages && <Pagination pages={pages} />}
        </Stack>
    );
}

type ListingItem = Named & { href: string };
export type GangItem = ListingItem &
    GangListFiguresData & {
        artwork: SvgNode | null;
        colour: string;
        campaignName: string;
        campaignHref: string;
    };

export type DirectoryGang = GangItem & { owner: string };
export type ManagedGang = GangItem & { editHref: string; printHref: string };
export type ListedCampaign = ListingItem & {
    owner: { name: string; href: string; badge: string | null } | null;
    status: string;
    gangs: number;
    battles: number;
};

function RowName({ row, colour }: { row: ListingItem; colour?: string }) {
    return (
        <Text as="div" variant="name">
            <Link
                href={row.href}
                tone="current"
                className="n26-row-link rounded-control focus-ring"
            >
                {colour !== undefined ? (
                    <ColorName name={row.name} color={colour} />
                ) : (
                    row.name
                )}
            </Link>
        </Text>
    );
}

/** Profile rows reserve the Home action column for a pin. Directory rows identify the owner. */
export function GangListRow({
    layout,
    trailing,
    gang,
}:
    | { layout: "menu"; gang: ManagedGang; trailing?: never }
    | { layout: "profile"; gang: GangItem; trailing: ReactNode }
    | { layout: "view"; gang: DirectoryGang; trailing?: never }) {
    const figures = <GangListFigures gang={gang} />;
    return (
        <div
            className="n26-gang-row"
            data-layout={layout === "profile" ? "menu" : layout}
        >
            <div className="n26-gang-name">
                <RowName row={gang} colour={gang.colour} />
                {layout !== "view" ? (
                    <Text variant="supporting">
                        {gang.type}
                        {gang.campaignHref && (
                            <>
                                {" · "}
                                <Link
                                    href={gang.campaignHref}
                                    className="relative"
                                >
                                    {gang.campaignName}
                                </Link>
                            </>
                        )}
                    </Text>
                ) : (
                    <>
                        <Text variant="supporting">
                            <span className="inline-flex max-w-full items-center">
                                {gang.type}
                                {gang.artwork && (
                                    <Artwork
                                        node={gang.artwork}
                                        className="ml-[0.25em] n26-icon-inline shrink-0 [--n26-icon-size:1em]"
                                    />
                                )}
                            </span>
                            {gang.owner && <span> · {gang.owner}</span>}
                        </Text>
                        {gang.campaignHref && (
                            <Text
                                variant="supporting"
                                className="relative mt-1"
                            >
                                Campaign:{" "}
                                <Link href={gang.campaignHref}>
                                    {gang.campaignName}
                                </Link>
                            </Text>
                        )}
                    </>
                )}
            </div>
            <div className="n26-gang-totals">
                {layout !== "view" ? (
                    <>
                        {gang.artwork ? (
                            <Artwork
                                node={gang.artwork}
                                className="n26-icon-inline"
                                tone="ink"
                            />
                        ) : (
                            <span
                                className="n26-icon-inline"
                                aria-hidden="true"
                            />
                        )}
                        <div className="min-w-0 flex-1 [grid-area:figures]">
                            {figures}
                        </div>
                    </>
                ) : (
                    figures
                )}
            </div>
            <div className="relative [grid-area:actions] flex justify-self-end">
                {layout === "profile" ? (
                    trailing
                ) : layout === "menu" ? (
                    <ActionMenu
                        label={`Actions for ${gang.name}`}
                        align="end"
                        variant="ghost"
                        items={[
                            { label: "View gang", href: gang.href },
                            {
                                label: "Edit gang settings",
                                href: gang.editHref,
                            },
                            { label: "Print", href: gang.printHref },
                        ].map((item) => ({
                            ...item,
                            tone: "default",
                            separatorBefore: false,
                        }))}
                    />
                ) : (
                    <ButtonLink href={gang.href} size="sm" variant="default">
                        View gang
                    </ButtonLink>
                )}
            </div>
        </div>
    );
}

/** Show a campaign's owner, status and counts beside the link to the campaign. */
export function CampaignListRow({
    row,
    badges,
}: {
    row: ListedCampaign;
    badges: Record<string, BadgeMark>;
}) {
    const { owner } = row;
    return (
        <div className="n26-campaign-row">
            <div className="min-w-0 wrap-anywhere">
                <RowName row={row} />
                <Text variant="supporting">
                    {row.type}
                    {owner && (
                        <>
                            {" · "}
                            <span className="relative">
                                <UserLink
                                    wrap
                                    name={owner.name}
                                    href={owner.href}
                                    badge={
                                        owner.badge ? badges[owner.badge] : null
                                    }
                                />
                            </span>
                        </>
                    )}
                </Text>
            </div>
            <Text as="div" variant="small" className="n26-campaign-counts">
                <Text as="span" variant="supporting">
                    {row.status}
                </Text>
                <span>
                    {row.gangs}{" "}
                    <Text as="span" variant="supporting">
                        {row.gangs === 1 ? "gang" : "gangs"}
                    </Text>
                </span>
                <span>
                    {row.battles}{" "}
                    <Text as="span" variant="supporting">
                        {row.battles === 1 ? "battle" : "battles"}
                    </Text>
                </span>
            </Text>
        </div>
    );
}
