import cotton from "../generated/cotton.json";

const recipe = cotton.pagination;

export type PaginationData = {
    previous: string;
    next: string;
    label: string;
    numbers: Array<{
        elided: boolean;
        label?: number;
        href?: string;
        current?: boolean;
    }>;
};

function Chevron({ direction }: { direction: "previous" | "next" }) {
    return (
        <svg
            className={recipe.icon}
            fill="none"
            viewBox="0 0 24 24"
            strokeWidth="1.5"
            stroke="currentColor"
            aria-hidden="true"
        >
            <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d={
                    direction === "previous"
                        ? recipe.previousPath
                        : recipe.nextPath
                }
            />
        </svg>
    );
}

function Step({
    href,
    label,
    direction,
}: {
    href: string;
    label: string;
    direction: "previous" | "next";
}) {
    const off = !href;
    return (
        <li>
            <a
                href={off ? "#" : href}
                aria-label={label}
                aria-disabled={off || undefined}
                tabIndex={off ? -1 : undefined}
                className={off ? recipe.disabled : recipe.previous}
                onClick={
                    off
                        ? (event) => {
                              event.preventDefault();
                          }
                        : undefined
                }
            >
                <Chevron direction={direction} />
            </a>
        </li>
    );
}

/** The kit pager: elided numbers, disabled ends, and the page count. */
export function Pagination({ pages }: { pages: PaginationData }) {
    return (
        <div className="flex flex-wrap items-center justify-between gap-3">
            <nav aria-label="Pagination" className={recipe.nav}>
                <ul className={recipe.list}>
                    <Step
                        href={pages.previous}
                        label="Previous page"
                        direction="previous"
                    />
                    {pages.numbers.map((number, index) =>
                        number.elided ? (
                            <li key={`gap-${index}`}>
                                <span className={recipe.ellipsis}>…</span>
                            </li>
                        ) : (
                            <li key={number.label}>
                                <a
                                    href={
                                        number.current || !number.href
                                            ? "#"
                                            : number.href
                                    }
                                    aria-current={
                                        number.current ? "page" : undefined
                                    }
                                    className={
                                        number.current
                                            ? recipe.current
                                            : recipe.idle
                                    }
                                >
                                    {number.label}
                                </a>
                            </li>
                        ),
                    )}
                    <Step
                        href={pages.next}
                        label="Next page"
                        direction="next"
                    />
                </ul>
            </nav>
            {pages.label && <p className="text-sm text-muted">{pages.label}</p>}
        </div>
    );
}
