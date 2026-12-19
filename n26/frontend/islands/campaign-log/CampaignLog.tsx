import { useState, type ComponentProps } from "react";
import {
    Breadcrumbs,
    Card,
    SplitRow,
    useCampaignChanges,
    Button,
    ButtonLink,
    Field,
    Icon,
    InlineGroup,
    Input,
    Link,
    NativeSelect,
    PageFrame,
    Pagination,
    SectionHeading,
    Text,
    UserLink,
    type PaginationData,
} from "../../ui";

type ChoiceField = {
    id: string;
    name: string;
    label: string;
    value: string;
    errors: string[];
    options: Array<{ value: string; label: string }>;
};

type DateField = {
    id: string;
    name: string;
    label: string;
    value: string;
    errors: string[];
};

type Act = {
    time: string;
    datetime: string;
    whenTitle: string;
    gangName: string;
    actor: string;
    actorUser: ComponentProps<typeof UserLink> | null;
    spans: Array<{ text: string; href: string }>;
    note: string;
    subs: Array<{ name: string; detail: string }>;
};

export type CampaignLogProps = {
    title: string;
    lead: string;
    owner: ComponentProps<typeof UserLink> | null;
    campaignsHref: string;
    campaignName: string;
    campaignHref: string;
    action: string;
    clearHref: string;
    narrowed: boolean;
    summary: string;
    recordHref: string;
    recordLabel: string;
    filters: {
        player: ChoiceField;
        gang: ChoiceField;
        kind: ChoiceField;
        fromDate: DateField;
        toDate: DateField;
    };
    days: Array<{ label: string; acts: Act[] }>;
    empty: string;
    pages: PaginationData | null;
};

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

function DateInput({ field }: { field: DateField }) {
    return (
        <Field label={field.label} htmlFor={field.id} errors={field.errors}>
            <Input
                id={field.id}
                name={field.name}
                type="date"
                defaultValue={field.value}
            />
        </Field>
    );
}

function ActRow({ act, recent = false }: { act: Act; recent?: boolean }) {
    const named = Boolean(act.actorUser || act.actor);
    return (
        <li className="flex gap-3 border-b border-box-border/50 py-2 last:border-b-0">
            <Text
                as="time"
                variant="supporting"
                dateTime={act.datetime}
                title={act.whenTitle}
                className={
                    recent
                        ? "w-14 shrink-0 pt-px text-right tabular-nums @sm:w-24"
                        : "w-11 shrink-0 pt-px text-right tabular-nums"
                }
            >
                {act.time}
            </Text>
            <div className="min-w-0 flex-1 wrap-anywhere">
                {act.gangName && (
                    <Text variant="supporting-label">{act.gangName}</Text>
                )}
                <Text variant="small">
                    {act.actorUser ? (
                        <Text as="span" variant="emphasis">
                            <UserLink {...act.actorUser} wrap />
                        </Text>
                    ) : act.actor ? (
                        <Text as="span" variant="emphasis">
                            {act.actor}
                        </Text>
                    ) : null}
                    {named ? " " : null}
                    {act.spans.map((span, index) =>
                        span.href ? (
                            <Link
                                key={index}
                                href={span.href}
                                tone="current"
                                underline="always"
                            >
                                {span.text}
                            </Link>
                        ) : (
                            <span key={index}>{span.text}</span>
                        ),
                    )}
                </Text>
                {act.note && (
                    <Text variant="supporting" className="whitespace-pre-line">
                        {act.note}
                    </Text>
                )}
                {!recent && act.subs.length > 0 && (
                    <ul className="mt-0.5">
                        {act.subs.map((sub, index) => (
                            <li key={index}>
                                <Text as="span" variant="supporting">
                                    {sub.name}
                                    {sub.detail ? (
                                        <span className="opacity-75">{` — ${sub.detail}`}</span>
                                    ) : null}
                                </Text>
                            </li>
                        ))}
                    </ul>
                )}
            </div>
        </li>
    );
}

