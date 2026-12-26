import { type ReactNode, useState } from "react";
import {
    Alert,
    Badge,
    Button,
    ButtonLink,
    Card,
    Field,
    FormSection,
    Input,
    RadioCard,
    RadioCards,
    SectionHeading,
    SplitRow,
    Stack,
    Tally,
    Text,
} from "../../ui";
import { Rules } from "../../alliances/Rules";
import type { Agreement, Ally, Draft, InjuryLink, Review } from "./types";
import { Profiles } from "./Choices";
import { money } from "./workflow";

export function Terms({ ally }: { ally: Ally }) {
    return (
        <Card
            header={
                <SplitRow>
                    <SectionHeading level={2}>{ally.name}</SectionHeading>
                    {ally.strong && (
                        <Badge color="green">Strong alliance</Badge>
                    )}
                </SplitRow>
            }
        >
            <Stack spacing="roomy">
                <Rules title="Benefits" rules={ally.benefits} />
                <Rules title="Drawbacks" rules={ally.drawbacks} />
                <Text variant="supporting">
                    The tithe is {money(ally.tithe)}. You pay the same amount to
                    break the alliance voluntarily.
                </Text>
            </Stack>
        </Card>
    );
}

export function Offers({
    allies,
    chosen,
    select,
    filter,
    setFilter,
    children,
}: {
    allies: Ally[];
    chosen: Ally;
    select: (ally: Ally) => void;
    filter: string;
    setFilter: (value: string) => void;
    children: ReactNode;
}) {
    const visible = allies.filter((ally) =>
        [ally.name, ...ally.fighters.map((fighter) => fighter.name)].some(
            (name) => name.toLowerCase().includes(filter.trim().toLowerCase()),
        ),
    );
    return (
        <>
            <Stack>
                {allies.length > 3 && (
                    <Field label="Find an ally or fighter" htmlFor="find-ally">
                        <Input
                            id="find-ally"
                            type="search"
                            value={filter}
                            onChange={(event) => setFilter(event.target.value)}
                        />
                    </Field>
                )}
                {visible.length ? (
                    <RadioCards legend="Available allies">
                        {visible.map((ally) => (
                            <RadioCard
                                key={ally.key}
                                name="ally"
                                value={ally.key}
                                label={ally.name}
                                checked={chosen.key === ally.key}
                                onChange={() => select(ally)}
                                flair={
                                    ally.strong ? (
                                        <Badge color="green">Strong</Badge>
                                    ) : undefined
                                }
                                description={money(ally.tithe)}
                            />
                        ))}
                    </RadioCards>
                ) : (
                    <Text variant="supporting">
                        No allies match. Try another name.
                    </Text>
                )}
            </Stack>
            {visible.includes(chosen) && children}
        </>
    );
}

export function Delegation({
    ally,
    review,
    draft,
}: {
    ally: Ally;
    review?: Review;
    draft: Draft;
}) {
    const [expanded, setExpanded] = useState(false);
    if (!ally.fighters.length) return null;
    return (
        <Stack>
            <SplitRow>
                <SectionHeading level={2}>Delegation</SectionHeading>
                <Button
                    size="sm"
                    variant="ghost"
                    disabled={!review}
                    aria-expanded={expanded}
                    onClick={() => setExpanded(!expanded)}
                >
                    {expanded ? "Hide profiles" : "Show profiles"}
                </Button>
            </SplitRow>
            {expanded && review ? (
                <Profiles
                    fighters={ally.fighters}
                    review={review}
                    draft={draft}
                />
            ) : (
                <Text variant="body">
                    {ally.fighters
                        .filter((fighter) => fighter.ordinal === 1)
                        .map((fighter) => {
                            const copies = ally.fighters.filter(
                                (f) => f.line === fighter.line,
                            ).length;
                            return copies === 1
                                ? fighter.name
                                : copies + " × " + fighter.name;
                        })
                        .join(" · ")}
                </Text>
            )}
        </Stack>
    );
}

export function Quote({
    amount,
    rating,
    credits,
    leaving = false,
    recruiting = false,
}: {
    amount: number;
    rating: number;
    credits: number | null;
    leaving?: boolean;
    recruiting?: boolean;
}) {
    const ratingAfter = rating + (leaving ? -amount : amount);
    return (
        <Stack>
            <Tally
                facts={[
                    {
                        label: leaving
                            ? "Break alliance"
                            : recruiting
                              ? "Delegation"
                              : "Alliance tithe",
                        value: money(amount),
                        sub: "",
                        ruled: false,
                        strong: true,
                    },
                    {
                        label: "Credits",
                        value:
                            credits === null
                                ? "Unlimited"
                                : money(credits) +
                                  " → " +
                                  money(credits - amount),
                        sub: "",
                        ruled: true,
                        strong: false,
                    },
                    {
                        label: "Rating",
                        value: money(rating) + " → " + money(ratingAfter),
                        sub: "",
                        ruled: false,
                        strong: false,
                    },
                ]}
            />
            {credits !== null && credits < amount && (
                <Alert tone="warning" dismissible={false}>
                    You need {money(amount - credits)} more to{" "}
                    {leaving ? "break" : "form"} this alliance.
                </Alert>
            )}
        </Stack>
    );
}

