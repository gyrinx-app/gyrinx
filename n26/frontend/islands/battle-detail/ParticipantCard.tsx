import { fieldErrors } from "../../http/command";
import {
    Button,
    ButtonLink,
    Card,
    ColorSwatch,
    FieldErrorSummary,
    FlairName,
    InlineGroup,
    Link,
    SectionHeading,
    SplitRow,
    Stack,
    Text,
    useWorkflowForm,
} from "../../ui";
import type { BattlePage, Participant } from "./battle";

type Props = {
    page: BattlePage;
    person: Participant;
    disabled: boolean;
    onPending: (value: boolean) => void;
    onNavigate?: (href: string) => void;
};

function StartReport({
    page,
    person,
    disabled,
    onPending,
    onNavigate,
    report,
}: Props & { report: NonNullable<Participant["report"]> }) {
    const form = useWorkflowForm({
        values: { request_key: report.requestKey },
        recoveryKey: `${page.recoveryKey}:report:${person.id}`,
        errors: {},
        csrfToken: page.csrfToken,
        commandHref: report.href,
        onPending,
        onNavigate,
        interpret(status, data) {
            if (
                status === 200 &&
                data.outcome === "saved" &&
                typeof data.nextUrl === "string" &&
                data.nextUrl.startsWith("/") &&
                new URL(data.nextUrl, location.href).origin === location.origin
            )
                return { kind: "saved", nextUrl: data.nextUrl };
            if (status === 422 && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    return (
        <Stack as="form" onSubmit={form.save} data-busy="off">
            <input
                type="hidden"
                name="request_key"
                value={form.values.request_key}
            />
            {form.hasErrors && (
                <FieldErrorSummary
                    aria-label={`Report errors for ${person.name}`}
                    ref={form.summary}
                    messages={[form.notice, ...Object.values(form.errors)]}
                />
            )}
            <Button
                size="sm"
                variant="primary"
                type="submit"
                busy={form.pending}
                disabled={disabled || form.pending}
                aria-label={`${form.uncertain ? "Retry" : report.label} for ${person.name}`}
            >
                {form.uncertain ? "Retry" : report.label}
            </Button>
        </Stack>
    );
}

export function ParticipantCard(props: Props) {
    const { person } = props;
    const { crew, report } = person;
    return (
        <Card className="h-full">
            <Stack spacing="roomy">
                <Stack spacing="tight">
                    <InlineGroup>
                        <Link href={person.href} tone="current">
                            <InlineGroup>
                                <ColorSwatch color={person.colour} />
                                <Text as="span" variant="strong">
                                    {person.name}
                                </Text>
                            </InlineGroup>
                        </Link>
                        {person.winner && (
                            <Text as="span" variant="supporting-label">
                                Winner
                            </Text>
                        )}
                    </InlineGroup>
                    <Text variant="supporting">
                        <FlairName
                            name={person.gangType}
                            artwork={person.artwork}
                        />
                    </Text>
                </Stack>
                <div className="border-t border-box-border pt-3">
                    <SplitRow>
                        <Stack spacing="tight">
                            <SectionHeading level={3} variant="compact">
                                Crew
                            </SectionHeading>
                            <Text variant="supporting">
                                {crew
                                    ? `${crew.starting} starting · ${crew.reserve} reinforcement${crew.reserve === 1 ? "" : "s"}`
                                    : person.hasCrew
                                      ? "Draft saved"
                                      : "Not selected"}
                            </Text>
                            {crew && (
                                <Text variant="small" className="tabular-nums">
                                    Crew rating {crew.startingRating}¢
                                </Text>
                            )}
                            {crew && crew.reserve > 0 && (
                                <Text
                                    variant="supporting"
                                    className="tabular-nums"
                                >
                                    Reinforcements rating {crew.reserveRating}¢
                                </Text>
                            )}
                        </Stack>
                        {(crew || person.editCrew) && (
                            <InlineGroup>
                                {crew && (
                                    <ButtonLink size="sm" href={crew.href}>
                                        View crew
                                    </ButtonLink>
                                )}
                                {person.editCrew && (
                                    <ButtonLink
                                        size="sm"
                                        href={person.editCrew}
                                    >
                                        {person.hasCrew
                                            ? "Edit crew"
                                            : "Select crew"}
                                    </ButtonLink>
                                )}
                            </InlineGroup>
                        )}
                    </SplitRow>
                </div>
                <div className="border-t border-box-border pt-3">
                    <SplitRow>
                        <Stack spacing="tight">
                            <SectionHeading level={3} variant="compact">
                                Post-battle actions
                            </SectionHeading>
                            <Text variant="supporting">
                                {person.reportLabel}
                            </Text>
                        </Stack>
                        {report &&
                            (report.requestKey ? (
                                <StartReport {...props} report={report} />
                            ) : (
                                <ButtonLink
                                    href={report.href}
                                    variant={
                                        person.editCrew ? "primary" : "default"
                                    }
                                    size="sm"
                                    aria-label={`${report.label} for ${person.name}`}
                                >
                                    {report.label}
                                </ButtonLink>
                            ))}
                    </SplitRow>
                </div>
            </Stack>
        </Card>
    );
}
