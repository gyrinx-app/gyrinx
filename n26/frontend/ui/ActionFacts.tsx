import type { ComponentProps, ReactNode } from "react";
import cotton from "../generated/cotton.json";
import { choiceRecipes } from "./ChoiceRecipes";
import { Die, RollResult } from "./RollResult";
import {
    Alert,
    Badge,
    ButtonLink,
    FormSection,
    LiveRegion,
    Icon,
    Stack,
    Table,
    Tally,
    Text,
} from "./index";

const recipe = cotton.actionFacts;
export function ActionDetail({ children }: { children: ReactNode }) {
    return <span className={recipe.detail}>{children}</span>;
}
export function ActionText({
    children,
    tone = "muted",
}: {
    children: ReactNode;
    tone?: "muted" | "note" | "strong";
}) {
    return (
        <p
            className={
                tone === "strong"
                    ? recipe.attemptValue
                    : tone === "note"
                      ? recipe.muted
                      : recipe.explanation
            }
        >
            {children}
        </p>
    );
}
export function ActionFooterLink({
    kind,
    className = "",
    ...props
}: ComponentProps<typeof ButtonLink> & { kind?: "back" | "danger" }) {
    return (
        <ButtonLink
            variant="ghost"
            {...props}
            className={`${kind ? recipe[kind] : ""} ${className}`}
        />
    );
}
type Attempt = {
    roll: number;
    result_name: string | null;
    is_available: boolean;
    unavailable_reason: string | null;
};
export function ActionAttempts({ attempts }: { attempts: Attempt[] }) {
    return attempts.length ? (
        <ol className={recipe.attempts}>
            {attempts.map((attempt, index) => (
                <li key={index}>
                    <span className={recipe.attemptValue}>
                        D6: {attempt.roll}
                    </span>
                    {attempt.result_name && ` — ${attempt.result_name}`}
                    {!attempt.is_available && (
                        <p className={recipe.muted}>
                            {attempt.unavailable_reason}
                        </p>
                    )}
                </li>
            ))}
        </ol>
    ) : null;
}
type TallyFact = ComponentProps<typeof Tally>["facts"][number];

type CheckOutcome = {
    participantItems?: number[];
    gangEffect?: string;
    replacement?: string;
    result: string;
    label: string;
    summary?: string;
    rows?: { label: string; value: string }[];
    disclosure?: string;
    items?: string[];
};

