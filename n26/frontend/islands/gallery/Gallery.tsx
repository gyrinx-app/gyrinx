import { useEffect, useRef, useState } from "react";
import {
    Icon,
    Link,
    NativeSelect,
    SectionHeading,
    Stack,
    Text,
} from "../../ui";

type Example = {
    title: string;
    preview: string;
    source: string;
};

type Entry = {
    name: string;
    implementation?: "Cotton" | "React" | "";
    href: string;
    variants?: string;
    document?: string | null;
    showTitle?: boolean;
    examples: Example[];
};

type Group = {
    heading: string;
    anchor: string;
} & (
    | { entries: Entry[] }
    | { pairs: [Entry, Entry][]; href: string; total: number }
);

export type GalleryProps = {
    groups: Group[];
    single?: boolean;
};

// Each example has its own IDs, form, viewport and island lifecycle. Measure
// the content, not the document, so a shorter state can shrink the frame too.
function Preview({
    title,
    src,
    html,
}: {
    title: string;
    src: string;
    html?: string;
}) {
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
            if (
                event.button !== 0 ||
                event.ctrlKey ||
                event.metaKey ||
                event.shiftKey ||
                event.altKey
            )
                return;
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
        // Fixed menus do not contribute to the sample's measured height.
        // Leave space below the trigger while the menu is open.
        const resize = () => {
            const open = doc.querySelector(
                '[aria-expanded="true"], dialog[open], :popover-open',
            );
            frame.height = String(sample.offsetHeight);
            frame.classList.toggle("min-h-96", Boolean(open));
            frame.classList.toggle("min-h-20", !open);
        };
        const size = new ResizeObserver(resize);
        size.observe(sample);
        const overlays = new MutationObserver(resize);
        overlays.observe(doc.body, {
            subtree: true,
            attributeFilter: ["aria-expanded", "open"],
        });
        doc.addEventListener("toggle", resize, true);
        dispose.current = () => {
            size.disconnect();
            overlays.disconnect();
            doc.removeEventListener("toggle", resize, true);
            doc.removeEventListener("submit", keepForm, true);
            doc.removeEventListener("click", keepLink, true);
            theme.disconnect();
        };
    }

    return (
        <iframe
            className="block max-h-[32rem] min-h-20 w-full rounded-b-box"
            title={title}
            loading="lazy"
            src={html ? undefined : src}
            srcDoc={html}
            onLoad={(event) => measure(event.currentTarget)}
        />
    );
}

function ExampleCard({ entry, level }: { entry: Entry; level: 2 | 3 | 4 }) {
    const [selected, setSelected] = useState(0);
    const example = entry.examples[selected];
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
    const title = [entry.name, example.title, entry.implementation]
        .filter(Boolean)
        .join(" · ");
    const multiple = entry.examples.length > 1;
    return (
        <article
            data-paired={entry.implementation || undefined}
            className="min-w-0 rounded-box border border-box-border md:data-paired:row-span-2 md:data-paired:grid md:data-paired:grid-rows-subgrid"
        >
            <div className="space-y-1.5 rounded-t-box border-b border-box-border bg-surface px-4 py-2">
                <div className="flex items-center gap-3">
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
                            aria-label={`Code for ${title}`}
                            className="py-1"
                        >
                            Code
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
                        value={selected}
                        onChange={(event) =>
                            setSelected(event.target.selectedIndex)
                        }
                    >
                        {entry.examples.map((item, index) => (
                            <option key={item.preview} value={index}>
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
                html={
                    selected === 0 ? (entry.document ?? undefined) : undefined
                }
            />
        </article>
    );
}

export function Gallery({ groups, single }: GalleryProps) {
    return (
        <Stack spacing="page">
            {groups.map((group) => (
                <section
                    key={group.anchor}
                    id={group.anchor}
                    className="scroll-mt-20 space-y-3"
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
                                {group.pairs.map(([cotton, react]) => (
                                    <div
                                        key={cotton.examples[0].preview}
                                        role="group"
                                        aria-label={cotton.examples[0].title}
                                        className="grid grid-cols-1 gap-2 md:grid-cols-2 md:gap-x-4 md:gap-y-0"
                                    >
                                        <SectionHeading
                                            level={single ? 2 : 3}
                                            variant="compact"
                                            className="md:col-span-2 md:pb-2"
                                        >
                                            {cotton.examples[0].title}
                                        </SectionHeading>
                                        <ExampleCard
                                            entry={cotton}
                                            level={single ? 3 : 4}
                                        />
                                        <ExampleCard
                                            entry={react}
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
                            <div className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,19rem),1fr))] gap-4">
                                {group.entries.map((entry) => (
                                    <ExampleCard
                                        key={
                                            entry.examples[0]?.preview ??
                                            entry.href
                                        }
                                        level={single ? 2 : 3}
                                        entry={entry}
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
