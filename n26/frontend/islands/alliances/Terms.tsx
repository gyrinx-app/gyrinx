import {
    Alert,
    Badge,
    Button,
    ButtonLink,
    Field,
    FormSection,
    Input,
    RadioCard,
    RadioCards,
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
        <FormSection
            boxed
            title={
                <>
                    {ally.name}{" "}
                    {ally.strong && (
                        <Badge color="green">Strong alliance</Badge>
                    )}
                </>
            }
        >
            <div className="grid gap-5 @3xl:grid-cols-2">
                <Rules title="Benefits" rules={ally.benefits} />
                <Rules title="Drawbacks" rules={ally.drawbacks} />
            </div>
            <Text variant="supporting">
                The tithe is {money(ally.tithe)}. You pay the same amount to
                break the alliance voluntarily.
            </Text>
        </FormSection>
    );
}

export function matchingAllies(allies: Ally[], filter: string) {
    const term = filter.trim().toLowerCase();
    return allies.filter((ally) =>
        [ally.name, ...ally.fighters.map((fighter) => fighter.name)].some(
            (name) => name.toLowerCase().includes(term),
        ),
    );
}

export function Offers({
    allies,
    chosen,
    select,
    filter,
    setFilter,
    searchable,
}: {
    allies: Ally[];
    chosen: Ally;
    select: (ally: Ally) => void;
    filter: string;
    setFilter: (value: string) => void;
    searchable: boolean;
}) {
    return (
        <FormSection boxed>
            {searchable && (
                <Field label="Find an ally or fighter" htmlFor="find-ally">
                    <Input
                        id="find-ally"
                        type="search"
                        value={filter}
                        onChange={(event) => setFilter(event.target.value)}
                    />
                </Field>
            )}
            {allies.length ? (
                <RadioCards legend="Available allies" min="16rem">
                    {allies.map((ally) => (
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
        </FormSection>
    );
}

export function Delegation({
    ally,
    review,
    draft,
    loading,
}: {
    ally: Ally;
    review?: Review;
    draft: Draft;
    loading: boolean;
}) {
    if (!ally.fighters.length) return null;
    const names = ally.fighters
        .filter((fighter) => fighter.ordinal === 1)
        .map((fighter) => {
            const copies = ally.fighters.filter(
                (f) => f.line === fighter.line,
            ).length;
            return copies === 1 ? fighter.name : copies + " × " + fighter.name;
        });
    return (
        <FormSection boxed title="Delegation">
            <Stack spacing="tight">
                <Text variant="body">{names.join(" · ")}</Text>
                {(review || loading) && (
                    <details>
                        <summary className="cursor-pointer py-2">
                            <Text variant="strong" as="span">
                                Fighter profiles
                            </Text>
                        </summary>
                        {review ? (
                            <Stack spacing="roomy">
                                <Profiles
                                    fighters={ally.fighters}
                                    review={review}
                                    draft={draft}
                                />
                            </Stack>
                        ) : (
                            <Text variant="supporting">
                                Loading fighter profiles…
                            </Text>
                        )}
                    </details>
                )}
            </Stack>
        </FormSection>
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
        <div className="flex w-full flex-col gap-2 text-center @4xl:w-auto @4xl:flex-row @4xl:items-center">
            <Button variant="primary" disabled={disabled} onClick={choose}>
                Choose fighters now
            </Button>
            <Text variant="supporting" as="span">
                or
            </Text>
            {pay}
        </div>
    );
}

function MemberInjury({ name, link }: { name: string; link?: InjuryLink }) {
    const label = link?.recorded ? "View injury" : "Record injury";
    return (
        <SplitRow>
            <Text variant="body" className="min-w-0 wrap-anywhere">
                {name}
            </Text>
            {link && (
                <ButtonLink
                    href={link.href}
                    size="sm"
                    aria-label={label + " for " + name}
                >
                    {label}
                </ButtonLink>
            )}
        </SplitRow>
    );
}

export function InjuryHistory({ items }: { items?: InjuryLink[] }) {
    if (!items?.length) return null;
    return (
        <FormSection boxed title="Previous injuries">
            {items.map((item) => (
                <MemberInjury
                    key={item.href}
                    name={item.name}
                    link={{ ...item, recorded: true }}
                />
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
                <FormSection boxed title="Alliance choices">
                    {active.choices.map((choice, i) => (
                        <Text key={i} variant="body">
                            {choice}
                        </Text>
                    ))}
                </FormSection>
            )}
            {(active.members.length > 0 || active.canRecruit) && (
                <FormSection boxed title="Delegation">
                    {active.members.map((name, i) => (
                        <MemberInjury
                            key={i}
                            name={name}
                            link={canEdit ? active.injuries?.[i] : undefined}
                        />
                    ))}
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
                <FormSection
                    boxed
                    title="Fighters leaving with their equipment"
                >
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
