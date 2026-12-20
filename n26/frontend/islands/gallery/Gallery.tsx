import {
    useEffect,
    useId,
    useRef,
    useState,
    type MouseEvent as ReactMouseEvent,
} from "react";
import { QUERY_CHANGE, useQuerySearch } from "../../runtime/useQueryHref";
import {
    Button,
    Icon,
    Link,
    NativeSelect,
    SectionHeading,
    Stack,
    Text,
} from "../../ui";

type Example = {
    slug: string;
    title: string;
    preview: string;
    source: string;
    implementation: "React" | "Cotton";
};

type Entry = {
    name: string;
    implementation?: "Cotton" | "React" | "";
    href: string;
    variants?: string;
    document?: string | null;
    showTitle?: boolean;
    fullWidth?: boolean;
    examples: Example[];
};

type Group = {
    heading: string;
    anchor: string;
} & (
    | { entries: Entry[]; panels?: boolean }
    | { pairs: [Entry, Entry][]; href: string; total: number }
);

export type GalleryProps = {
    groups: Group[];
    single?: boolean;
};

function plainClick(event: MouseEvent | ReactMouseEvent) {
    return (
        event.button === 0 &&
        !event.ctrlKey &&
        !event.metaKey &&
        !event.shiftKey &&
        !event.altKey
    );
}

function exampleAnchor(entry: Entry) {
    const id = `example:${entry.name}`;
    return entry.showTitle || entry.implementation
        ? `${id}:${entry.examples[0].slug}`
        : id;
}

function rememberExample(event: ReactMouseEvent) {
    if (
        event.defaultPrevented ||
        !plainClick(event) ||
        !(event.target instanceof Element)
    )
        return;
    const link = event.target.closest<HTMLAnchorElement>("a[href]");
    if (!link || (link.target && link.target !== "_self")) return;
    const card = link.closest<HTMLElement>('[id^="example:"]');
    if (!card) return;

    // A shared URL keeps the example. Only this history entry keeps its offset.
    const galleryReturn = {
        anchor: card.id,
        top: card.getBoundingClientRect().top,
    };
    history.replaceState(
        { ...history.state, galleryReturn },
        "",
        `#${card.id}`,
    );
}

// Each example has its own IDs, form, viewport and island lifecycle. Measure
// the content, not the document, so a shorter state can shrink the frame too.
function Preview({
    title,
    src,
    html,
    focused,
}: {
    title: string;
    src: string;
    html?: string;
    focused: boolean;
}) {
    const id = useId();
    const [expanded, setExpanded] = useState(false);
    const [clipped, setClipped] = useState(false);
    const dispose = useRef<() => void>(undefined);
    useEffect(() => () => dispose.current?.(), []);

    function measure(frame: HTMLIFrameElement) {
        dispose.current?.();
        const doc = frame.contentDocument;
        const sample = doc?.querySelector<HTMLElement>(
            "[data-gallery-example]",
        );
        if (!doc || !sample) return;

        const keepForm = (event: Event) => event.preventDefault();
        const keepLink = (event: MouseEvent) => {
            if (!plainClick(event)) return;
            const link = (event.target as Element).closest<HTMLAnchorElement>(
                "a[href]",
            );
            if (
                link &&
                (!link.target ||
                    ["_self", "_parent", "_top"].includes(link.target))
            ) {
                event.preventDefault();
            }
        };
        // Cancel before the shared busy handlers run. No navigation follows
        // a sample action to release a pending control.
        doc.addEventListener("submit", keepForm, true);
        doc.addEventListener("click", keepLink, true);
        const syncTheme = () => {
            doc.documentElement.classList.toggle(
                "dark",
                document.documentElement.classList.contains("dark"),
            );
        };
        syncTheme();
        const theme = new MutationObserver(syncTheme);
        theme.observe(document.documentElement, { attributeFilter: ["class"] });
        // Fixed overlays do not contribute to the sample's measured height.
        // Cotton dialogs toggle aria-modal. Drawers keep it while hidden, so
        // observe their size too and count only those with a rendered box.
        const modal = '[aria-modal="true"]';
        const resize = () => {
            const open =
                doc.querySelector(
                    '[aria-expanded="true"], dialog[open], :popover-open',
                ) ||
                Array.from(doc.querySelectorAll(modal)).some(
                    (element) => element.getClientRects().length > 0,
                );
            const height = String(sample.offsetHeight);
            if (frame.height !== height) frame.height = height;
            frame.classList.toggle("min-h-96", Boolean(open));
            frame.classList.toggle("min-h-20", !open);
            if (!focused) setClipped(sample.offsetHeight > frame.clientHeight);
        };
        // Changing the frame height also resizes its fixed drawer. Defer
        // those writes until the current observer delivery has finished.
        let pending = 0;
        const size = new ResizeObserver(() => {
            cancelAnimationFrame(pending);
            pending = requestAnimationFrame(resize);
        });
        size.observe(sample);
        size.observe(frame);
        const watchOverlays = () => {
            doc.querySelectorAll(modal).forEach((element) =>
                size.observe(element),
            );
            resize();
        };
        watchOverlays();
        const overlays = new MutationObserver(watchOverlays);
        overlays.observe(doc.body, {
            subtree: true,
            attributeFilter: ["aria-expanded", "aria-modal", "open"],
        });
        doc.addEventListener("toggle", resize, true);
        dispose.current = () => {
            size.disconnect();
            cancelAnimationFrame(pending);
            overlays.disconnect();
            doc.removeEventListener("toggle", resize, true);
            doc.removeEventListener("submit", keepForm, true);
            doc.removeEventListener("click", keepLink, true);
            theme.disconnect();
        };
    }

    return (
        <>
            {!focused && (clipped || expanded) && (
                <div className="border-b border-box-border bg-surface px-3 py-1">
                    <Button
                        type="button"
                        variant="subtle"
                        size="xs"
                        aria-controls={id}
                        aria-expanded={expanded}
                        onClick={() => setExpanded(!expanded)}
                    >
                        {expanded ? "Reduce height" : "Show full example"}
                    </Button>
                </div>
            )}
            <iframe
                id={id}
                data-full={focused || expanded ? "" : undefined}
                className="block max-h-screen min-h-20 w-full rounded-b-box data-full:max-h-none"
                title={title}
                loading="lazy"
                src={html ? undefined : src}
                srcDoc={html}
                onLoad={(event) => measure(event.currentTarget)}
            />
        </>
    );
}

