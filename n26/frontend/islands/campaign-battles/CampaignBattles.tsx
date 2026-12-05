import type { ComponentProps } from "react";
import {
    Artwork,
    Breadcrumbs,
    Button,
    ColorSwatch,
    Field,
    Icon,
    InlineGroup,
    Link,
    NativeSelect,
    PageFrame,
    Pagination,
    Text,
    UserLink,
    type PaginationData,
} from "../../ui";

type Crumb = { label: string; href?: string };

type ChoiceField = {
    id: string;
    name: string;
    label: string;
    value: string;
    errors: string[];
    options: Array<{ value: string; label: string }>;
};

type Heading = {
    label: string;
    href: string;
    state: "" | "ascending" | "descending";
};

type Person = ComponentProps<typeof UserLink>;

type ActiveGang = {
    id: string;
    name: string;
    colour: string;
    typeName: string;
    starting: number | null;
    won: boolean;
    owner: Person | null;
};

type ActiveLine = {
    href: string;
    title: string;
    result: string;
    date: string;
    dateIso: string;
    gangs: ActiveGang[];
    stake: { name: string; kind: string; awardedTo: string } | null;
};

type ActiveProps = {
    listing: "active";
    title: string;
    lead: string;
    breadcrumbs: Crumb[];
    action: string;
    clearHref: string;
    narrowed: boolean;
    summary: string;
    sort: ChoiceField;
    gang: ChoiceField;
    headings: Heading[];
    lines: ActiveLine[];
    empty: string;
};

type ArchivedLine = {
    href: string;
    title: string;
    result: string;
    date: string;
    dateIso: string;
    gangs: string;
};

type ArchivedProps = {
    listing: "archived";
    title: string;
    lead: string;
    intro: string;
    breadcrumbs: Crumb[];
    lines: ArchivedLine[];
    empty: string;
    pages: PaginationData | null;
};

export type CampaignBattlesProps = ActiveProps | ArchivedProps;

const columns =
    "md:grid-cols-[minmax(0,1.2fr)_minmax(0,1.8fr)_minmax(0,1fr)_minmax(0,1.2fr)_6.5rem]";

function Trail({ items }: { items: Crumb[] }) {
    return (
        <Breadcrumbs
            items={items.map((crumb) => ({
                label: crumb.label,
                href: crumb.href,
            }))}
        />
    );
}

function Choice({ field }: { field: ChoiceField }) {
    return (
        <Field label={field.label} htmlFor={field.id} errors={field.errors}>
            <NativeSelect
                id={field.id}
                name={field.name}
                defaultValue={field.value}
            >
                {field.options.map((option) => (
                    <option key={option.value || "blank"} value={option.value}>
                        {option.label}
                    </option>
                ))}
            </NativeSelect>
        </Field>
    );
}

function Owner({
    person,
    accent = false,
}: {
    person: Person | null;
    accent?: boolean;
}) {
    if (!person) return <Text variant="muted">—</Text>;
    // The player column uses the accent name. A name inside gang detail
    // stays in that line's colour.
    const body =
        accent && person.href ? (
            <>
                <Link href={person.href}>{person.name}</Link>
                {person.badge && (
                    <span
                        role="img"
                        aria-label={person.badge.label}
                        title={person.badge.label}
                    >
                        <Artwork node={person.badge.svg} />
                    </span>
                )}
            </>
        ) : (
            <UserLink {...person} />
        );
    return <span className="relative">{body}</span>;
}

function GangRow({ gang }: { gang: ActiveGang }) {
    return (
        <li className="md:col-span-2 md:grid md:grid-cols-subgrid">
            <div className="flex min-w-0 flex-wrap items-baseline gap-x-2">
                <Text as="span" variant="small">
                    <Text as="span" variant="emphasis">
                        <ColorSwatch color={gang.colour} />
                        {gang.name}
                        {gang.won && (
                            <Icon
                                name="trophy"
                                label="Winner"
                                strokeWidth={2}
                                tone="accent"
                                className="inline-block size-4 align-[-0.15em]"
                            />
                        )}
                    </Text>
                </Text>
                <Text as="span" variant="caption">
                    {gang.typeName}
                    {gang.starting != null && ` · ${gang.starting} starting`}
                    {gang.owner && (
                        <span className="md:hidden">
                            {" · "}
                            <Owner person={gang.owner} />
                        </span>
                    )}
                </Text>
            </div>
            <div className="hidden min-w-0 md:block">
                <Owner person={gang.owner} accent />
            </div>
        </li>
    );
}

