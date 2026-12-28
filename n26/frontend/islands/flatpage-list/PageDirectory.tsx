import { useState } from "react";
import {
    Badge,
    Button,
    ActionMenu,
    InlineGroup,
    Icon,
    Link,
    Stack,
    SearchBar,
    SectionHeading,
    Text,
} from "../../ui";

type Page = {
    label: string;
    description: string;
    href: string;
    access?: "Signed in" | "Groups" | "Public";
    draft?: "new" | "changed" | "discarded";
    draftTitle?: string;
    savedBy?: string | null;
    edited: string | null;
    custom?: boolean;
    settings?: string;
};
export type DirectoryProps = { pages: Page[]; create?: string | null };

const shortDate = new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
});
const date = new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
});

type Branch = {
    folder: boolean;
    path: string;
    page?: Page;
    children: Map<string, Branch>;
};

function matches(page: Page, terms: string[]) {
    const haystack = [
        page.label,
        page.description,
        page.draftTitle,
        page.savedBy,
    ]
        .join(" ")
        .toLowerCase();
    return terms.every((term) => haystack.includes(term));
}

// A proposed path is never a reservation. Keep both drafts reachable when
// two people propose the same path or when a published page already uses it.
function directorySections(pages: Page[], terms: string[]) {
    const paths = new Map<string, number>();
    for (const page of pages) {
        const path = page.description;
        paths.set(path, (paths.get(path) ?? 0) + 1);
    }
    const drafts: Page[] = [];
    const discarded: Page[] = [];
    const tree: Page[] = [];
    for (const page of pages) {
        const path = page.description;
        if (page.draft === "discarded") {
            if (matches(page, terms)) discarded.push(page);
        } else if (
            page.draft === "new" &&
            (paths.get(path) !== 1 ||
                !/^\/(?:[a-z0-9][a-z0-9_-]*\/)+$/.test(path))
        ) {
            if (matches(page, terms)) drafts.push(page);
        } else tree.push(page);
    }
    return { drafts, discarded, ...pageTree(tree, terms) };
}

function pageTree(pages: Page[], terms: string[]) {
    const byPath = new Map(pages.map((page) => [page.description, page]));
    const folders = new Set<string>();
    const roots = new Map<string, Branch>();
    function include(path: string): Branch {
        const slash = path.lastIndexOf("/", path.length - 2);
        const prefix = path === "/" ? "" : path.slice(0, slash + 1);
        const parent =
            prefix.length > 1 &&
            !byPath.has(prefix) &&
            byPath.has(prefix.slice(0, -1))
                ? prefix.slice(0, -1)
                : prefix;
        const ancestor =
            parent && (parent !== "/" || byPath.has("/"))
                ? include(parent)
                : undefined;
        if (ancestor) {
            ancestor.folder = true;
            folders.add(ancestor.path);
        }
        const siblings = ancestor?.children ?? roots;
        let branch = siblings.get(path);
        if (!branch) {
            branch = {
                folder: false,
                path,
                page: byPath.get(path),
                children: new Map(),
            };
            siblings.set(path, branch);
        }
        return branch;
    }
    for (const page of pages) include(page.description);
    // Keep folder icons and disclosure controls even if all children are filtered out.
    function filter(branches: Map<string, Branch>) {
        for (const [path, branch] of branches) {
            filter(branch.children);
            if (
                !branch.children.size &&
                !(branch.page && matches(branch.page, terms))
            )
                branches.delete(path);
        }
    }
    if (terms.length) filter(roots);
    return { roots, folders };
}

function pageTitle(page: Page) {
    return page.draftTitle?.trim() || page.label;
}

function PageActions({ page, create }: { page: Page; create?: string | null }) {
    if (page.draft === "new" || page.draft === "discarded") return null;
    const path = page.description;
    const items = [
        {
            label: "Edit page",
            href: page.custom && page.settings ? page.settings : page.href,
        },
        ...(/^\/(?![\/\\])/.test(path)
            ? [{ label: "View live page", href: path }]
            : []),
        ...(create && page.access !== "Groups"
            ? [
                  {
                      label: "New subpage",
                      href: create + "?parent=" + encodeURIComponent(path),
                  },
              ]
            : []),
        ...(page.settings && !page.custom
            ? [{ label: "Page settings", href: page.settings }]
            : []),
    ];
    return (
        <div className="shrink-0 sm:opacity-60 sm:group-focus-within/row:opacity-100 sm:group-hover/row:opacity-100">
            <ActionMenu
                label={"Actions for " + pageTitle(page)}
                trigger="inline-ellipsis"
                variant="ghost"
                align="end"
                items={items.map((item) => ({
                    ...item,
                    tone: "default",
                    separatorBefore: false,
                }))}
            />
        </div>
    );
}