export function CampaignLog(props: CampaignLogProps) {
    const { filters } = props;
    return (
        <PageFrame
            className="mx-auto flex w-full max-w-2xl flex-col gap-6"
            title={props.title}
            lead={props.lead}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        ...(props.owner
                            ? [{ label: <UserLink {...props.owner} wrap /> }]
                            : []),
                        { label: "Campaigns", href: props.campaignsHref },
                        {
                            label: props.campaignName,
                            href: props.campaignHref,
                        },
                        { label: props.title },
                    ]}
                />
            }
            actions={
                props.recordHref ? (
                    <ButtonLink
                        href={props.recordHref}
                        size="sm"
                        variant="primary"
                    >
                        <span className="flex items-center gap-2">
                            <Icon name="dices" className="size-4" />
                            {props.recordLabel}
                        </span>
                    </ButtonLink>
                ) : null
            }
        >
            <form
                method="get"
                action={props.action}
                className="flex flex-col gap-4"
            >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <Choice field={filters.player} />
                    <Choice field={filters.gang} />
                    <Choice field={filters.kind} />
                    <div className="grid grid-cols-2 gap-4">
                        <DateInput field={filters.fromDate} />
                        <DateInput field={filters.toDate} />
                    </div>
                </div>
                <InlineGroup variant="roomy">
                    <Button type="submit" size="sm">
                        Apply filters
                    </Button>
                    {props.narrowed && (
                        <Link href={props.clearHref}>Clear filters</Link>
                    )}
                    <Text variant="supporting">{props.summary}</Text>
                </InlineGroup>
            </form>
            {props.days.length > 0 ? (
                <ol className="flex flex-col gap-5">
                    {props.days.map((day) => (
                        <li key={day.label}>
                            <SectionHeading
                                level={2}
                                variant="supporting-label"
                                className="mb-1 border-b border-box-border pb-1"
                            >
                                {day.label}
                            </SectionHeading>
                            <ol>
                                {day.acts.map((act, index) => (
                                    <ActRow
                                        key={`${act.datetime}-${index}`}
                                        act={act}
                                    />
                                ))}
                            </ol>
                        </li>
                    ))}
                </ol>
            ) : (
                <Text variant={props.narrowed ? "supporting" : "muted"}>
                    {props.empty}
                </Text>
            )}
            {props.pages && <Pagination pages={props.pages} />}
        </PageFrame>
    );
}

export type RecentProps = {
    href: string;
    logHref: string;
    recordHref: string;
    recent: { acts: Act[]; earlier: string };
};
export function RecentActivity(initial: RecentProps) {
    const [activity, setActivity] = useState(initial.recent);
    useCampaignChanges(({ activity, href }) => {
        if (href === initial.href)
            setActivity(activity as RecentProps["recent"]);
    });
    return (
        <section id="log" className="min-w-0 scroll-mt-24 xl:col-span-2">
            <Card
                className="h-full"
                header={
                    <SplitRow>
                        <div>
                            <SectionHeading level={2}>
                                Latest activity
                            </SectionHeading>
                            {activity.earlier && (
                                <Text variant="supporting">
                                    {activity.earlier}
                                </Text>
                            )}
                        </div>
                        <InlineGroup>
                            {initial.recordHref && (
                                <ButtonLink
                                    size="sm"
                                    variant="default"
                                    href={initial.recordHref}
                                >
                                    <Icon name="dices" className="size-4" />
                                    Log a dice roll
                                </ButtonLink>
                            )}
                            <ButtonLink
                                size="sm"
                                variant="default"
                                href={initial.logHref}
                            >
                                Full log
                            </ButtonLink>
                        </InlineGroup>
                    </SplitRow>
                }
            >
                {activity.acts.length ? (
                    <ol className="@container">
                        {activity.acts.map((act, index) => (
                            <ActRow key={index} act={act} recent />
                        ))}
                    </ol>
                ) : (
                    <Text variant="supporting">Nothing in the log yet.</Text>
                )}
            </Card>
        </section>
    );
}
