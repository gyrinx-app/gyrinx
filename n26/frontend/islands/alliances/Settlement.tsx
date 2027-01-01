import { useRef } from "react";
import { decisionResult, decisionRequest } from "../../alliances/responses";
import {
    Alert,
    Breadcrumbs,
    ButtonLink,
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
    recoveryOnly?: boolean;
    revision: string;
    onNavigate?: (href: string) => void;
};

export function Settlement(props: SettlementProps) {
    const { name, ally, power, value, credits, canPay } = props;
    const element = useRef<HTMLFormElement>(null);
    const form = useWorkflowForm({
        values: {
            request_key: props.requestKey,
            revision: props.revision,
            decision: "",
        },
        errors: {},
        ...decisionRequest(props.href),
        csrfToken: props.csrfToken,
        recoveryKey: props.recoveryKey,
        onNavigate: props.onNavigate,
        interpret(status, data): WorkflowResult | null {
            return decisionResult(
                status,
                data,
                form.recoveredSubmission?.body.get("request_key") ??
                    props.requestKey,
                form.uncertain,
            );
        },
    });
    const choice = form.values.decision;
    const recoveryHref =
        props.href +
        "?recover=1&request_key=" +
        encodeURIComponent(
            form.recoveredSubmission?.body.get("request_key") ??
                props.requestKey,
        );
    function reload() {
        form.recoverAt(
            form.uncertain ? recoveryHref : props.href,
            element.current ?? undefined,
        );
    }
    const label =
        choice === "pay"
            ? "Pay " + money(value) + " to keep " + name
            : "Release " + name;
    function select(next: "pay" | "release") {
        form.clearFeedback();
        form.setValues({ ...form.values, decision: next });
    }
    return (
        <WorkflowPage
            ref={element}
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
                    !props.recoveryOnly &&
                    choice &&
                    !form.frozen &&
                    (choice !== "pay" || canPay)
                ) {
                    window.history.replaceState(
                        history.state,
                        "",
                        recoveryHref,
                    );
                    void form.submit(
                        new URLSearchParams({
                            request_key: props.requestKey,
                            revision: props.revision,
                            decision: choice,
                        }),
                        new URLSearchParams({ label }),
                    );
                }
            }}
            footer={
                props.recoveryOnly && !form.uncertain ? (
                    <ButtonLink href={props.gangHref}>Gang sheet</ButtonLink>
                ) : (
                    <CommandActions
                        cancelUrl={form.frozen ? "" : props.gangHref}
                        cancelLabel="Decide later"
                        workflow={{
                            ...form,
                            reloadSession: form.reloadSession && reload,
                        }}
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
                )
            }
        >
            <FormSection title={name} description={ally + " · " + power}>
                <input
                    type="hidden"
                    name="request_key"
                    value={props.requestKey}
                />
                <input type="hidden" name="revision" value={props.revision} />
                {form.uncertain ? (
                    <Text variant="body">
                        {form.recoveredSubmission?.labels.get("label") ?? label}
                    </Text>
                ) : props.recoveryOnly ? (
                    <Text variant="body">
                        This awakening has already been settled.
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
                                name="decision"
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
                                name="decision"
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
