import {
    Alert,
    Field,
    NativeSelect,
    RadioCard,
    RadioCards,
    SectionHeading,
    Stack,
    Text,
} from "../../ui";
import { value, type ReportDisplay } from "./types";
import type { Draft } from "./useReportDraft";

export function DelegationInjury({
    form,
    election,
}: {
    form: Draft;
    election: NonNullable<ReportDisplay["delegation"]>;
}) {
    const first = value(form, "delegation-first");
    const decision = value(form, "delegation-decision");
    const selected = election.options.find((option) => option.value === first);
    const showError = form.showErrors && !form.dirty && !!election.error;
    const mayChoose = selected && election.first === first;
    return (
        <section
            aria-labelledby="delegation-heading"
            className="min-w-0 border border-box-border bg-surface p-4 sm:p-5"
        >
            <Stack>
                <SectionHeading level={2} id="delegation-heading">
                    Delegation
                </SectionHeading>
                {election.options.length > 1 && (
                    <Field
                        label="Which delegate left the gang first?"
                        htmlFor="delegation-first"
                    >
                        <NativeSelect
                            id="delegation-first"
                            name="delegation-first"
                            value={first}
                            controlSize="lg"
                            onChange={(event) => {
                                form.change(
                                    "delegation-first",
                                    event.currentTarget.value,
                                );
                                form.change("delegation-decision", "");
                            }}
                        >
                            <option value="">Choose the first loss</option>
                            {election.options.map((option) => (
                                <option key={option.value} value={option.value}>
                                    {option.label}
                                </option>
                            ))}
                        </NativeSelect>
                    </Field>
                )}
                {mayChoose && (
                    <RadioCards
                        legend={`Replace ${selected.label}?`}
                        description="A Strong Alliance offers one replacement for the first delegate lost to injury. Declining uses that opportunity."
                        min="min(14rem, 100%)"
                        errors={showError ? [election.error] : []}
                    >
                        <RadioCard
                            name="delegation-decision"
                            value="accept"
                            label="Replace"
                            description={election.replace}
                            checked={decision === "accept"}
                            onChange={() =>
                                form.change("delegation-decision", "accept")
                            }
                        />
                        <RadioCard
                            name="delegation-decision"
                            value="decline"
                            label="Decline"
                            description={election.decline}
                            checked={decision === "decline"}
                            onChange={() =>
                                form.change("delegation-decision", "decline")
                            }
                        />
                    </RadioCards>
                )}
                {!mayChoose && showError && (
                    <Alert tone="error" dismissible={false}>
                        {election.error}
                    </Alert>
                )}
                {!form.dirty && election.summary && (
                    <Text variant="supporting">{election.summary}</Text>
                )}
            </Stack>
        </section>
    );
}
