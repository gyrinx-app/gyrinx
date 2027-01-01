import { useLayoutEffect, useRef, useState } from "react";
import {
    Artwork,
    Badge,
    ButtonLink,
    InlineGroup,
    Link,
    PageHeader,
    RichText,
    SectionHeading,
    Stack,
    Text,
    UserLink,
    changelogRecipe,
    type RichTextNode,
    type SvgNode,
} from "../../ui";
import type { ComponentProps } from "react";
import { DashboardTabs, type DashboardTabsProps } from "./DashboardTabs";

export type DashboardChangelogFlair = {
    text: string;
    colour: ComponentProps<typeof Badge>["color"];
    pulse: boolean;
};

export type DashboardChangelogEntry = {
    id: string;
    title: string;
    date: string;
    href: string;
    flairs: DashboardChangelogFlair[];
    body: RichTextNode[];
};

export type DashboardProps = DashboardTabsProps & {
    person: { name: string; href?: string; badge: string | null };
    patreonHref: string;
    discordHref: string;
    patreonIcon: SvgNode | null;
    discordIcon: SvgNode | null;
    changelog: {
        heading: string;
        href: string;
        empty: string;
        preview: number;
        entries: DashboardChangelogEntry[];
    };
};

const DESKTOP = "(min-width: 64rem)";

function focusedInside(root: HTMLElement) {
    const active = document.activeElement;
    if (!active || active === document.body || !root.contains(active)) {
        return null;
    }
    return active;
}

function restoreFocus(root: HTMLElement, previous: Element | null) {
    if (!previous) return;
    const entry = previous.closest("[data-home-changelog-entry]");
    if ((!entry || !(entry as HTMLElement).hidden) && root.contains(previous)) {
        if (
            document.activeElement !== previous &&
            previous instanceof HTMLElement
        ) {
            previous.focus();
        }
        return;
    }
    if (!entry || !(entry as HTMLElement).hidden) return;
    const items = [...root.querySelectorAll("[data-home-changelog-entry]")];
    for (let i = items.length - 1; i >= 0; i--) {
        if ((items[i] as HTMLElement).hidden) continue;
        const link = items[i].querySelector("a[href]");
        if (link instanceof HTMLElement) {
            link.focus();
            return;
        }
    }
    const link = root.querySelector("a[href]");
    if (link instanceof HTMLElement) link.focus();
}

function visibleCount(
    root: HTMLElement,
    gangs: HTMLElement | null,
    preview: number,
    total: number,
) {
    const items = [...root.querySelectorAll("[data-home-changelog-entry]")];
    for (let i = 0; i < items.length; i++) {
        (items[i] as HTMLElement).hidden = i >= preview;
    }
    if (!gangs || !window.matchMedia(DESKTOP).matches) {
        return Math.min(preview, total);
    }
    const budget = gangs.getBoundingClientRect().height;
    let shown = Math.min(preview, total);
    for (let i = preview; i < items.length; i++) {
        (items[i] as HTMLElement).hidden = false;
        if (root.getBoundingClientRect().height > budget + 1) {
            (items[i] as HTMLElement).hidden = true;
            break;
        }
        shown = i + 1;
    }
    return shown;
}

function BrandLink({
    href,
    label,
    icon,
}: {
    href: string;
    label: string;
    icon: SvgNode | null;
}) {
    return (
        <Link
            href={href}
            target="_blank"
            rel="noopener"
            tone="current"
            underline="none"
            aria-label={label}
        >
            {icon && <Artwork node={icon} />}
        </Link>
    );
}

