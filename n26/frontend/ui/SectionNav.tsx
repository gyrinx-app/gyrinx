import { useEffect, useRef, useState } from "react";

export type SectionNavProps = {
    label: string;
    items: { id: string; label: string }[];
    className?: string;
};

function readingSection(
    nav: HTMLElement,
    items: SectionNavProps["items"],
    gutter: number,
) {
    const bar = nav.getBoundingClientRect().bottom;
    // Allow a pixel for fractional line heights at non-integer zoom.
    const edge = bar + gutter + 1;
    const requested = location.hash.slice(1);
    const height = document.documentElement.scrollHeight;
    const atEnd = height > innerHeight && scrollY + innerHeight >= height - 1;
    let current = items[0]?.id;
    let nearest = -Infinity;
    for (const { id } of items) {
        const target = document.getElementById(id);
        if (!target) continue;
        const { top, bottom } = target.getBoundingClientRect();
        // Prefer the link the reader followed for side-by-side columns or
        // when a final section cannot reach the bar. Scrolling up ends that
        // preference as soon as a different row reaches the reading edge.
        if (id === requested && atEnd && top < innerHeight && bottom > bar)
            return id;
        if (
            top <= edge &&
            (top > nearest || (top === nearest && id === requested))
        ) {
            nearest = top;
            current = id;
        }
    }
    return current;
}

/** In-page links. The browser owns scrolling, focus, deep links and Back. */
export function SectionNav({ label, items, className = "" }: SectionNavProps) {
    const root = useRef<HTMLElement>(null);
    const [current, setCurrent] = useState(items[0]?.id);
    useEffect(() => {
        const nav = root.current;
        if (!nav) return;
        const page = nav.closest<HTMLElement>(".n26-section-page");
        let gutter = 0;
        const update = () => setCurrent(readingSection(nav, items, gutter));
        const measure = () => {
            gutter =
                parseFloat(
                    getComputedStyle(document.documentElement).fontSize,
                ) || 16;
            page?.style.setProperty(
                "--n26-section-height",
                nav.offsetHeight + "px",
            );
            update();
        };
        const observer =
            typeof ResizeObserver === "undefined"
                ? null
                : new ResizeObserver(measure);
        observer?.observe(nav);
        if (page) observer?.observe(page);
        measure();
        window.addEventListener("scroll", update, { passive: true });
        window.addEventListener("hashchange", update);
        return () => {
            window.removeEventListener("scroll", update);
            window.removeEventListener("hashchange", update);
            observer?.disconnect();
            page?.style.removeProperty("--n26-section-height");
        };
    }, [items]);

    return (
        <nav
            ref={root}
            aria-label={label}
            className={`n26-section-nav ${className}`.trim()}
        >
            {items.map(({ id, label }) => (
                <a
                    key={id}
                    href={`#${id}`}
                    onClick={(event) => {
                        // WebKit can match :focus-visible after a tap. Keep native
                        // fragment focus, but only show the brief highlight.
                        const target = document.getElementById(id);
                        if (!target) return;
                        const pointer =
                            event.detail > 0 ||
                            Boolean(
                                (event.nativeEvent as PointerEvent).pointerType,
                            );
                        target.toggleAttribute("data-pointer-jump", pointer);
                        if (pointer)
                            target.addEventListener(
                                "blur",
                                () =>
                                    target.removeAttribute("data-pointer-jump"),
                                { once: true },
                            );
                    }}
                    className="focus-ring"
                    aria-current={id === current ? "location" : undefined}
                >
                    {label}
                </a>
            ))}
        </nav>
    );
}
