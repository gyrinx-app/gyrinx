import { useLayoutEffect, useRef, useState } from "react";
import {
    BattleScenario,
    ScenarioResults,
} from "../../scenarios/BattleScenario";
import {
    Alert,
    Breadcrumbs,
    Button,
    ButtonLink,
    Card,
    InlineGroup,
    Link,
    PageFrame,
    SectionHeading,
    Stack,
    Text,
    UserLink,
} from "../../ui";
import { Share } from "../../ui/Share";
import { BattleDialog, BattleFeedback } from "./BattleDialog";
import { ParticipantCard } from "./ParticipantCard";
import { useBattle, type BattleState } from "./useBattle";
import type { BattlePage } from "./battle";

function OutcomePanel({ state }: { state: BattleState }) {
    const { page, disabled } = state;
    const { stake } = page;
    return (
        <Card>
            <Stack as="section" aria-labelledby="battle-outcome-title">
                <div id="battle-outcome" tabIndex={-1}>
                    <SectionHeading
                        id="battle-outcome-title"
                        level={2}
                        variant="supporting-label"
                    >
                        Outcome
                    </SectionHeading>
                    <Text variant="prominent">{page.resultLabel}</Text>
                </div>
                {stake && (
                    <div
                        className="border-t border-box-border pt-3"
                        data-battle-stake=""
                    >
                        <Stack spacing="tight">
                            <SectionHeading level={3} variant="card">
                                {stake.label}
                            </SectionHeading>
                            <Text variant="small">
                                <strong>{stake.name}</strong> · {stake.outcome}
                            </Text>
                            {stake.note && (
                                <Text variant="supporting">{stake.note}</Text>
                            )}
                        </Stack>
                    </div>
                )}
                {page.outcome && (
                    <InlineGroup>
                        <Button
                            id="battle-record"
                            size="sm"
                            variant="primary"
                            disabled={disabled}
                            onClick={() => state.open("outcome")}
                        >
                            Record outcome
                        </Button>
                    </InlineGroup>
                )}
            </Stack>
        </Card>
    );
}

function ScenarioPanel({ state }: { state: BattleState }) {
    const { action, page, form } = state;
    const saving = action === "scenario";
    return (
        <div className="min-w-0 lg:col-span-2">
            <Card>
                <Stack as="section" aria-labelledby="battle-scenario">
                    <SectionHeading
                        level={2}
                        id="battle-scenario"
                        tabIndex={-1}
                    >
                        Scenario
                    </SectionHeading>
                    {page.scenario ? (
                        <BattleScenario
                            {...page.scenario}
                            valueRolls={page.scenario.rolls}
                            disabled={state.disabled}
                            save={{
                                printUrl: page.printUrl,
                                submit: (choices, done) =>
                                    state.send("scenario", choices, done),
                                pending: saving && form.pending,
                                errors: saving ? form.errors : undefined,
                                clearFeedback: form.clearFeedback,
                                feedback: saving ? (
                                    <BattleFeedback state={state} />
                                ) : undefined,
                            }}
                        />
                    ) : page.results.length ? (
                        <>
                            <ScenarioResults results={page.results} />
                            <InlineGroup>
                                <ButtonLink
                                    size="sm"
                                    href={page.printUrl}
                                    target="_blank"
                                    rel="noopener"
                                >
                                    Print
                                </ButtonLink>
                                <ButtonLink size="sm" href={page.viewUrl}>
                                    View scenario
                                </ButtonLink>
                            </InlineGroup>
                        </>
                    ) : (
                        <Text variant="supporting">
                            No generated scenario attached.
                        </Text>
                    )}
                </Stack>
            </Card>
        </div>
    );
}

type Props = {
    initial: BattlePage;
    onReview: (page: BattlePage) => void;
    onNavigate?: (href: string) => void;
    reviewed: boolean;
    loading?: boolean;
    onEdit?: (page: BattlePage, pop: boolean) => void;
};

