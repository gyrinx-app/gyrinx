import { useLayoutEffect } from "react";
import {
    Breadcrumbs,
    PageFrame,
    RichText,
    navlistSidebarRecipe,
    type RichTextNode,
} from "../../ui";

type ContentsEntry = {
    title: string;
    slug: string;
    children: ContentsEntry[];
};

export type AuthoringDocProps = {
    title: string;
    indexHref: string;
    docsHref: string;
    contents: ContentsEntry[];
    document: RichTextNode[];
};

function ContentsList({ entries }: { entries: ContentsEntry[] }) {
    return (
        <nav
            aria-label="Contents"
            data-navlist=""
            className={`${navlistSidebarRecipe.nav} sticky top-24`}
        >
            {entries.flatMap((entry) => [
                <a
                    key={entry.slug}
                    href={`#${entry.slug}`}
                    className={navlistSidebarRecipe.item}
                >
                    <span className={navlistSidebarRecipe.label}>
                        {entry.title}
                    </span>
                </a>,
                ...entry.children.map((child) => (
                    <a
                        key={child.slug}
                        href={`#${child.slug}`}
                        className={navlistSidebarRecipe.item}
                    >
                        <span className={navlistSidebarRecipe.label}>
                            {child.title}
                        </span>
                    </a>
                )),
            ])}
        </nav>
    );
}

function revealHashTarget() {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (id) document.getElementById(id)?.scrollIntoView();
}

export function AuthoringDoc(props: AuthoringDocProps) {
    useLayoutEffect(revealHashTarget, []);
    const hasContents = props.contents.length > 0;
    return (
        <PageFrame
            title={props.title}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        {
                            label: "Content management",
                            href: props.indexHref,
                        },
                        { label: "Documentation", href: props.docsHref },
                        { label: props.title },
                    ]}
                />
            }
        >
            <div
                className={
                    hasContents
                        ? "mt-6 grid items-start gap-8 lg:grid-cols-[15rem_minmax(0,1fr)]"
                        : "mt-6"
                }
            >
                {hasContents && (
                    <aside className="hidden lg:block">
                        <ContentsList entries={props.contents} />
                    </aside>
                )}
                <RichText content={props.document} className="rich-text" />
            </div>
        </PageFrame>
    );
}
