import {
    ButtonGroup,
    ButtonLink,
    HelpPopover,
    Icon,
    InlineGroup,
    Link,
    SectionHeading,
    SplitRow,
    Stack,
    Table,
    Text,
} from "../../ui";

type Dates =
    | {
          kind: "range";
          start: string;
          startIso: string;
          end: string;
          endIso: string;
      }
    | { kind: "starts"; start: string; startIso: string }
    | { kind: "ends"; end: string; endIso: string }
    | { kind: "unset" };

type Effects = { label: string; effects: string };

type Credits =
    | {
          kind: "receipt";
          receipt: {
              label: string;
              triggerContent: string;
              paragraphs: string[];
              cta: { label: string; href: string } | null;
          };
      }
    | {
          kind: "pending";
          href: string;
          collect: string;
          collectFor: string;
      }
    | { kind: "text"; text: string };

type Gang = {
    name: string;
    href: string;
    sequence: string;
    sequenceFor: string;
    income: string;
    actions: string[];
    credits: Credits;
};

type PostCycle = {
    cycle: string;
    expanded: boolean;
    gangs: Gang[];
    show: string;
    hide: string;
    helpLabel: string;
    help: string;
    headings: string[];
    caption: string;
};

export type CampaignCycleSummaryProps = {
    phase: string;
    phaseCaption: string;
    cycleCaption: string;
    name: string;
    order: number | null;
    dates: Dates | null;
    until: string;
    actionHref: string;
    actionLabel: string;
    scheduleHref: string;
    editHref: string;
    phaseDescription: string;
    cycleDescription: string;
    phaseEffects: Effects | null;
    cycleEffects: Effects | null;
    postCycle: PostCycle | null;
};

function CycleDates({ dates }: { dates: Dates }) {
    if (dates.kind === "range") {
        return (
            <Text as="span" variant="small">
                <time dateTime={dates.startIso}>{dates.start}</time>–
                <time dateTime={dates.endIso}>{dates.end}</time>
            </Text>
        );
    }
    if (dates.kind === "starts") {
        return (
            <Text as="span" variant="small">
                Starts <time dateTime={dates.startIso}>{dates.start}</time>
            </Text>
        );
    }
    if (dates.kind === "ends") {
        return (
            <Text as="span" variant="small">
                Ends <time dateTime={dates.endIso}>{dates.end}</time>
            </Text>
        );
    }
    return (
        <Text as="span" variant="small">
            Dates not set
        </Text>
    );
}

function Notes({ notes }: { notes: Effects }) {
    if (!notes.effects.trim()) return null;
    return (
        <HelpPopover
            label={notes.label}
            triggerContent={notes.label}
            placement="top"
            clampHeight
        >
            <p className="whitespace-pre-line [overflow-wrap:anywhere]">
                {notes.effects}
            </p>
        </HelpPopover>
    );
}

function CreditsCell({ credits }: { credits: Credits }) {
    if (credits.kind === "receipt") {
        return (
            <HelpPopover
                label={credits.receipt.label}
                triggerContent={credits.receipt.triggerContent}
                cta={credits.receipt.cta ?? undefined}
            >
                {credits.receipt.paragraphs.map((paragraph) => (
                    <p key={paragraph}>{paragraph}</p>
                ))}
            </HelpPopover>
        );
    }
    if (credits.kind === "pending") {
        return (
            <Stack spacing="tight">
                <Text variant="small">Payment pending</Text>
                <Link href={credits.href} aria-label={credits.collectFor}>
                    {credits.collect}
                </Link>
            </Stack>
        );
    }
    return <Text variant="small">{credits.text}</Text>;
}

function PostCycleTable({ table }: { table: PostCycle }) {
    return (
        <div id="post-cycle" className="scroll-mt-44">
            <Table hover={false}>
                <caption className="sr-only">{table.caption}</caption>
                <thead>
                    <tr>
                        {table.headings.map((heading) => (
                            <th key={heading} scope="col">
                                {heading}
                            </th>
                        ))}
                    </tr>
                </thead>
                <tbody>
                    {table.gangs.map((gang) => (
                        <tr key={gang.href}>
                            <th scope="row">
                                <Text variant="strong">{gang.name}</Text>
                                <Link
                                    href={gang.href}
                                    aria-label={gang.sequenceFor}
                                >
                                    {gang.sequence}
                                </Link>
                            </th>
                            <td>
                                <Text variant="small">{gang.income}</Text>
                            </td>
                            <td>
                                {gang.actions.map((line) => (
                                    <Text key={line} variant="small">
                                        {line}
                                    </Text>
                                ))}
                            </td>
                            <td>
                                <CreditsCell credits={gang.credits} />
                            </td>
                        </tr>
                    ))}
                </tbody>
            </Table>
        </div>
    );
}

