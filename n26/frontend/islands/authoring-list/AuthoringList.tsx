import { useEffect, useRef, useState } from "react";
import {
    ActionBar,
    Button,
    Checkbox,
    Link,
    SearchBar,
    StagedBadge,
    StatusText,
    Table,
    Text,
} from "../../ui";

export type AuthoringRow = {
    pk: string;
    label: string;
    qualifier: string;
    url: string;
    notes: string[];
    help: string;
    staged: boolean;
    search: string;
};

export type AuthoringListProps = {
    rows: AuthoringRow[];
    pluralLabel: string;
    bulkActionUrl: string | null;
    csrfToken: string;
    maxGetLength: number;
};

export function AuthoringList({
    rows,
    pluralLabel,
    bulkActionUrl,
    csrfToken,
    maxGetLength,
}: AuthoringListProps) {
    const [query, setQuery] = useState("");
    const [selected, setSelected] = useState<Set<string>>(new Set());
    const list = useRef<HTMLDivElement>(null);
    const all = useRef<HTMLInputElement>(null);
    const wanted = query.trim().toLowerCase();
    const shown = rows.filter((row) => !wanted || row.search.includes(wanted));
    const checked = shown.filter((row) => selected.has(row.pk)).length;
    const hiddenCount = selected.size - checked;
    // Keep small reviews shareable. Larger selections can exceed both the
    // request line limit and Django's limit on the number of form fields.
    const ids = Array.from(selected);
    const params = new URLSearchParams(ids.map((id) => ["pk", id]));
    const postReview =
        bulkActionUrl && `${bulkActionUrl}?${params}`.length > maxGetLength;

    useEffect(() => {
        if (all.current)
            all.current.indeterminate = checked > 0 && checked < shown.length;
    }, [checked, shown.length]);

    function select(ids: string[], on: boolean) {
        setSelected((previous) => {
            const next = new Set(previous);
            ids.forEach((id) => {
                if (on) next.add(id);
                else next.delete(id);
            });
            return next;
        });
    }

    function clearSelection() {
        setSelected(new Set());
        // Clearing removes the button. With no matches, the checkbox is disabled too.
        if (shown.length) all.current?.focus();
        else
            list.current
                ?.querySelector<HTMLInputElement>('input[type="search"]')
                ?.focus();
    }

    const table = (
        <Table>
            <tbody>
                {shown.map((row) => (
                    <tr key={row.pk}>
                        {bulkActionUrl && (
                            <td className="w-0 pr-0">
                                <Checkbox
                                    aria-label={`Select ${row.label}${row.qualifier ? ` — ${row.qualifier}` : ""}`}
                                    checked={selected.has(row.pk)}
                                    onChange={(event) =>
                                        select([row.pk], event.target.checked)
                                    }
                                />
                            </td>
                        )}
                        <td className="whitespace-nowrap">
                            {row.url ? (
                                <Link href={row.url}>{row.label}</Link>
                            ) : (
                                row.label
                            )}
                            {row.qualifier && ` — ${row.qualifier}`}
                            {row.staged && (
                                <>
                                    {" "}
                                    <StagedBadge />
                                </>
                            )}
                        </td>
                        <td className="w-full">
                            <Text as="span" variant="muted">
                                {row.notes.join(" · ")}
                                {row.notes.length > 0 && row.help && " · "}
                                {row.help}
                            </Text>
                        </td>
                    </tr>
                ))}
            </tbody>
        </Table>
    );

    return (
        <div ref={list} className="flex flex-col gap-3">
            <SearchBar
                value={query}
                onChange={setQuery}
                label={`Search ${pluralLabel}`}
            />
            <StatusText aria-label="Search results">
                <Text as="span" variant="name" className="tabular-nums">
                    {shown.length}
                </Text>{" "}
                of {rows.length} {pluralLabel}
            </StatusText>
            {bulkActionUrl ? (
                <form
                    method={postReview ? "post" : "get"}
                    action={bulkActionUrl}
                >
                    <ActionBar
                        trailing={
                            <>
                                {selected.size > 0 && (
                                    <Button
                                        variant="text"
                                        size="sm"
                                        onClick={clearSelection}
                                    >
                                        Clear selection
                                    </Button>
                                )}
                                <Button
                                    type="submit"
                                    variant="primary"
                                    disabled={!selected.size}
                                >
                                    Attach a modifier
                                </Button>
                            </>
                        }
                    >
                        <Text
                            as="label"
                            variant="small"
                            className="flex items-center gap-2"
                        >
                            <Checkbox
                                ref={all}
                                disabled={!shown.length}
                                checked={
                                    shown.length > 0 && checked === shown.length
                                }
                                onChange={(event) =>
                                    select(
                                        shown.map((row) => row.pk),
                                        event.target.checked,
                                    )
                                }
                            />
                            Select all shown
                        </Text>
                        <StatusText
                            as="span"
                            variant="small"
                            aria-label="Selection"
                        >
                            <Text
                                as="span"
                                variant="name"
                                className="tabular-nums"
                            >
                                {selected.size}
                            </Text>{" "}
                            selected
                            {hiddenCount > 0 &&
                                ` (${hiddenCount} hidden by search)`}
                        </StatusText>
                    </ActionBar>
                    {/* Selections hidden by the filter still belong to the submitted form. */}
                    {postReview ? (
                        <>
                            <input
                                type="hidden"
                                name="csrfmiddlewaretoken"
                                value={csrfToken}
                            />
                            <input type="hidden" name="intent" value="review" />
                            <input
                                type="hidden"
                                name="selection"
                                value={JSON.stringify(ids)}
                            />
                        </>
                    ) : (
                        ids.map((id) => (
                            <input
                                key={id}
                                type="hidden"
                                name="pk"
                                value={id}
                            />
                        ))
                    )}
                    {table}
                </form>
            ) : (
                table
            )}
            {!shown.length && (
                <Text variant="supporting" className="py-6 text-center">
                    No {pluralLabel} match that.
                </Text>
            )}
        </div>
    );
}
