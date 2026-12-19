import { useEffect, useRef, useState, type FormEvent } from "react";
import {
    Button,
    Card,
    FieldErrors,
    FieldErrorSummary,
    Link,
    SectionHeading,
    Stack,
    StatusText,
    showSuccessToast,
    Text,
    UserLink,
    useWorkflowForm,
    type WorkflowResult,
    type BadgeMark,
} from ".";
import { fieldErrors } from "../http/command";

export type Invitation = {
    id: string;
    name: string;
    href: string;
    answerHref: string;
    owner: { name: string; href: string; badge: string | null } | null;
    message: string;
    requestKey: string;
    revision: string;
};

export type InvitationPanel = {
    invitations: Invitation[];
    badges: Record<string, BadgeMark>;
    csrfToken: string;
    returnHref: string;
    campaign?: boolean;
    onNavigate?: (href: string) => void;
    onDeclined?: (id: string) => void;
};

export function CampaignInvitations(props: InvitationPanel) {
    const [declined, setDeclined] = useState<string[]>([]);
    const list = useRef<HTMLUListElement>(null);
    const empty = useRef<HTMLDivElement>(null);
    const next = useRef(0);
    useEffect(() => {
        if (!declined.length) return;
        const rows = list.current?.children;
        if (rows?.length)
            rows[Math.min(next.current, rows.length - 1)]
                .querySelector("a")
                ?.focus();
        else empty.current?.focus();
    }, [declined]);
    const remaining = props.invitations.filter(
        (row) => !declined.includes(row.id),
    );
    if (!declined.length && !remaining.length) return null;
    return (
        <Stack as="section" spacing="compact">
            <SectionHeading level={2} variant="supporting-label">
                Invitations
            </SectionHeading>
            {!remaining.length ? (
                <div ref={empty} tabIndex={-1}>
                    <StatusText>No pending invitations.</StatusText>
                </div>
            ) : (
                <ul ref={list} className="grid max-w-4xl gap-4 md:grid-cols-2">
                    {remaining.map((invitation, index) => (
                        <li key={invitation.revision}>
                            <InvitationCard
                                invitation={invitation}
                                panel={props}
                                onDeclined={(message) => {
                                    showSuccessToast(message);
                                    next.current = index;
                                    setDeclined((ids) => [
                                        ...ids,
                                        invitation.id,
                                    ]);
                                    props.onDeclined?.(invitation.id);
                                }}
                            />
                        </li>
                    ))}
                </ul>
            )}
        </Stack>
    );
}

function InvitationCard({
    panel,
    invitation,
    onDeclined,
}: {
    panel: InvitationPanel;
    invitation: Invitation;
    onDeclined: (message: string) => void;
}) {
    const choice = useRef("");
    const workflow = useWorkflowForm({
        values: {
            request_key: invitation.requestKey,
            revision: invitation.revision,
        },
        errors: {},
        recoveryKey: `n26:answer:${invitation.revision}`,
        csrfToken: panel.csrfToken,
        commandHref: invitation.answerHref,
        onNavigate: panel.onNavigate,
        interpret(status, data): WorkflowResult | null {
            if ((status === 422 || status === 409) && fieldErrors(data.errors))
                return {
                    kind: status === 409 ? "conflict" : "invalid",
                    errors: data.errors,
                };
            if (
                status !== 200 ||
                data.requestKey !== workflow.values.request_key ||
                data.answer !== choice.current ||
                typeof data.notice !== "string"
            )
                return null;
            if (data.answer === "decline" && !panel.campaign) {
                onDeclined(data.notice);
                return { kind: "updated" };
            }
            if (
                typeof data.nextUrl === "string" &&
                data.nextUrl.startsWith("/") &&
                new URL(data.nextUrl, location.href).origin === location.origin
            )
                return { kind: "saved", nextUrl: data.nextUrl };
            return null;
        },
    });
    const pendingChoice =
        workflow.recoveredSubmission?.body.get("answer") || choice.current;
    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (workflow.pending || workflow.conflicted) return;
        const button = (event.nativeEvent as SubmitEvent).submitter;
        const answer = workflow.uncertain
            ? pendingChoice
            : button instanceof HTMLButtonElement
              ? button.value
              : "";
        if (answer !== "accept" && answer !== "decline") return;
        choice.current = answer;
        void workflow.submit(
            new URLSearchParams({
                ...workflow.values,
                answer,
                next: panel.returnHref,
                surface: panel.campaign ? "campaign" : "list",
            }),
        );
    }
    const person = invitation.owner;
    return (
        <Card>
            <div className="flex h-full flex-col items-start gap-4">
                <div className="min-w-0 flex-1">
                    <Text variant="name">
                        <Link href={invitation.href} tone="current">
                            {invitation.name}
                        </Link>
                    </Text>
                    <Text variant="supporting">
                        from{" "}
                        {person ? (
                            <UserLink
                                name={person.name}
                                href={person.href}
                                badge={
                                    person.badge
                                        ? panel.badges[person.badge]
                                        : null
                                }
                            />
                        ) : (
                            "an arbitrator"
                        )}
                    </Text>
                    {invitation.message && (
                        <blockquote className="mt-3 whitespace-pre-wrap border-l-2 border-box-border pl-3">
                            <Text variant="supporting">
                                {invitation.message}
                            </Text>
                        </blockquote>
                    )}
                </div>
                <form
                    action={invitation.answerHref}
                    method="post"
                    data-busy="off"
                    aria-busy={workflow.pending}
                    onSubmit={submit}
                >
                    <input
                        type="hidden"
                        name="csrfmiddlewaretoken"
                        value={panel.csrfToken}
                    />
                    <input type="hidden" name="next" value={panel.returnHref} />
                    <input
                        type="hidden"
                        name="request_key"
                        value={workflow.values.request_key}
                    />
                    <input
                        type="hidden"
                        name="revision"
                        value={workflow.values.revision}
                    />
                    {workflow.hasErrors && (
                        <FieldErrorSummary
                            ref={workflow.summary}
                            aria-label="Invitation errors"
                        >
                            <FieldErrors
                                errors={[
                                    workflow.notice,
                                    ...Object.values(workflow.errors).flat(),
                                ].filter(Boolean)}
                            />
                        </FieldErrorSummary>
                    )}
                    <div className="flex flex-wrap items-center gap-3">
                        {workflow.conflicted ? (
                            <Button
                                size="sm"
                                onClick={() =>
                                    workflow.review(panel.returnHref)
                                }
                            >
                                Review invitations
                            </Button>
                        ) : workflow.uncertain ? (
                            <Button
                                size="sm"
                                type="submit"
                                disabled={workflow.pending}
                                busy={workflow.pending}
                            >
                                {pendingChoice === "accept"
                                    ? "Retry accept"
                                    : "Retry decline"}
                            </Button>
                        ) : (
                            <>
                                <Button
                                    type="submit"
                                    name="answer"
                                    value="accept"
                                    size="sm"
                                    variant="success"
                                    disabled={workflow.pending}
                                    busy={
                                        workflow.pending &&
                                        pendingChoice === "accept"
                                    }
                                >
                                    Accept
                                </Button>
                                <Button
                                    type="submit"
                                    name="answer"
                                    value="decline"
                                    size="sm"
                                    variant="danger-outlined"
                                    disabled={workflow.pending}
                                    busy={
                                        workflow.pending &&
                                        pendingChoice === "decline"
                                    }
                                >
                                    Decline
                                </Button>
                            </>
                        )}
                    </div>
                </form>
            </div>
        </Card>
    );
}