export type ActionFactsData = {
    stage: string;
    visit_note?: string;
    outcome: string;
    selection_summary?: string;
    show_outcome?: boolean;
    outcome_description?: string;
    reviewChoice: {
        label: string;
        title: string;
        passed?: boolean;
        rolled?: boolean;
        verdict?: "success" | "failure";
        manualDice?: boolean;
        rollContext?: { label: string; value: string }[];
        description: string;
        meta: string;
        details?: string[];
        groups?: CheckOutcome[];
        dice?: string;
        calculation?: TallyFact[];
        boon?: {
            label: string;
            source: "own" | "opponent";
            guidance: string;
            options: {
                value: string;
                label: string;
                last?: boolean;
                unrecorded?: boolean;
                assets: {
                    id: string;
                    name: string;
                    catalogue: string;
                    credits: number;
                    manual: string[];
                }[];
            }[];
        } | null;
        choice?: {
            label: string;
            current: string;
            slotLabel?: string;
            fixed?: boolean;
            matched?: { label: string; value: string };
            reminder?: string;
            options: { value: string; label: string }[];
        } | null;
        previous?: {
            label: string;
            options: { value: string; label: string }[];
        } | null;
        modifiers?: { label: string; amount: number; source?: string }[];
        source?: string;
        roll?: number | null;
        rolls?: {
            total: number;
            modifier?: number;
            dice: string;
            faces: number[];
            description: string;
        }[];
    } | null;
    changes: {
        kind: string;
        name: string;
        before: number;
        after: number;
        removed_count: number;
        slot_type: string;
    }[];
    change_href?: string;
    post_cycle_warning?: string;
    post_cycle_usage?: string;
    undo_label?: string;
    undo_detail?: string;
    correction?: boolean;
    retained_payment?: boolean;
    retained_roll?: boolean;
    receipt: { label: string; value: string; kind?: string }[];
    payments?: TallyFact[][];
    hold_reason?: string;
    keeps_stashed_weapons?: boolean;
};
function RecordedRolls({
    rolls,
    context,
}: {
    rolls: NonNullable<NonNullable<ActionFactsData["reviewChoice"]>["rolls"]>;
    context?: NonNullable<ActionFactsData["reviewChoice"]>["rollContext"];
}) {
    const [first, ...rest] = rolls;
    const compact =
        rest.length > 1 &&
        rest.every(
            (roll) =>
                roll.dice === "D6" &&
                !roll.modifier &&
                roll.faces.length === 1 &&
                roll.description,
        );
    return (
        <>
            <Stack spacing="tight">
                <RollResult {...first} />
                {context?.length ? (
                    <details>
                        <summary className="cursor-pointer">
                            <Text as="span" variant="supporting">
                                Roll details
                            </Text>
                        </summary>
                        <Tally
                            facts={context.map((fact) => ({
                                ...fact,
                                sub: "",
                                strong: false,
                                ruled: false,
                            }))}
                        />
                    </details>
                ) : null}
            </Stack>
            {compact ? (
                <Table hover={false}>
                    <caption className="sr-only">Additional rolls</caption>
                    <thead>
                        <tr>
                            <th>D6</th>
                            <th>Result</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rest.map((roll, i) => (
                            <tr key={i}>
                                <td className="w-px">
                                    <Die compact value={roll.faces[0]} />
                                </td>
                                <td>{roll.description}</td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
            ) : (
                rest.map((roll, i) => <RollResult key={i} {...roll} />)
            )}
        </>
    );
}

function ActionSummary({ facts: f }: { facts: ActionFactsData }) {
    const selected = f.reviewChoice;
    const changes = [
        ...f.changes.flatMap((change) => {
            if (change.kind === "counter")
                return [
                    {
                        label: change.name,
                        value: `${change.before} → ${change.after}`,
                    },
                ];
            if (change.removed_count)
                return [
                    {
                        label:
                            f.stage === "review"
                                ? `${change.slot_type} choices to remove`
                                : `${change.slot_type} choices removed`,
                        value: String(change.removed_count),
                    },
                ];
            return [];
        }),
        ...f.receipt.filter(
            (line) =>
                !(line.kind === "rating" && selected?.meta) &&
                !(line.kind === "payment" && f.payments?.length),
        ),
    ];
    // A single tally can already name the outcome, e.g. “Add trade points”.
    const showOutcome =
        f.show_outcome &&
        (f.outcome_description ||
            selected ||
            changes.length !== 1 ||
            changes[0].label !== f.outcome);
    return (
        <>
            {selected?.roll != null ? (
                <RollResult
                    total={selected.roll}
                    dice="D6"
                    faces={[selected.roll]}
                    description={
                        <>
                            <strong
                                className={choiceRecipes.rollResult.landing}
                            >
                                {selected.title}
                            </strong>
                            {selected.meta && (
                                <span className="block">{selected.meta}</span>
                            )}
                            {selected.source && (
                                <span className="block">{selected.source}</span>
                            )}
                            {selected.description && (
                                <span className="block">
                                    {selected.description}
                                </span>
                            )}
                        </>
                    }
                />
            ) : (
                (selected || showOutcome) && (
                    <div className={recipe.summary}>
                        {showOutcome && (
                            <div className={recipe.outcome}>
                                <h3 className={recipe.title}>{f.outcome}</h3>
                                {f.outcome_description && (
                                    <p className={recipe.muted}>
                                        {f.outcome_description}
                                    </p>
                                )}
                            </div>
                        )}
                        {selected && (
                            <div className={recipe.selection}>
                                {selected.calculation ? (
                                    <LiveRegion>
                                        <Tally facts={selected.calculation} />
                                    </LiveRegion>
                                ) : selected.rolled ? null : (
                                    <h3 className={recipe.title}>
                                        {typeof selected.passed ===
                                            "boolean" && (
                                            <Badge
                                                color={
                                                    selected.passed
                                                        ? "green"
                                                        : "red"
                                                }
                                                className="mr-1"
                                            >
                                                {selected.passed
                                                    ? "Passed"
                                                    : "Failed"}
                                            </Badge>
                                        )}{" "}
                                        {selected.title}
                                    </h3>
                                )}
                                {selected.description &&
                                    (selected.rolled ? (
                                        <Text variant="strong">
                                            {selected.description}
                                        </Text>
                                    ) : (
                                        <p className={recipe.description}>
                                            {selected.description}
                                        </p>
                                    ))}
                                {selected.details?.length ? (
                                    <ul
                                        className={
                                            selected.details.length > 1
                                                ? `${recipe.description} list-disc space-y-1 pl-5`
                                                : recipe.description
                                        }
                                    >
                                        {selected.details.map(
                                            (detail, index) => (
                                                <li key={index}>{detail}</li>
                                            ),
                                        )}
                                    </ul>
                                ) : null}
                                {selected.groups?.length ? (
                                    <Table hover={false}>
                                        <caption
                                            className={`pt-3 text-left ${recipe.caption}`}
                                        >
                                            Possible outcomes
                                        </caption>
                                        <tbody>
                                            {selected.groups.map((group) => (
                                                <tr
                                                    key={group.result}
                                                    className="align-top"
                                                >
                                                    <th scope="row">
                                                        {group.label}
                                                    </th>
                                                    <td className="wrap-anywhere">
                                                        <Stack spacing="tight">
                                                            {group.summary && (
                                                                <p>
                                                                    {
                                                                        group.summary
                                                                    }
                                                                </p>
                                                            )}
                                                            {group.disclosure ? (
                                                                <details>
                                                                    <summary className="cursor-pointer">
                                                                        <Text
                                                                            as="span"
                                                                            variant="supporting"
                                                                        >
                                                                            {
                                                                                group.disclosure
                                                                            }
                                                                        </Text>
                                                                    </summary>
                                                                    <Table
                                                                        hover={
                                                                            false
                                                                        }
                                                                    >
                                                                        <caption className="sr-only">
                                                                            {
                                                                                group.disclosure
                                                                            }
                                                                        </caption>
                                                                        <tbody>
                                                                            {group.rows?.map(
                                                                                (
                                                                                    row,
                                                                                    index,
                                                                                ) => (
                                                                                    <tr
                                                                                        key={
                                                                                            index
                                                                                        }
                                                                                        className="align-top"
                                                                                    >
                                                                                        <th scope="row">
                                                                                            {
                                                                                                row.label
                                                                                            }
                                                                                        </th>
                                                                                        <td>
                                                                                            {
                                                                                                row.value
                                                                                            }
                                                                                        </td>
                                                                                    </tr>
                                                                                ),
                                                                            )}
                                                                        </tbody>
                                                                    </Table>
                                                                </details>
                                                            ) : (
                                                                group.rows?.map(
                                                                    (
                                                                        row,
                                                                        index,
                                                                    ) => (
                                                                        <Text
                                                                            key={
                                                                                index
                                                                            }
                                                                            variant="supporting"
                                                                        >
                                                                            {
                                                                                row.label
                                                                            }{" "}
                                                                            ·{" "}
                                                                            {
                                                                                row.value
                                                                            }
                                                                        </Text>
                                                                    ),
                                                                )
                                                            )}
                                                            {group.items?.map(
                                                                (
                                                                    item,
                                                                    index,
                                                                ) => (
                                                                    <Text
                                                                        key={
                                                                            index
                                                                        }
                                                                        variant="supporting"
                                                                    >
                                                                        {item}
                                                                    </Text>
                                                                ),
                                                            )}
                                                        </Stack>
                                                    </td>
                                                </tr>
                                            ))}
                                        </tbody>
                                    </Table>
                                ) : null}
                                {selected.meta && (
                                    <p className={recipe.description}>
                                        {selected.meta}
                                    </p>
                                )}
                                {selected.source && (
                                    <p className={recipe.muted}>
                                        {selected.source}
                                    </p>
                                )}
                            </div>
                        )}
                    </div>
                )
            )}
            {f.stage === "done" && selected?.rolls?.length ? (
                <Stack spacing="tight">
                    {selected.manualDice && (
                        <Text variant="supporting">Rolled at the table</Text>
                    )}
                    <RecordedRolls
                        rolls={selected.rolls}
                        context={selected.rollContext}
                    />
                </Stack>
            ) : null}
            {changes.length > 0 && (
                <div className={recipe.changes}>
                    <h3
                        className={
                            changes.length > 1 ? recipe.caption : "sr-only"
                        }
                    >
                        Changes
                    </h3>
                    <Tally
                        facts={changes.map((row) => ({
                            ...row,
                            sub: "",
                            ruled: "kind" in row && row.kind === "credit_total",
                            strong:
                                changes.length === 1 ||
                                ("kind" in row && row.kind === "credit_total"),
                        }))}
                    />
                </div>
            )}
            {f.payments?.map((facts, index) => (
                <div key={index} className={recipe.changes}>
                    <h3 className={recipe.caption}>Payment</h3>
                    <Tally facts={facts} />
                </div>
            ))}
        </>
    );
}

export function ActionFacts({
    facts: f,
    modelName,
    frozen,
    onNavigate,
    completedAction,
    backHref,
}: {
    completedAction?: ReactNode;
    backHref?: string;
    facts: ActionFactsData;
    modelName: string;
    frozen: boolean;
    onNavigate: (href: string) => void;
}) {
    if (f.stage === "review" || f.stage === "done" || f.stage === "undo") {
        const reviewing = f.stage === "review";
        const undoing = f.stage === "undo";
        const changeHref =
            reviewing && f.change_href !== backHref && f.change_href;
        return (
            <FormSection
                boxed
                title={
                    reviewing ? (
                        "Review"
                    ) : undoing ? (
                        f.undo_label || "Undo advancement"
                    ) : f.reviewChoice?.rolled ? (
                        <span className="flex flex-wrap items-center gap-2">
                            {f.reviewChoice.verdict && (
                                <Badge
                                    color={
                                        f.reviewChoice.verdict === "failure"
                                            ? "red"
                                            : "green"
                                    }
                                >
                                    {f.reviewChoice.verdict === "failure"
                                        ? "Failed"
                                        : "Succeeded"}
                                </Badge>
                            )}{" "}
                            {f.reviewChoice.title}
                        </span>
                    ) : (
                        <span className="flex items-center gap-2">
                            <Icon
                                name="circle-check"
                                tone="accent"
                                className="size-5 shrink-0"
                            />
                            Completed
                        </span>
                    )
                }
            >
                {reviewing && f.post_cycle_warning && (
                    <Alert tone="warning" dismissible={false}>
                        {f.post_cycle_warning}
                    </Alert>
                )}
                <ActionSummary facts={f} />
                {f.stage === "done" && f.post_cycle_warning && (
                    <ActionText tone="note">
                        Recorded as an exception. {f.post_cycle_warning}
                    </ActionText>
                )}
                {reviewing && f.post_cycle_usage && (
                    <ActionText tone="note">{f.post_cycle_usage}</ActionText>
                )}
                {f.reviewChoice && changeHref && (
                    <ButtonLink
                        href={changeHref}
                        variant="default"
                        size="sm"
                        aria-disabled={frozen}
                        onClick={(event) => {
                            event.preventDefault();
                            if (!frozen) onNavigate(changeHref);
                        }}
                    >
                        Change selection
                    </ButtonLink>
                )}
                {reviewing && f.correction && f.retained_payment && (
                    <p className={recipe.note}>
                        The original payment is retained.
                    </p>
                )}
                {reviewing && f.correction && f.retained_roll && (
                    <p className={recipe.note}>
                        The recorded rolls are retained.
                    </p>
                )}
                {undoing && (
                    <Alert tone="warning" dismissible={false} role="note">
                        <strong>What undoing will do</strong>
                        {f.undo_detail ? (
                            <p>{f.undo_detail}</p>
                        ) : (
                            <>
                                <p>
                                    This removes the advancement and reverses
                                    any rating change or promotion it granted.
                                    Saved rolls and choices are kept.
                                </p>
                                <p>
                                    {f.hold_reason ||
                                        "The earned use will be available again."}
                                </p>
                            </>
                        )}
                        {f.keeps_stashed_weapons && (
                            <p>Weapons moved to the stash stay there.</p>
                        )}
                    </Alert>
                )}
                {f.stage === "done" && f.visit_note && (
                    <ActionText>{f.visit_note}</ActionText>
                )}
                {f.stage === "done" && completedAction}
            </FormSection>
        );
    }
    if (f.stage === "on-hold")
        return (
            <FormSection title="On hold" boxed>
                <p>{f.hold_reason}</p>
                <p className={recipe.note}>
                    Recorded rolls and choices are kept.
                </p>
            </FormSection>
        );
    if (f.stage === "by-hand")
        return (
            <FormSection title="Mark as applied" boxed>
                <p className={recipe.title}>
                    Did you apply this result to {modelName} outside Gyrinx?
                </p>
                <p className={recipe.note}>
                    Gyrinx stops showing this earned use as available. Nothing
                    on the model changes. You can undo this from Action history.
                </p>
            </FormSection>
        );
    if (f.stage === "cancel")
        return (
            <FormSection title="Cancel flow" boxed>
                <div className={recipe.cancel}>
                    <p className={recipe.title}>Cancel this unfinished flow?</p>
                    <p className={recipe.note}>
                        Your saved choices will be discarded.
                    </p>
                </div>
            </FormSection>
        );
    return null;
}
