import { QUERY_CHANGE, useQuerySearch } from "../../runtime/useQueryHref";
import {
    ActionMenuIcon,
    MenuButton,
    MenuSubmit,
    MenuLink,
    Badge,
    Button,
    DividedList,
    DividedListItem,
    InlineGroup,
    Link,
    NativeSelect,
    SearchBar,
    SectionHeading,
    Stack,
    Text,
} from "../../ui";

const labels = {
    draft: "Draft",
    changes: "Draft changes",
    published: "Published",
    archived: "Archived",
    discarded: "Discarded",
};

type Entry = {
    title: string;
    date: string | null;
    href: string;
    live: string | null;
    copy?: string | null;
    admin?: string | null;
    tags: string[];
    status: keyof typeof labels;
};

export type LibraryProps = { items: Entry[]; csrfToken: string };

const month = new Intl.DateTimeFormat("en-GB", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
});
const date = new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
});

function changeFilters(filters: Record<string, string>) {
    const url = new URL(window.location.href);
    for (const [name, value] of Object.entries(filters)) {
        if (value) url.searchParams.set(name, value);
        else url.searchParams.delete(name);
    }
    window.history.replaceState(window.history.state, "", url);
    window.dispatchEvent(new Event(QUERY_CHANGE));
}

function EntryRow({ entry, csrfToken }: { entry: Entry; csrfToken: string }) {
    return (
        <DividedListItem>
            <div className="flex items-center gap-3 py-2 sm:gap-5">
                <Text
                    as="time"
                    dateTime={entry.date ?? undefined}
                    variant="supporting"
                    className="w-14 shrink-0"
                >
                    {entry.date ? date.format(new Date(entry.date)) : "Undated"}
                </Text>
                <div className="min-w-0 grow">
                    <Stack spacing="tight">
                        <Link href={entry.href} tone="current">
                            <Text
                                as="span"
                                variant="strong"
                                className="wrap-anywhere"
                            >
                                {entry.title || "Untitled entry"}
                            </Text>
                        </Link>
                        {(entry.status !== "published" ||
                            entry.tags.length > 0) && (
                            <InlineGroup>
                                {entry.status !== "published" && (
                                    <Badge
                                        color={
                                            entry.status === "archived" ||
                                            entry.status === "discarded"
                                                ? "ink"
                                                : "amber"
                                        }
                                    >
                                        {labels[entry.status]}
                                    </Badge>
                                )}
                                {entry.tags.map((tag) => (
                                    <Badge
                                        key={tag}
                                        color="ink"
                                        className="max-w-full wrap-anywhere"
                                    >
                                        {tag}
                                    </Badge>
                                ))}
                            </InlineGroup>
                        )}
                    </Stack>
                </div>
                {entry.live && (
                    <MenuButton
                        label={"Actions for " + entry.title}
                        variant="ghost"
                        size="sm"
                        trigger={<ActionMenuIcon />}
                    >
                        <MenuLink href={entry.href}>Edit entry</MenuLink>
                        <MenuLink href={entry.live}>View live entry</MenuLink>
                        {entry.copy && (
                            <MenuSubmit
                                action={entry.copy}
                                fields={[["csrfmiddlewaretoken", csrfToken]]}
                            >
                                Duplicate live entry
                            </MenuSubmit>
                        )}
                        {entry.admin && (
                            <MenuLink href={entry.admin}>
                                Manage in admin
                            </MenuLink>
                        )}
                    </MenuButton>
                )}
            </div>
        </DividedListItem>
    );
}

export function ChangelogLibrary({ items, csrfToken }: LibraryProps) {
    const params = new URLSearchParams(useQuerySearch());
    const query = params.get("q") ?? "";
    const status = params.get("status") ?? "";
    const tag = params.get("tag") ?? "";
    const terms = query.toLowerCase().trim().split(/\s+/);
    const tags = [...new Set(items.flatMap((item) => item.tags))].sort((a, b) =>
        a.localeCompare(b),
    );
    const groups = new Map<string, Entry[]>();
    for (const item of items) {
        if (
            status
                ? status !== item.status
                : ["archived", "discarded"].includes(item.status)
        )
            continue;
        if (tag && !item.tags.includes(tag)) continue;
        const haystack = [item.title, ...item.tags, item.date]
            .join(" ")
            .toLowerCase();
        if (!terms.every((term) => haystack.includes(term))) continue;
        const key = item.date
            ? month.format(new Date(item.date))
            : "No release date";
        const rows = groups.get(key) ?? [];
        rows.push(item);
        groups.set(key, rows);
    }
    return (
        <Stack spacing="roomy">
            <div className="grid gap-3 grid-cols-2 sm:grid-cols-[minmax(0,1fr)_11rem_11rem]">
                <div className="col-span-2 sm:col-span-1">
                    <SearchBar
                        label="Search entries"
                        value={query}
                        onChange={(q) => changeFilters({ q })}
                    />
                </div>
                <NativeSelect
                    aria-label="Status"
                    value={status}
                    onChange={(event) =>
                        changeFilters({ status: event.target.value })
                    }
                >
                    <option value="">Active entries</option>
                    {Object.entries(labels).map(([value, label]) => (
                        <option key={value} value={value}>
                            {label}
                        </option>
                    ))}
                </NativeSelect>
                <NativeSelect
                    aria-label="Tag"
                    value={tag}
                    onChange={(event) =>
                        changeFilters({ tag: event.target.value })
                    }
                >
                    <option value="">All tags</option>
                    {tags.map((name) => (
                        <option key={name} value={name}>
                            {name}
                        </option>
                    ))}
                </NativeSelect>
            </div>
            {groups.size === 0 && (
                <InlineGroup>
                    <Text variant="supporting">
                        {query || status || tag
                            ? "No entries match these filters."
                            : "No active entries yet."}
                    </Text>
                    {(query || status || tag) && (
                        <Button
                            variant="ghost"
                            onClick={() =>
                                changeFilters({ q: "", status: "", tag: "" })
                            }
                        >
                            Clear filters
                        </Button>
                    )}
                </InlineGroup>
            )}
            {[...groups].map(([name, entries]) => (
                <Stack as="section" key={name} spacing="compact">
                    <SectionHeading level={2}>{name}</SectionHeading>
                    <DividedList>
                        {entries.map((entry) => (
                            <EntryRow
                                csrfToken={csrfToken}
                                key={entry.href}
                                entry={entry}
                            />
                        ))}
                    </DividedList>
                </Stack>
            ))}
        </Stack>
    );
}
