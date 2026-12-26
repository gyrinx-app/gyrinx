import { useState } from "react";
import {
    Badge,
    Button,
    Card,
    Icon,
    Link,
    PageFrame,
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
};
export type DirectoryProps = { pages: Page[] };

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
        if (ancestor) ancestor.folder = true;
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
    return roots;
}

function PageBranch({
    branch,
    controls,
    depth = 0,
}: {
    branch: Branch;
    controls?: { folded: Set<string>; toggle: (path: string) => void };
    depth?: number;
}) {
    const { page, path, children, folder } = branch;
    const open = children.size > 0 && !controls?.folded.has(path);
    const label = page?.label || path;
    return (
        <li>
            <div className="flex items-center gap-1 px-2 hover:bg-ink-50 dark:hover:bg-ink-800">
                <div className="flex w-9 shrink-0 justify-center">
                    {folder ? (
                        <Button
                            size="sm"
                            variant="ghost"
                            aria-expanded={open}
                            aria-label={
                                (open ? "Collapse " : "Expand ") + label
                            }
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
                        className="size-4 shrink-0 opacity-70"
                    />
                    {page ? (
                        <>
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
                                    {path}
                                </Text>
                            </div>
                            <div className="flex shrink-0 flex-col items-end gap-1 sm:flex-row sm:items-center sm:gap-3">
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
            </div>
            {open && (
                <ul
                    className={
                        depth < 5
                            ? "ml-4 border-l border-box-border sm:ml-6"
                            : undefined
                    }
                >
                    {[...children.values()].map((child) => (
                        <PageBranch
                            key={child.path}
                            branch={child}
                            depth={depth + 1}
                            controls={controls}
                        />
                    ))}
                </ul>
            )}
        </li>
    );
}

export function PageDirectory({ pages }: DirectoryProps) {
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
    const roots = pageTree(pages, query.trim());
    return (
        <div className="mx-auto max-w-4xl">
            <PageFrame title="Pages" breadcrumb={null}>
                <SearchBar
                    label="Search by title or path"
                    value={query}
                    onChange={update}
                />
                {roots.size ? (
                    <Card flush>
                        <ul className="divide-y divide-box-border">
                            {[...roots.values()].map((branch) => (
                                <PageBranch
                                    key={branch.path}
                                    branch={branch}
                                    controls={
                                        query.trim()
                                            ? undefined
                                            : { folded, toggle }
                                    }
                                />
                            ))}
                        </ul>
                    </Card>
                ) : (
                    <Card>
                        <SectionHeading level={2}>
                            No matching pages
                        </SectionHeading>
                    </Card>
                )}
            </PageFrame>
        </div>
    );
}