function ExampleCard({
    entry,
    level,
    query,
}: {
    entry: Entry;
    level: 2 | 3 | 4;
    query?: URLSearchParams;
}) {
    const multiple = entry.examples.length > 1;
    const key = `example.${entry.name}`;
    const selected = query?.get(key);
    const example =
        entry.examples.find((item) => item.slug === selected) ??
        entry.examples[0];
    if (!example) {
        return (
            <article className="min-w-0 space-y-2 rounded-box border border-box-border p-4">
                <SectionHeading level={level} variant="compact">
                    <Link href={entry.href}>{entry.name}</Link>
                </SectionHeading>
                <Text variant="small">No examples yet.</Text>
            </article>
        );
    }
    function select(slug: string) {
        const url = new URL(window.location.href);
        if (slug === entry.examples[0].slug) url.searchParams.delete(key);
        else url.searchParams.set(key, slug);
        url.hash = exampleAnchor(entry);
        history.replaceState(history.state, "", url);
        window.dispatchEvent(new Event(QUERY_CHANGE));
    }

    const title = [entry.name, example.title, entry.implementation]
        .filter(Boolean)
        .join(" · ");
    const codeLabel = entry.implementation
        ? "Code"
        : `${example.implementation} code`;
    return (
        <article
            id={entry.implementation ? undefined : exampleAnchor(entry)}
            tabIndex={entry.implementation ? undefined : -1}
            data-paired={entry.implementation || undefined}
            data-wide={
                entry.fullWidth && !entry.implementation ? "" : undefined
            }
            className="min-w-0 scroll-mt-20 rounded-box border border-box-border data-wide:col-span-full md:data-paired:row-span-2 md:data-paired:grid md:data-paired:grid-rows-subgrid lg:scroll-mt-6"
        >
            <div className="space-y-1.5 rounded-t-box border-b border-box-border bg-surface px-4 py-2">
                <div className="flex flex-wrap items-center gap-x-3">
                    <SectionHeading
                        level={level}
                        variant="compact"
                        className="min-w-0 break-words py-1"
                    >
                        <Link
                            tone="current"
                            href={entry.href}
                            aria-label={
                                entry.implementation ? title : undefined
                            }
                        >
                            {entry.implementation ||
                                (entry.showTitle ? example.title : entry.name)}
                        </Link>
                    </SectionHeading>
                    <Text
                        as="span"
                        variant="small"
                        className="ml-auto flex shrink-0 items-center gap-3"
                    >
                        {multiple && (
                            <Link
                                href={entry.variants}
                                tone="muted"
                                aria-label={`All ${entry.examples.length} examples for ${entry.name}`}
                                className="py-1"
                            >
                                All {entry.examples.length}
                            </Link>
                        )}
                        <Link
                            tone="muted"
                            href={example.source}
                            aria-label={`${codeLabel} for ${title}`}
                            className="py-1"
                        >
                            {codeLabel}
                        </Link>
                        <Link
                            href={example.preview}
                            tone="muted"
                            className="-mx-1 p-1"
                            aria-label={`Open ${title} at full width`}
                            title="Open at full width"
                        >
                            <Icon name="external-link" className="size-4" />
                        </Link>
                    </Text>
                </div>
                {multiple ? (
                    <NativeSelect
                        aria-label={`Example for ${entry.name}`}
                        controlSize="sm"
                        className="min-w-0"
                        value={example.slug}
                        onChange={(event) => select(event.target.value)}
                    >
                        {entry.examples.map((item) => (
                            <option key={item.slug} value={item.slug}>
                                {item.title}
                            </option>
                        ))}
                    </NativeSelect>
                ) : (
                    !entry.implementation &&
                    !entry.showTitle && (
                        <Text
                            variant="small"
                            className="flex min-h-9 min-w-0 items-center break-words"
                        >
                            {example.title}
                        </Text>
                    )
                )}
            </div>
            <Preview
                key={example.preview}
                title={title}
                src={example.preview}
                focused={Boolean(entry.showTitle || entry.implementation)}
                html={
                    example === entry.examples[0]
                        ? (entry.document ?? undefined)
                        : undefined
                }
            />
        </article>
    );
}

