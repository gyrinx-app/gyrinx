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
    access: "Signed in" | "Groups" | "Public";
    edited: string | null;
    custom: boolean;
    settings?: string;
};
export type DirectoryProps = { pages: Page[]; create?: string | null };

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

function pageTree(pages: Page[], query: string) {
    const terms = query.toLowerCase().split(/\s+/);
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
            const text = (branch.page?.label + " " + path).toLowerCase();
            if (
                !branch.children.size &&
                !(branch.page && terms.every((term) => text.includes(term)))
            )
                branches.delete(path);
        }
    }
    if (query) filter(roots);
    return { roots, folders };
}

function PageActions({ page, create }: { page: Page; create?: string | null }) {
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
                label={"Actions for " + page.label}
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
    const label = page?.label || path;
    const badges =
        page && (page.custom || page.access !== "Public") ? (
            <div className="flex flex-wrap items-center gap-1">
                {page.custom && <Badge color="ink">Admin</Badge>}
                {page.access !== "Public" && <Badge>{page.access}</Badge>}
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
                                        {page.label}
                                    </Text>
                                </Link>
                                <Text
                                    variant="supporting"
                                    className="wrap-anywhere"
                                >
                                    {path}
                                </Text>
                                {badges && (
                                    <div className="mt-1 sm:hidden">
                                        {badges}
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
    const { roots, folders } = pageTree(pages, query.trim());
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
            {roots.size ? (
                <ul className="-mx-1 overflow-x-auto px-1">
                    {[...roots.values()].map((branch) => (
                        <PageBranch
                            key={branch.path}
                            branch={branch}
                            create={create}
                            controls={
                                query.trim() ? undefined : { folded, toggle }
                            }
                        />
                    ))}
                </ul>
            ) : (
                <SectionHeading level={2}>
                    {query.trim() ? "No matching pages" : "No pages yet"}
                </SectionHeading>
            )}
        </Stack>
    );
}
