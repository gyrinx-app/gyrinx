import { useState } from "react";
import {
    decisionResult,
    decisionUrls,
    reloadAfterSignOut,
} from "../../alliances/responses";
import {
    Alert,
    Breadcrumbs,
    FormSection,
    RadioCard,
    RadioCards,
    Text,
    WorkflowPage,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";
import { money } from "./workflow";

export type SettlementProps = {
    mode: "settle";
    gangName: string;
    gangHref: string;
    ally: string;
    name: string;
    power: string;
    value: number;
    canPay: boolean;
    credits: number | null;
    href: string;
    csrfToken: string;
    requestKey: string;
    recoveryKey: string;
    revision: string;
    onNavigate?: (href: string) => void;
};

export function Settlement(props: SettlementProps) {
    const { name, ally, power, value, credits, canPay } = props;
    const [choice, setChoice] = useState<"pay" | "release" | "">("");
    const form = useWorkflowForm({
        values: {
            request_key: props.requestKey,
            revision: props.revision,
            decision: "",
        },
        errors: {},
        ...decisionUrls(props.href),
        csrfToken: props.csrfToken,
        recoveryKey: props.recoveryKey,
        onNavigate: props.onNavigate,
        interpret(status, data): WorkflowResult | null {
            return decisionResult(
                status,
                data,
                form.values.request_key,
                form.uncertain,
            );
        },
    });
    const label =
        choice === "pay"
            ? "Pay " + money(value) + " to keep " + name
            : "Release " + name;
    function select(next: "pay" | "release") {
        form.clearFeedback();
        setChoice(next);
    }
    return (
        <WorkflowPage
            title="Settle the awakening"
            breadcrumb={
                <Breadcrumbs
                    items={[
                        {
                            label: props.gangName,
                            href: form.frozen ? undefined : props.gangHref,
                        },
                        { label: ally },
                    ]}
                />
            }
            onSubmit={(event) => {
                event.preventDefault();
                if (form.uncertain) void form.submit(new URLSearchParams());
                else if (
                    choice &&
                    !form.frozen &&
                    (choice !== "pay" || canPay)
                ) {
                    void form.submit(
                        new URLSearchParams({
                            ...form.values,
                            decision: choice,
                        }),
                        new URLSearchParams({ label }),
                    );
                }
            }}
            footer={
                <CommandActions
                    cancelUrl={form.frozen ? "" : props.gangHref}
                    cancelLabel="Decide later"
                    workflow={form}
                    onRecover={reloadAfterSignOut(form)}
                    submitLabel={
                        form.conflicted
                            ? "Review changes"
                            : form.uncertain
                              ? "Retry save"
                              : choice === "pay"
                                ? "Pay " + money(value)
                                : choice === "release"
                                  ? "Release fighter"
                                  : "Confirm choice"
                    }
                    submitDisabled={!form.uncertain && !choice}
                    variant={choice === "release" ? "danger" : "success"}
                    onReview={
                        form.conflicted
                            ? () => form.review(props.href)
                            : undefined
                    }
                />
            }
        >
            <FormSection title={name} description={ally + " · " + power}>
                {form.uncertain ? (
                    <Text variant="body">
                        {form.recoveredSubmission?.labels.get("label") ?? label}
                    </Text>
                ) : (
                    <>
                        <Text variant="body">
                            The alliance has ended. Decide whether to keep{" "}
                            {name} before forming another alliance.
                        </Text>
                        {credits !== null && (
                            <Text variant="supporting">
                                You have {money(credits)}. The fighter is worth{" "}
                                {money(value)}.
                            </Text>
                        )}
                        {!canPay && (
                            <Alert tone="warning" dismissible={false}>
                                You don’t have enough credits to keep {name}.
                                You can come back to this decision later.
                            </Alert>
                        )}
                        <RadioCards
                            legend={"Keep " + name + " or release them?"}
                        >
                            <RadioCard
                                name="settlement"
                                value="pay"
                                label={"Keep " + name + " for " + money(value)}
                                description={
                                    "The fighter stays in the gang and keeps " +
                                    power +
                                    "."
                                }
                                checked={choice === "pay"}
                                disabled={form.frozen || !canPay}
                                onChange={() => select("pay")}
                            />
                            <RadioCard
                                name="settlement"
                                value="release"
                                label={"Release " + name}
                                description="The fighter leaves the gang. You pay nothing."
                                checked={choice === "release"}
                                disabled={form.frozen}
                                onChange={() => select("release")}
                            />
                        </RadioCards>
                        {choice === "release" && (
                            <Alert tone="warning" dismissible={false}>
                                {name} will leave the gang with their equipment.
                            </Alert>
                        )}
                        {choice === "pay" && credits !== null && (
                            <Text variant="body">
                                After payment you’ll have{" "}
                                {money(credits - value)}.
                            </Text>
                        )}
                    </>
                )}
            </FormSection>
        </WorkflowPage>
    );
}