function ActiveRow({ line }: { line: ActiveLine }) {
    return (
        <li
            className={`relative grid grid-cols-1 gap-3 px-4 py-3 hover:bg-ink-500/5 md:grid ${columns} md:gap-4`}
        >
            <div className="min-w-0">
                <Link href={line.href} className="n26-row-link">
                    <Text as="span" variant="emphasis">
                        {line.title}
                    </Text>
                </Link>
                <Text variant="caption">
                    <span className="md:hidden">
                        <time dateTime={line.dateIso}>{line.date}</time>
                        {" · "}
                    </span>
                    {line.result}
                </Text>
            </div>
            {/* Subgrid keeps each gang beside its owner on wider screens. */}
            <div className="min-w-0 md:col-span-2 md:grid md:grid-cols-subgrid">
                <Text as="p" variant="caption" className="mb-1 md:hidden">
                    <Text as="span" variant="emphasis">
                        Gangs
                    </Text>
                </Text>
                <ul className="md:col-span-2 md:grid md:grid-cols-subgrid md:gap-y-1 space-y-1">
                    {line.gangs.length === 0 ? (
                        <li className="md:col-span-2">
                            <Text variant="muted">No gangs named</Text>
                        </li>
                    ) : (
                        line.gangs.map((gang) => (
                            <GangRow key={gang.id} gang={gang} />
                        ))
                    )}
                </ul>
            </div>
            <div className="min-w-0">
                <Text as="p" variant="caption" className="mb-1 md:hidden">
                    <Text as="span" variant="emphasis">
                        Stake
                    </Text>
                </Text>
                {line.stake ? (
                    <>
                        <Text variant="small">
                            <Text as="span" variant="emphasis">
                                {line.stake.name}
                            </Text>
                        </Text>
                        <Text variant="caption">
                            {line.stake.kind}
                            {line.stake.awardedTo
                                ? ` · to ${line.stake.awardedTo}`
                                : ""}
                        </Text>
                    </>
                ) : (
                    <Text variant="muted">—</Text>
                )}
            </div>
            <div className="hidden tabular-nums md:block">
                <Text as="time" variant="small" dateTime={line.dateIso}>
                    {line.date}
                </Text>
            </div>
        </li>
    );
}

function ActiveBattles(props: ActiveProps) {
    return (
        <PageFrame
            className="flex w-full flex-col gap-6"
            title={props.title}
            lead={props.lead}
            breadcrumb={<Trail items={props.breadcrumbs} />}
        >
            <form
                method="get"
                action={props.action}
                className="flex flex-col gap-4"
            >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:max-w-2xl">
                    <Choice field={props.sort} />
                    <Choice field={props.gang} />
                </div>
                <InlineGroup variant="roomy">
                    <Button type="submit" size="sm">
                        Apply
                    </Button>
                    {props.narrowed && (
                        <Text as="span" variant="small">
                            <Link href={props.clearHref}>Clear</Link>
                        </Text>
                    )}
                    <Text variant="supporting">{props.summary}</Text>
                </InlineGroup>
            </form>
            {props.lines.length > 0 ? (
                <div className="border border-box-border bg-surface">
                    <div
                        className={`hidden gap-4 border-b border-box-border px-4 py-2 md:grid ${columns}`}
                    >
                        {props.headings.map((heading) => (
                            <Link
                                key={heading.label}
                                href={heading.href}
                                tone={heading.state ? "current" : "muted"}
                                aria-current={
                                    heading.state ? "true" : undefined
                                }
                            >
                                <Text
                                    as="span"
                                    variant={
                                        heading.state
                                            ? "fine-strong"
                                            : "caption"
                                    }
                                >
                                    <Text as="span" variant="emphasis">
                                        {heading.label}
                                        {heading.state === "descending" && (
                                            <span aria-label="sorted descending">
                                                {" "}
                                                ↓
                                            </span>
                                        )}
                                        {heading.state === "ascending" && (
                                            <span aria-label="sorted ascending">
                                                {" "}
                                                ↑
                                            </span>
                                        )}
                                    </Text>
                                </Text>
                            </Link>
                        ))}
                    </div>
                    <ul className="divide-y divide-box-border">
                        {props.lines.map((line) => (
                            <ActiveRow key={line.href} line={line} />
                        ))}
                    </ul>
                </div>
            ) : (
                <Text variant="supporting">{props.empty}</Text>
            )}
        </PageFrame>
    );
}

function ArchivedBattles(props: ArchivedProps) {
    return (
        <PageFrame
            className="flex w-full flex-col gap-8"
            title={props.title}
            lead={props.lead}
            breadcrumb={<Trail items={props.breadcrumbs} />}
        >
            <Text variant="supporting">{props.intro}</Text>
            <ul className="divide-y divide-box-border border border-box-border bg-surface">
                {props.lines.length === 0 ? (
                    <li className="p-4">
                        <Text variant="supporting">{props.empty}</Text>
                    </li>
                ) : (
                    props.lines.map((line) => (
                        <li key={line.href} className="p-4">
                            <div className="flex flex-wrap items-baseline justify-between gap-2">
                                <Link href={line.href}>
                                    <Text as="span" variant="strong">
                                        {line.title}
                                    </Text>
                                </Link>
                                <Text
                                    as="time"
                                    variant="supporting"
                                    dateTime={line.dateIso}
                                >
                                    {line.date}
                                </Text>
                            </div>
                            <Text variant="supporting" className="mt-1">
                                {line.result}
                            </Text>
                            <Text variant="small" className="mt-1">
                                {line.gangs}
                            </Text>
                        </li>
                    ))
                )}
            </ul>
            {props.pages && <Pagination pages={props.pages} />}
        </PageFrame>
    );
}

export function CampaignBattles(props: CampaignBattlesProps) {
    if (props.listing === "archived") return <ArchivedBattles {...props} />;
    return <ActiveBattles {...props} />;
}