export function Gallery({ groups, single }: GalleryProps) {
    const gallery = useRef<HTMLDivElement>(null);
    const query = new URLSearchParams(useQuerySearch());

    // Frames above the destination change height as they load.
    // Keep it in place until the reader takes over.
    useEffect(() => {
        // The reader may already be using the catalogue before this island mounts.
        if (document.activeElement !== document.body) return;
        const anchor = window.location.hash.slice(1);
        if (
            !anchor.startsWith("example:") &&
            !groups.some((group) => group.anchor === anchor)
        )
            return;
        const target = document.getElementById(anchor);
        if (!target || !gallery.current?.contains(target)) return;

        target.focus({ preventScroll: true });
        const saved = history.state?.galleryReturn;
        const observer = new ResizeObserver(() => {
            if (saved?.anchor === anchor) {
                window.scrollBy(
                    0,
                    target.getBoundingClientRect().top - saved.top,
                );
            } else target.scrollIntoView();
        });
        observer.observe(gallery.current);
        const events = new AbortController();
        const stop = () => {
            observer.disconnect();
            events.abort();
        };
        for (const event of [
            "wheel",
            "pointerdown",
            "keydown",
            "hashchange",
            "blur",
        ]) {
            window.addEventListener(event, stop, { signal: events.signal });
        }
        return stop;
    }, [groups]);

    return (
        <Stack spacing="page" ref={gallery} onClick={rememberExample}>
            {groups.map((group) => (
                <section
                    key={group.anchor}
                    id={group.anchor}
                    tabIndex={-1}
                    className="scroll-mt-20 space-y-3 lg:scroll-mt-6"
                >
                    {"pairs" in group ? (
                        <>
                            {!single && (
                                <div className="flex flex-wrap items-baseline gap-x-3">
                                    <SectionHeading level={2}>
                                        <Link href={group.href} tone="current">
                                            {group.heading}
                                        </Link>
                                    </SectionHeading>
                                    <Text as="span" variant="supporting">
                                        {group.pairs.length} of {group.total}{" "}
                                        paired
                                    </Text>
                                </div>
                            )}
                            <Stack spacing="generous">
                                {group.pairs.map(([react, cotton]) => (
                                    <div
                                        key={react.examples[0].preview}
                                        role="group"
                                        id={exampleAnchor(react)}
                                        tabIndex={-1}
                                        aria-label={react.examples[0].title}
                                        className="grid scroll-mt-20 grid-cols-1 gap-2 md:grid-cols-2 md:gap-x-4 md:gap-y-0 lg:scroll-mt-6"
                                    >
                                        <SectionHeading
                                            level={single ? 2 : 3}
                                            variant="compact"
                                            className="md:col-span-2 md:pb-2"
                                        >
                                            {react.examples[0].title}
                                        </SectionHeading>
                                        <ExampleCard
                                            entry={react}
                                            level={single ? 3 : 4}
                                        />
                                        <ExampleCard
                                            entry={cotton}
                                            level={single ? 3 : 4}
                                        />
                                    </div>
                                ))}
                            </Stack>
                        </>
                    ) : (
                        <>
                            {!single && (
                                <SectionHeading level={2}>
                                    {group.heading}
                                </SectionHeading>
                            )}
                            <div
                                className={
                                    group.panels
                                        ? "grid grid-cols-[repeat(auto-fit,minmax(min(100%,26rem),1fr))] items-start gap-4"
                                        : "grid grid-cols-[repeat(auto-fill,minmax(min(100%,19rem),1fr))] items-start gap-4"
                                }
                            >
                                {group.entries.map((entry) => (
                                    <ExampleCard
                                        key={
                                            entry.examples[0]?.preview ??
                                            entry.href
                                        }
                                        level={single ? 2 : 3}
                                        entry={entry}
                                        query={query}
                                    />
                                ))}
                            </div>
                        </>
                    )}
                </section>
            ))}
        </Stack>
    );
}
