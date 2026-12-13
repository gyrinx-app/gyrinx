import { useState, type ReactNode } from "react";
import { Link } from "./index";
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

export function matchingRows<Row extends Named>(
    rows: Row[],
    controls: Pick<RecordTableControlsProps, "query">,
    filter: ListingFilter,
) {
    const query = filter.query.trim().toLowerCase();
    const answered = controls.query.toLowerCase();
    return rows.filter((row) => {
        const matchesType =
            filter.types === null || filter.types.includes(row.type);
        const matchesSearch =
            !query ||
            query === answered ||
            `${row.name} ${row.type}`.toLowerCase().includes(query);
        return matchesType && matchesSearch;
    });
}

/** Search, count, rows and pager for one index. The filter form stays a toolbar. */
export function RecordIndex<Row extends Named>({
    filters,
    total,
    pages,
    empty,
    rows,
    renderRow,
}: {
    filters: RecordTableControlsProps;
    total: number;
    pages: PaginationData | null;
    empty: EmptyCopy;
    rows: Row[];
    renderRow: (row: Row) => ReactNode;
}) {
    const [filter, setFilter] = useState<ListingFilter>({
        query: filters.query,
        types: null,
    });
    const visible = matchingRows(rows, filters, filter);
    const narrowed =
        filter.types !== null ||
        filter.query.trim().toLowerCase() !== filters.query.toLowerCase();
    return (
        <div className="flex flex-col gap-8">
            <div className="flex flex-col gap-3">
                <RecordTableControls {...filters} onFilter={setFilter} />
                <p className="text-sm text-muted">
                    <span className="font-semibold text-ink-900 tabular-nums dark:text-ink-100">
                        {visible.length}
                    </span>
                    {total
                        ? ` of ${total} ${filters.noun}`
                        : ` ${visible.length === 1 ? filters.singular : filters.noun}`}
                </p>
                <div className="@container divide-y divide-box-border border-y border-box-border">
                    {visible.map((row) => (
                        <div key={row.id}>{renderRow(row)}</div>
                    ))}
                </div>
                {!visible.length && (
                    <p className="py-6 text-center text-sm text-muted">
                        {narrowed || filters.query ? (
                            empty.matched
                        ) : (
                            <>
                                {empty.none}
                                <Link href={empty.href}>{empty.action}</Link>.
                            </>
                        )}
                    </p>
                )}
            </div>
            {pages && <Pagination pages={pages} />}
        </div>
    );
}
