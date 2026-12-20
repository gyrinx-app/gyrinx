import { useState, type ReactNode } from "react";
import { ActionBar, Link, Stack, StatusText, Text } from "./index";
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
