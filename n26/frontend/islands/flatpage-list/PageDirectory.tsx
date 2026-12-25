import { useState } from "react";
import {
    Badge,
    Button,
    ButtonGroup,
    Card,
    SectionNav,
    Icon,
    InlineGroup,
    Link,
    NativeSelect,
    PageFrame,
    SearchBar,
    SectionHeading,
    SplitRow,
    Stack,
    StatusText,
    Text,
} from "../../ui";

type Page = {
    label: string;
    description: string;
    href: string;
    access: "Signed in" | "Groups" | "Public";
    edited: string | null;
    custom: boolean;
};
export type DirectoryProps = { pages: Page[] };

function section(path: string) {
    const [root, child] = path.split("/").filter(Boolean);
    return child ? "/" + root + "/" : "/";
}
const date = new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
});

export function PageDirectory({ pages }: DirectoryProps) {
    const params = new URLSearchParams(location.search);
    const [query, search] = useState(params.get("q") || "");
    const [access, filter] = useState(
        params.get("access") === "restricted" ? "restricted" : "all",
    );
    const [sort, order] = useState(
        params.get("sort") === "recent" ? "recent" : "section",
    );
    function update(key: string, value: string) {
        const url = new URL(location.href);
        if (value) url.searchParams.set(key, value);
        else url.searchParams.delete(key);
        history.replaceState(history.state, "", url);
    }
    const terms = query.trim().toLowerCase().split(/\s+/);
    const visible = pages.filter(
        (page) =>
            (access === "all" || page.access !== "Public") &&
            terms.every((term) =>
                (page.label + " " + page.description)
                    .toLowerCase()
                    .includes(term),
            ),
    );
    if (sort === "recent")
        visible.sort((a, b) => (b.edited || "").localeCompare(a.edited || ""));
    const groups = new Map<string, Page[]>();
    const titles = new Map(pages.map((page) => [page.description, page.label]));
    for (const page of visible) {
        const prefix = section(page.description);
        const group =
            sort === "recent"
                ? page.edited
                    ? "Recently edited"
                    : "No saved versions"
                : prefix === "/"
                  ? "Site pages"
                  : titles.get(prefix) || prefix;
        if (!groups.has(group)) groups.set(group, []);
        groups.get(group)!.push(page);
    }
    const sections = [...groups.keys()].map((label, index) => ({
        id: "section-" + index,
        label,
    }));
    return (
        <div className="mx-auto max-w-4xl n26-section-page">
            <PageFrame
                title="Pages"
                breadcrumb={null}
                actions={
                    <NativeSelect
                        aria-label="Sort pages"
                        value={sort}
                        onChange={(event) => {
                            const next = event.target.value;
                            order(next);
                            update("sort", next === "recent" ? next : "");
                        }}
                    >
                        <option value="section">By section</option>
                        <option value="recent">Last edited</option>
                    </NativeSelect>
                }
            >
                <Stack>
                    <SearchBar
                        label="Search by title or path"
                        value={query}
                        onChange={(value) => {
                            search(value);
                            update("q", value);
                        }}
                    />
                    <SplitRow>
                        <ButtonGroup>
                            <Button
                                size="sm"
                                variant={access === "all" ? "tint" : "ghost"}
                                aria-pressed={access === "all"}
                                onClick={() => {
                                    filter("all");
                                    update("access", "");
                                }}
                            >
                                All pages
                            </Button>
                            <Button
                                size="sm"
                                variant={
                                    access === "restricted" ? "tint" : "ghost"
                                }
                                aria-pressed={access === "restricted"}
                                onClick={() => {
                                    filter("restricted");
                                    update("access", "restricted");
                                }}
                            >
                                <Icon name="lock" /> Restricted
                            </Button>
                        </ButtonGroup>
                        <StatusText>
                            {visible.length} of {pages.length} pages
                        </StatusText>
                    </SplitRow>
                </Stack>
                {!visible.length && (
                    <Card>
                        <Stack>
                            <SectionHeading level={2}>
                                No matching pages
                            </SectionHeading>
                            <Button
                                onClick={() => {
                                    search("");
                                    filter("all");
                                    update("q", "");
                                    update("access", "");
                                }}
                            >
                                Clear filters
                            </Button>
                        </Stack>
                    </Card>
                )}
                {sections.length > 1 && (
                    <SectionNav label="Page sections" items={sections} />
                )}
                {[...groups].map(([group, items], i) => (
                    <section id={sections[i].id} tabIndex={-1} key={group}>
                        <Card
                            flush
                            header={
                                <InlineGroup>
                                    <SectionHeading level={2} variant="group">
                                        {group}
                                    </SectionHeading>
                                    <Badge color="ink">{items.length}</Badge>
                                </InlineGroup>
                            }
                        >
                            <ul className="divide-y divide-box-border">
                                {items.map((page) => (
                                    <li
                                        key={page.href}
                                        className="relative flex items-center gap-3 px-4 py-3 hover:bg-ink-50 dark:hover:bg-ink-800"
                                    >
                                        <span className="hidden shrink-0 opacity-60 sm:block">
                                            <Icon
                                                name="file-text"
                                                className="size-5"
                                            />
                                        </span>
                                        <div className="min-w-0 grow">
                                            <Link
                                                href={page.href}
                                                tone="current"
                                                underline="none"
                                                className="after:absolute after:inset-0"
                                            >
                                                <Text
                                                    as="span"
                                                    variant="strong"
                                                    className="break-words"
                                                >
                                                    {page.label}
                                                </Text>
                                            </Link>
                                            <Text
                                                variant="supporting"
                                                className="break-all"
                                            >
                                                {page.description}
                                            </Text>
                                        </div>
                                        {page.custom && (
                                            <Badge color="ink">Admin</Badge>
                                        )}
                                        {page.access !== "Public" && (
                                            <Badge>{page.access}</Badge>
                                        )}
                                        {page.edited && (
                                            <Text
                                                as="time"
                                                dateTime={page.edited}
                                                variant="supporting"
                                                className="hidden whitespace-nowrap sm:block"
                                            >
                                                {date.format(
                                                    new Date(page.edited),
                                                )}
                                            </Text>
                                        )}
                                        <Icon
                                            name="chevron-right"
                                            className="size-4 shrink-0 opacity-60"
                                        />
                                    </li>
                                ))}
                            </ul>
                        </Card>
                    </section>
                ))}
            </PageFrame>
        </div>
    );
}