function PageBranch({
    create,
    branch,
    controls,
    guide,
}: {
    branch: Branch;
    create?: string | null;
    controls?: { folded: Set<string>; toggle: (path: string) => void };
    guide?: "through" | "end";
}) {
    const { page, path, children, folder } = branch;
    const open = children.size > 0 && !controls?.folded.has(path);
    const label = page ? pageTitle(page) : path;
    const badges =
        page &&
        (page.draft ||
            page.custom ||
            (page.access && page.access !== "Public")) ? (
            <div className="flex flex-wrap items-center gap-1">
                {page.draft === "new" && <Badge>Draft</Badge>}
                {page.draft === "changed" && <Badge>Draft changes</Badge>}
                {page.custom && <Badge color="ink">Admin</Badge>}
                {page.access && page.access !== "Public" && (
                    <Badge color="ink">{page.access}</Badge>
                )}
            </div>
        ) : null;
    return (
        <li className="relative min-w-56">
            {guide === "through" && (
                <span
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-y-0 left-0 z-1 border-l border-box-border"
                />
            )}
            <div className="group/row relative flex items-center sm:gap-1 focus-within:bg-ink-100 hover:bg-ink-100 dark:focus-within:bg-ink-800 dark:hover:bg-ink-800">
                {guide === "end" && (
                    <span
                        aria-hidden="true"
                        className="absolute top-0 bottom-1/2 left-0 border-l border-box-border"
                    />
                )}
                <div className="flex w-5 shrink-0 justify-center sm:w-6">
                    {folder ? (
                        <Button
                            size="sm"
                            variant="ghost"
                            aria-expanded={open}
                            aria-label={
                                (open ? "Collapse " : "Expand ") + label
                            }
                            className="w-6 shrink-0 px-0! disabled:opacity-50"
                            disabled={!controls}
                            onClick={() => controls?.toggle(path)}
                        >
                            <Icon
                                name={open ? "chevron-down" : "chevron-right"}
                            />
                        </Button>
                    ) : null}
                </div>
                <div className="relative flex min-w-0 grow items-center gap-2 py-2 pr-2">
                    <Icon
                        name={
                            folder
                                ? open
                                    ? "folder-open"
                                    : "folder"
                                : "file-text"
                        }
                        className={
                            folder
                                ? "size-4 shrink-0"
                                : "size-4 shrink-0 opacity-60"
                        }
                    />
                    {page ? (
                        <>
                            <div className="min-w-0 grow">
                                <Link
                                    href={
                                        page.custom && page.settings
                                            ? page.settings
                                            : page.href
                                    }
                                    tone="current"
                                    underline="none"
                                    className="after:absolute after:inset-0"
                                >
                                    <Text
                                        as="span"
                                        variant="strong"
                                        className="wrap-anywhere"
                                    >
                                        {label}
                                    </Text>
                                </Link>
                                <Text
                                    variant="supporting"
                                    className="wrap-anywhere"
                                >
                                    {path}
                                    {page.savedBy && (
                                        <span className="hidden sm:inline">
                                            {path && " · "}
                                            {page.draft === "discarded"
                                                ? "Discarded by "
                                                : "Saved by "}
                                            {page.savedBy}
                                        </span>
                                    )}
                                </Text>
                                {(badges || page.savedBy) && (
                                    <div className="mt-1 flex flex-wrap items-center gap-2 sm:hidden">
                                        {badges}
                                        {page.savedBy && (
                                            <Text
                                                as="span"
                                                variant="supporting"
                                                className="wrap-anywhere"
                                            >
                                                {page.savedBy}
                                                {page.edited && (
                                                    <span className="whitespace-nowrap">
                                                        {" "}
                                                        ·{" "}
                                                        {shortDate.format(
                                                            new Date(
                                                                page.edited,
                                                            ),
                                                        )}
                                                    </span>
                                                )}
                                            </Text>
                                        )}
                                    </div>
                                )}
                            </div>
                            <div className="hidden shrink-0 items-center gap-3 sm:flex">
                                {badges}
                                {page.edited && (
                                    <Text
                                        as="time"
                                        dateTime={page.edited}
                                        variant="supporting"
                                        className="hidden whitespace-nowrap sm:block"
                                    >
                                        {date.format(new Date(page.edited))}
                                    </Text>
                                )}
                            </div>
                        </>
                    ) : (
                        <Text variant="strong" className="break-all">
                            {path}
                        </Text>
                    )}
                </div>
                {page && <PageActions page={page} create={create} />}
            </div>
            {/* Indent to the folder centre, including the disclosure slot and half the icon. */}
            {open && (
                <ul className="ml-7 sm:ml-9">
                    {[...children.values()].map((child, index) => (
                        <PageBranch
                            key={child.path}
                            create={create}
                            branch={child}
                            guide={
                                index === children.size - 1 ? "end" : "through"
                            }
                            controls={controls}
                        />
                    ))}
                </ul>
            )}
        </li>
    );
}

