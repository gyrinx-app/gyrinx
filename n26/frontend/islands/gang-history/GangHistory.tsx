import type { ComponentProps } from "react";
import {
    Breadcrumbs,
    Button,
    InlineGroup,
    Link,
    NativeSelect,
    PageFrame,
    Pagination,
    SearchBar,
    SectionHeading,
    Text,
    UserLink,
    type PaginationData,
} from "../../ui";

type Field = {
    id: string;
    name: string;
    label: string;
    value: string;
    blank: string;
    options: Array<{ value: string; label: string }>;
};

type Act = {
    time: string;
    datetime: string;
    when: string;
    actor: string;
    spans: Array<{ text: string; href: string }>;
    note: string;
    subs: Array<{ name: string; detail: string }>;
    figures: Array<{
        text: string;
        title: string;
        emphasis: boolean;
        muted: boolean;
    }>;
    category: string;
    miniatureId: string;
};

export type GangHistoryProps = {
    title: string;
    lead: string;
    owner: ComponentProps<typeof UserLink> | null;
    gangName: string;
    gangHref: string;
    pageLabel: string;
    action: string;
    query: string;
    queryLabel: string;
    kindField: Field;
    modelField: Field;
    filterLabel: string;
    clearLabel: string;
    clearHref: string;
    showAllLabel: string;
    narrowed: boolean;
    summary: string;
    days: Array<{ label: string; acts: Act[] }>;
    empty: string;
    showAll: boolean;
    pages: PaginationData | null;
};

function FilterField({ field }: { field: Field }) {
    return (
        <>
            <label className="sr-only" htmlFor={field.id}>
                {field.label}
            </label>
            <div className={field.name === "kind" ? "w-40" : "w-48"}>
                <NativeSelect
                    id={field.id}
                    name={field.name}
                    controlSize="sm"
                    defaultValue={field.value}
                >
                    <option value="">{field.blank}</option>
                    {field.options.map((option) => (
                        <option key={option.value} value={option.value}>
                            {option.label}
                        </option>
                    ))}
                </NativeSelect>
            </div>
        </>
    );
}

function ActRow({ act }: { act: Act }) {
    return (
        <li className="flex gap-3 border-b border-box-border/50 py-2 last:border-b-0">
            <Text
                as="time"
                variant="supporting"
                dateTime={act.datetime}
                title={act.datetime}
                className="w-11 shrink-0 pt-px text-right tabular-nums"
            >
                {act.time}
            </Text>
            <div className="min-w-0 flex-1">
                <Text variant="body" className="wrap-anywhere">
                    {act.actor && (
                        <Text as="span" variant="emphasis">
                            {act.actor}
                        </Text>
                    )}
                    {act.actor ? " " : null}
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
                {act.note && <Text variant="supporting">{act.note}</Text>}
                {act.subs.length > 0 && (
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
            {act.figures.length > 0 && (
                <div className="shrink-0 pt-px text-right tabular-nums">
                    {act.figures.map((figure) => (
                        <Text
                            key={figure.title}
                            as="div"
                            variant={
                                figure.emphasis
                                    ? "small-label"
                                    : figure.muted
                                      ? "supporting"
                                      : "small"
                            }
                            title={figure.title}
                        >
                            {figure.text}
                        </Text>
                    ))}
                </div>
            )}
        </li>
    );
}

export function GangHistory(props: GangHistoryProps) {
    return (
        <PageFrame
            className="mx-auto flex w-full max-w-2xl flex-col gap-6"
            title={props.title}
            lead={props.lead}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        ...(props.owner
                            ? [{ label: <UserLink {...props.owner} /> }]
                            : []),
                        { label: props.gangName, href: props.gangHref },
                        { label: props.pageLabel },
                    ]}
                />
            }
        >
            <form
                action={props.action}
                method="get"
                className="flex flex-col gap-2"
            >
                <SearchBar
                    name="q"
                    value={props.query}
                    label={props.queryLabel}
                />
                <InlineGroup>
                    <FilterField field={props.kindField} />
                    <FilterField field={props.modelField} />
                    <Button type="submit" size="sm" variant="default">
                        {props.filterLabel}
                    </Button>
                    {props.narrowed && (
                        <Link href={props.clearHref}>{props.clearLabel}</Link>
                    )}
                    {props.summary && (
                        <Text variant="supporting">{props.summary}</Text>
                    )}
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
                                        key={`${act.when}-${index}`}
                                        act={act}
                                    />
                                ))}
                            </ol>
                        </li>
                    ))}
                </ol>
            ) : (
                <Text variant="muted">
                    {props.empty}
                    {props.showAll && (
                        <>
                            {" "}
                            <Link href={props.clearHref}>
                                {props.showAllLabel}
                            </Link>
                        </>
                    )}
                </Text>
            )}
            {props.pages && <Pagination pages={props.pages} />}
        </PageFrame>
    );
}