export function FormAlliance({
    ally,
    choose,
    disabled,
    pending,
}: {
    ally: Ally;
    choose: () => void;
    disabled: boolean;
    pending: boolean;
}) {
    const pay = (
        <Button
            type="submit"
            disabled={disabled}
            busy={pending}
            variant="success"
            className="whitespace-normal"
        >
            Pay {money(ally.tithe)} and form alliance
        </Button>
    );
    if (!ally.fighters.length) return pay;
    return (
        <FormSection
            title="When do you want to add the delegation?"
            description="The delegation joins for free. Pay the tithe once either way."
        >
            <div className="grid items-stretch gap-3 sm:grid-cols-[1fr_auto_1fr]">
                <Card className="flex flex-col items-start justify-between gap-3">
                    <Stack spacing="tight">
                        <SectionHeading level={3} variant="strong">
                            Now
                        </SectionHeading>
                        <Text variant="supporting">
                            Choose equipment first. Pay when you review the
                            fighters.
                        </Text>
                    </Stack>
                    <Button
                        variant="primary"
                        disabled={disabled}
                        onClick={choose}
                    >
                        Choose fighters now
                    </Button>
                </Card>
                <Text variant="supporting" className="self-center text-center">
                    or
                </Text>
                <Card className="flex flex-col items-start justify-between gap-3">
                    <Stack spacing="tight">
                        <SectionHeading level={3} variant="strong">
                            Later
                        </SectionHeading>
                        <Text variant="supporting">
                            Start the alliance now. Add the delegation from the
                            gang sheet later.
                        </Text>
                    </Stack>
                    {pay}
                </Card>
            </div>
        </FormSection>
    );
}

export function InjuryHistory({ items }: { items?: InjuryLink[] }) {
    if (!items?.length) return null;
    return (
        <FormSection title="Previous injuries">
            {items.map(({ name, href }) => (
                <ButtonLink
                    key={href}
                    href={href}
                    size="sm"
                    className="whitespace-normal"
                >
                    View injury for {name}
                </ButtonLink>
            ))}
        </FormSection>
    );
}

export function Manage({
    active,
    ally,
    canEdit,
    recruit,
    leave,
}: {
    active: Agreement;
    ally: Ally;
    canEdit: boolean;
    recruit: () => void;
    leave: () => void;
}) {
    return (
        <Stack spacing="roomy">
            {active.choices.length > 0 && (
                <FormSection title="Alliance choices">
                    {active.choices.map((choice, i) => (
                        <Text key={i} variant="body">
                            {choice}
                        </Text>
                    ))}
                </FormSection>
            )}
            {(active.members.length > 0 || active.canRecruit) && (
                <FormSection title="Delegation">
                    {active.members.map((name, i) => {
                        const link = canEdit && active.injuries?.[i];
                        return (
                            <SplitRow key={i}>
                                <Text variant="body">{name}</Text>
                                {link && (
                                    <ButtonLink
                                        href={link.href}
                                        size="sm"
                                        aria-label={
                                            (link.recorded
                                                ? "View injury for "
                                                : "Record injury for ") + name
                                        }
                                    >
                                        {link.recorded
                                            ? "View injury"
                                            : "Record injury"}
                                    </ButtonLink>
                                )}
                            </SplitRow>
                        );
                    })}
                    {canEdit && active.canRecruit && (
                        <Stack>
                            <Text variant="supporting">
                                You have paid the tithe. Add the delegation for
                                free.
                            </Text>
                            <Button variant="primary" onClick={recruit}>
                                Add delegation
                            </Button>
                        </Stack>
                    )}
                </FormSection>
            )}
            <Terms ally={ally} />
            {canEdit && active.canBreak && (
                <Button variant="danger-outlined" onClick={leave}>
                    Break alliance ({money(ally.tithe)})
                </Button>
            )}
        </Stack>
    );
}

export function BreakAlliance({ active }: { active: Agreement }) {
    return (
        <Stack>
            <Alert tone="warning" dismissible={false}>
                You need the arbitrator’s permission to form another alliance in
                this campaign.
            </Alert>
            {active.members.length > 0 && (
                <FormSection title="Fighters leaving with their equipment">
                    {active.members.map((name, i) => (
                        <Text key={i} variant="body">
                            {name}
                        </Text>
                    ))}
                </FormSection>
            )}
            {active.consequences.map((item, i) => (
                <Text key={i} variant="body">
                    {item}
                </Text>
            ))}
        </Stack>
    );
}
