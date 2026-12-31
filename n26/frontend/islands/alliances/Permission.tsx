import {
    decisionResult,
    decisionUrls,
    reloadAfterSignOut,
} from "../../alliances/responses";
import {
    Breadcrumbs,
    ButtonLink,
    FormSection,
    Text,
    WorkflowPage,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";

export type PermissionProps = {
    mode: "permission";
    campaign: string;
    gangName: string;
    gangHref: string;
    ally: string;
    reason: string;
    granted: boolean;
    awaitingSettlement: boolean;
    href: string;
    csrfToken: string;
    requestKey: string;
    recoveryKey: string;
    revision: string;
    onNavigate?: (href: string) => void;
};

export function Permission(props: PermissionProps) {
    const form = useWorkflowForm({
        values: { request_key: props.requestKey, revision: props.revision },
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
    const confirm = !!props.revision || form.uncertain;
    return (
        <WorkflowPage
            title={confirm ? "Allow a new alliance?" : "Alliance permission"}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        {
                            label: props.gangName,
                            href: form.frozen ? undefined : props.gangHref,
                        },
                        { label: "Alliance permission" },
                    ]}
                />
            }
            onSubmit={(event) => {
                event.preventDefault();
                if (confirm) void form.submit(new URLSearchParams(form.values));
            }}
            footer={
                confirm ? (
                    <CommandActions
                        cancelUrl={form.frozen ? "" : props.gangHref}
                        workflow={form}
                        onRecover={reloadAfterSignOut(form)}
                        submitLabel={
                            form.conflicted
                                ? "Review changes"
                                : form.uncertain
                                  ? "Retry save"
                                  : "Allow new alliance"
                        }
                        onReview={
                            form.conflicted
                                ? () => form.review(props.href)
                                : undefined
                        }
                    />
                ) : (
                    <ButtonLink href={props.gangHref}>Gang sheet</ButtonLink>
                )
            }
        >
            <FormSection title={props.gangName} description={props.campaign}>
                {props.ally && (
                    <Text variant="body">
                        {props.ally} · {props.reason}
                    </Text>
                )}
                {confirm ? (
                    <Text variant="body">
                        As campaign arbitrator, you can allow this gang to form
                        one new alliance in this campaign. The owner chooses an
                        ally and pays the tithe when they form the alliance.
                    </Text>
                ) : (
                    <Text variant="body">
                        {props.awaitingSettlement
                            ? "The owner must settle the awakening before you can allow a new alliance."
                            : props.granted
                              ? "This gang already has permission to form one new alliance."
                              : "This gang does not need permission."}
                    </Text>
                )}
            </FormSection>
        </WorkflowPage>
    );
}