function PostCycle({ table }: { table: PostCycle }) {
    const many = table.gangs.length > 1;
    return (
        <div className="mt-4 rounded-box bg-ink-500/5 p-3">
            <Stack as="section" spacing="compact">
                <SplitRow>
                    <Text variant="strong">
                        Post-cycle sequence{" "}
                        <Text as="span" variant="supporting">
                            {table.cycle}
                        </Text>
                    </Text>
                    <HelpPopover label={table.helpLabel}>
                        <p>{table.help}</p>
                    </HelpPopover>
                </SplitRow>
                {many ? (
                    <details {...(table.expanded ? { open: true } : {})}>
                        <summary>
                            <span className="[[open]_&]:hidden">
                                {table.show}
                            </span>
                            <span className="hidden [[open]_&]:inline">
                                {table.hide}
                            </span>
                        </summary>
                        <PostCycleTable table={table} />
                    </details>
                ) : (
                    <PostCycleTable table={table} />
                )}
            </Stack>
        </div>
    );
}

export function CampaignCycleSummary(props: CampaignCycleSummaryProps) {
    return (
        <section
            id="campaign-cycle-summary"
            className="min-w-0 p-4 xl:flex-1"
            aria-labelledby="campaign-progress-heading"
        >
            <Stack>
                <SplitRow>
                    <Stack spacing="tight">
                        <SectionHeading
                            level={2}
                            id="campaign-progress-heading"
                        >
                            {props.phase && (
                                <>
                                    <span className="sr-only">
                                        {props.phaseCaption}
                                    </span>
                                    {props.phase}{" "}
                                    <Text as="span" variant="supporting">
                                        ·
                                    </Text>{" "}
                                </>
                            )}
                            <span className="sr-only">
                                {props.cycleCaption}
                            </span>
                            {props.name}
                        </SectionHeading>
                        {props.dates && (
                            <InlineGroup>
                                <CycleDates dates={props.dates} />
                                {props.until && (
                                    <Text as="span" variant="supporting">
                                        {props.until}
                                    </Text>
                                )}
                            </InlineGroup>
                        )}
                    </Stack>
                    <InlineGroup>
                        {props.actionHref && (
                            <ButtonLink
                                href={props.actionHref}
                                size="sm"
                                variant="primary"
                            >
                                {props.actionLabel}
                            </ButtonLink>
                        )}
                        <ButtonGroup>
                            <ButtonLink
                                href={props.scheduleHref}
                                size="sm"
                                variant="default"
                            >
                                Phases & cycles
                            </ButtonLink>
                            {props.editHref && (
                                <ButtonLink
                                    href={props.editHref}
                                    size="sm"
                                    variant="default"
                                    aria-label="Edit campaign schedule"
                                >
                                    <Icon name="pencil" />
                                </ButtonLink>
                            )}
                        </ButtonGroup>
                    </InlineGroup>
                </SplitRow>
                {props.phaseDescription && (
                    <Text
                        variant="small"
                        className="wrap-anywhere whitespace-pre-line"
                    >
                        {props.phaseDescription}
                    </Text>
                )}
                {props.cycleDescription && (
                    <Text
                        variant="small"
                        className="wrap-anywhere whitespace-pre-line"
                    >
                        {props.cycleDescription}
                    </Text>
                )}
                {(props.phaseEffects || props.cycleEffects) && (
                    <InlineGroup>
                        {props.phaseEffects && (
                            <Notes notes={props.phaseEffects} />
                        )}
                        {props.cycleEffects && (
                            <Notes notes={props.cycleEffects} />
                        )}
                    </InlineGroup>
                )}
                {props.postCycle && <PostCycle table={props.postCycle} />}
            </Stack>
        </section>
    );
}