function ChangelogPreview({
    changelog,
    gangs,
}: {
    changelog: DashboardProps["changelog"];
    gangs: HTMLElement | null;
}) {
    const root = useRef<HTMLElement>(null);
    const [visible, setVisible] = useState(changelog.preview);

    useLayoutEffect(() => {
        const section = root.current;
        if (!section) return;

        function fit() {
            if (!section) return;
            const previous = focusedInside(section);
            setVisible(
                visibleCount(
                    section,
                    gangs,
                    changelog.preview,
                    changelog.entries.length,
                ),
            );
            restoreFocus(section, previous);
        }

        fit();
        const media = window.matchMedia(DESKTOP);
        media.addEventListener("change", fit);
        window.addEventListener("load", fit);
        const observer =
            gangs && typeof ResizeObserver !== "undefined"
                ? new ResizeObserver(fit)
                : null;
        if (gangs && observer) observer.observe(gangs);
        return () => {
            media.removeEventListener("change", fit);
            window.removeEventListener("load", fit);
            observer?.disconnect();
        };
    }, [changelog.entries.length, changelog.preview, gangs]);

    const recipe = changelogRecipe;
    return (
        <section
            ref={root}
            className={recipe.alignedSection}
            data-home-changelog=""
        >
            <div className={recipe.alignedHeader}>
                <SectionHeading
                    level={2}
                    variant="step"
                    className={recipe.alignedHeading}
                >
                    {changelog.heading}
                </SectionHeading>
                <Link
                    href={changelog.href}
                    tone="muted"
                    className={recipe.alignedViewAll}
                >
                    View all
                    <span aria-hidden="true">&nbsp;→</span>
                </Link>
            </div>
            {changelog.entries.length ? (
                <div className={recipe.alignedList}>
                    {changelog.entries.map((entry, index) => (
                        <div
                            key={entry.id}
                            data-home-changelog-entry=""
                            hidden={index >= visible}
                            className={recipe.entry}
                        >
                            <div className={recipe.row}>
                                <SectionHeading
                                    level={3}
                                    variant="strong"
                                    className={
                                        entry.flairs.length
                                            ? `${recipe.title} flex flex-wrap items-center gap-x-3.5 gap-y-1`
                                            : recipe.title
                                    }
                                >
                                    <Link href={entry.href} tone="current">
                                        {entry.title}
                                    </Link>
                                    {entry.flairs.length > 0 && (
                                        <span className="n26-changelog-flairs -ml-1.5 inline-flex max-w-full items-center gap-2">
                                            {entry.flairs.map(
                                                (flair, flairIndex) => (
                                                    <span
                                                        key={flairIndex}
                                                        className={
                                                            flair.pulse
                                                                ? "inline-flex min-w-0 rounded-control n26-changelog-flair-pulse"
                                                                : "inline-flex min-w-0 rounded-control"
                                                        }
                                                    >
                                                        <Badge
                                                            color={flair.colour}
                                                        >
                                                            {flair.text}
                                                        </Badge>
                                                    </span>
                                                ),
                                            )}
                                        </span>
                                    )}
                                </SectionHeading>
                                {entry.date && (
                                    <span className={recipe.date}>
                                        {entry.date}
                                    </span>
                                )}
                            </div>
                            <RichText
                                content={entry.body}
                                className={recipe.summary}
                            />
                        </div>
                    ))}
                </div>
            ) : (
                <Text variant="supporting">{changelog.empty}</Text>
            )}
        </section>
    );
}

export function Dashboard(props: DashboardProps) {
    const gangs = useRef<HTMLDivElement>(null);
    const [gangsNode, setGangsNode] = useState<HTMLDivElement | null>(null);
    const badge = props.person.badge
        ? (props.badges[props.person.badge] ?? null)
        : null;

    useLayoutEffect(() => {
        setGangsNode(gangs.current);
    }, []);

    return (
        <Stack spacing="page">
            <PageHeader
                title={
                    <>
                        Hello,{" "}
                        <UserLink
                            name={props.person.name}
                            href={props.person.href}
                            badge={badge}
                            wrap
                        />
                    </>
                }
                actions={
                    <InlineGroup>
                        <BrandLink
                            href={props.patreonHref}
                            label="Gyrinx on Patreon"
                            icon={props.patreonIcon}
                        />
                        <BrandLink
                            href={props.discordHref}
                            label="Gyrinx on Discord"
                            icon={props.discordIcon}
                        />
                        <ButtonLink href={props.newGangHref} variant="primary">
                            Create gang
                        </ButtonLink>
                        <ButtonLink href={props.newCampaignHref}>
                            Set up campaign
                        </ButtonLink>
                    </InlineGroup>
                }
            />
            <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-3">
                <div
                    ref={gangs}
                    className="min-w-0 lg:col-span-2"
                    data-home-gangs=""
                >
                    <DashboardTabs {...props} />
                </div>
                <div className="min-w-0">
                    <ChangelogPreview
                        changelog={props.changelog}
                        gangs={gangsNode}
                    />
                </div>
            </div>
        </Stack>
    );
}