function Workspace({
    initial,
    onReview,
    onNavigate,
    reviewed,
    onEdit,
    loading,
}: Props) {
    const state = useBattle(initial, onReview, onEdit, loading);
    const { page, action, form, disabled } = state;
    const { cycle, recorded } = page;
    const heading = useRef<HTMLHeadingElement>(null);
    useLayoutEffect(() => {
        if (reviewed) heading.current?.focus();
    }, [reviewed]);
    return (
        <PageFrame
            title={page.title}
            lead={`${page.date} · ${page.campaign}`}
            headingRef={heading}
            breadcrumb={
                <div className="flex min-w-0 items-start gap-2">
                    <div className="min-w-0">
                        <Breadcrumbs items={page.breadcrumbs} />
                    </div>
                    <Share
                        url={page.href}
                        size="xs"
                        variant="ghost"
                        message="Link copied."
                    />
                </div>
            }
            actions={
                page.editHref ? (
                    <InlineGroup>
                        <ButtonLink
                            id="battle-edit"
                            busy={loading}
                            size="sm"
                            href={page.editHref}
                            aria-disabled={disabled || undefined}
                            onClick={(event) => {
                                if (
                                    event.button !== 0 ||
                                    event.defaultPrevented ||
                                    event.metaKey ||
                                    event.altKey ||
                                    event.ctrlKey ||
                                    event.shiftKey
                                )
                                    return;
                                if (disabled) {
                                    event.preventDefault();
                                    return;
                                }
                                if (onEdit) {
                                    event.preventDefault();
                                    onEdit(page, false);
                                }
                            }}
                        >
                            Edit battle
                        </ButtonLink>
                        <Button
                            id="battle-archive"
                            size="sm"
                            variant="ghost"
                            disabled={disabled}
                            onClick={() => state.open("archive")}
                        >
                            Archive battle
                        </Button>
                    </InlineGroup>
                ) : null
            }
        >
            {cycle && (
                <Card>
                    <InlineGroup>
                        <Text as="span" variant="supporting">
                            Recorded cycle
                        </Text>
                        <Link href={cycle.href}>{cycle.name}</Link>
                        <Text as="span" variant="small">
                            {cycle.phase}
                        </Text>
                    </InlineGroup>
                </Card>
            )}
            {page.archived && (
                <Stack>
                    <Alert title="This battle is archived" dismissible={false}>
                        Its saved records are read-only. Applied rewards,
                        injuries and stake transfers stay in effect.
                    </Alert>
                    {page.canRestore && (
                        <InlineGroup>
                            <Button
                                id="battle-restore"
                                variant="success"
                                disabled={disabled}
                                busy={form.pending && action === "restore"}
                                onClick={() => state.send("restore")}
                            >
                                Restore battle
                            </Button>
                        </InlineGroup>
                    )}
                </Stack>
            )}
            {(action !== "scenario" || !page.scenario) && (
                <BattleFeedback state={state} />
            )}
            <div className="grid items-start gap-6 lg:grid-cols-3">
                <OutcomePanel state={state} />
                <ScenarioPanel state={state} />
            </div>
            <Stack as="section" aria-labelledby="participants">
                <SectionHeading level={2} id="participants">
                    Participants
                </SectionHeading>
                {page.participants.length ? (
                    <ul className="grid gap-4 md:grid-cols-2">
                        {page.participants.map((person) => (
                            <li key={person.id} className="min-w-0">
                                <ParticipantCard
                                    person={person}
                                    page={page}
                                    disabled={disabled}
                                    onPending={state.setReportPending}
                                    onNavigate={onNavigate}
                                />
                            </li>
                        ))}
                    </ul>
                ) : (
                    <Text variant="supporting">No gangs named.</Text>
                )}
            </Stack>
            {recorded && (
                <Text
                    variant="supporting"
                    className="border-t border-box-border pt-4"
                >
                    Recorded
                    {recorded.actor && (
                        <>
                            {" "}
                            by <UserLink {...recorded.actor} />
                        </>
                    )}{" "}
                    on {recorded.date}.
                </Text>
            )}
            {state.dialog && <BattleDialog state={state} />}
        </PageFrame>
    );
}

export function BattleDetail(
    props: BattlePage &
        Pick<Props, "onEdit" | "onNavigate" | "loading"> & {
            focusHeading?: boolean;
        },
) {
    const [reviewed, setReviewed] = useState<BattlePage | null>(null);
    const page = reviewed ?? props;
    return (
        <Workspace
            key={page.requestKey}
            initial={page}
            loading={props.loading}
            reviewed={!!reviewed || !!props.focusHeading}
            onEdit={props.onEdit}
            onReview={setReviewed}
            onNavigate={props.onNavigate}
        />
    );
}