function DraftList({ pages }: { pages: Page[] }) {
    return (
        <ul className="-mx-1 overflow-x-auto px-1">
            {pages.map((page) => (
                <PageBranch
                    key={page.href}
                    branch={{
                        path: page.description,
                        folder: false,
                        page,
                        children: new Map(),
                    }}
                />
            ))}
        </ul>
    );
}

export function PageDirectory({ pages, create }: DirectoryProps) {
    const [query, search] = useState(
        () => new URLSearchParams(location.search).get("q") || "",
    );
    const [folded, setFolded] = useState(new Set<string>());
    function toggle(path: string) {
        const next = new Set(folded);
        if (next.has(path)) next.delete(path);
        else next.add(path);
        setFolded(next);
    }
    function update(value: string) {
        search(value);
        const url = new URL(location.href);
        if (value) url.searchParams.set("q", value);
        else url.searchParams.delete("q");
        history.replaceState(history.state, "", url);
    }
    const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const { roots, folders, drafts, discarded } = directorySections(
        pages,
        terms,
    );
    return (
        <Stack>
            <InlineGroup variant="roomy">
                <div className="min-w-0 max-w-xl basis-40 grow">
                    <SearchBar
                        label="Search pages"
                        value={query}
                        onChange={update}
                    />
                </div>
                {folders.size > 0 && (
                    <Button
                        size="sm"
                        className="disabled:opacity-50"
                        disabled={!!query.trim()}
                        onClick={() =>
                            setFolded(folded.size ? new Set() : folders)
                        }
                    >
                        {folded.size ? "Expand all" : "Collapse all"}
                    </Button>
                )}
            </InlineGroup>
            {drafts.length > 0 && (
                <section>
                    <SectionHeading level={2}>New drafts</SectionHeading>
                    <DraftList pages={drafts} />
                </section>
            )}
            {roots.size > 0 && (
                <section>
                    {drafts.length > 0 && (
                        <SectionHeading level={2}>Pages by path</SectionHeading>
                    )}
                    <ul className="-mx-1 overflow-x-auto px-1">
                        {[...roots.values()].map((branch) => (
                            <PageBranch
                                key={branch.path}
                                branch={branch}
                                create={create}
                                controls={
                                    query.trim()
                                        ? undefined
                                        : { folded, toggle }
                                }
                            />
                        ))}
                    </ul>
                </section>
            )}
            {discarded.length > 0 && (
                <details
                    key={query.trim() ? "search" : "all"}
                    open={terms.length > 0}
                >
                    <Text
                        as="summary"
                        variant="strong"
                        className="cursor-pointer"
                    >
                        Discarded drafts
                    </Text>
                    <Text variant="supporting">
                        Open a draft to recover it within 30 days of discarding
                        it.
                    </Text>
                    <DraftList pages={discarded} />
                </details>
            )}
            {!roots.size && !drafts.length && !discarded.length && (
                <SectionHeading level={2}>
                    {query.trim() ? "No matching pages" : "No pages yet"}
                </SectionHeading>
            )}
        </Stack>
    );
}
