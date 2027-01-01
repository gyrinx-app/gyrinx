import { useState, type FormEvent } from "react";
import {
    Alert,
    Dialog,
    showSuccessToast,
    runCampaignDialog,
    useWorkflowForm,
    FieldErrorSummary,
    Breadcrumbs,
    Button,
    ButtonLink,
    FieldErrors,
    FormActions,
    FormSection,
    RadioCard,
    RadioCards,
    Text,
    UserLink,
    WorkflowPage,
    type BadgeMark,
} from ".";
import { fieldErrors } from "../http/command";
import { EditHolding, dialogHref, type EditHoldingProps } from "./EditHolding";
import { CommandConfirmation, type ConfirmActionProps } from "./Confirmation";

type Person = {
    name: string;
    href?: string;
    badge?: BadgeMark | null;
};

type Crumb = {
    label: string;
    href?: string;
    person?: Person | null;
};

type Gang = {
    value: string;
    label: string;
    description: string;
    checked: boolean;
};

export type AssetGangProps = {
    requestKey: string;
    recoveryKey: string;
    revision: string;
    bullets?: string[];
    presentation: "page" | "dialog";
    title: string;
    verb: string;
    action: string;
    csrfToken: string;
    cancelUrl: string;
    legend: string;
    empty: string;
    heldBy: string;
    warning?: string;
    errors: string[];
    membershipErrors: string[];
    gangs: Gang[];
    breadcrumbs: Crumb[];
};

function Choices({
    focusChoice = false,
    select,
    ...props
}: AssetGangProps & {
    focusChoice?: boolean;
    select?: (value: string) => void;
}) {
    const [selected, setSelected] = useState(
        props.gangs.find((gang) => gang.checked)?.value ?? "",
    );
    const focusValue =
        props.gangs.find((gang) => gang.checked)?.value ??
        props.gangs[0]?.value;
    return (
        <>
            {props.errors.length > 0 && <FieldErrors errors={props.errors} />}
            <FormSection boxed>
                {props.heldBy && (
                    <Text variant="supporting">
                        Currently held by {props.heldBy}.
                    </Text>
                )}
                {props.warning && (
                    <Alert tone="warning" dismissible={false}>
                        {props.warning}
                    </Alert>
                )}
                <RadioCards
                    legend={props.legend}
                    min="min(100%, 18rem)"
                    errors={props.membershipErrors}
                >
                    {props.gangs.length === 0 ? (
                        <Text variant="supporting">{props.empty}</Text>
                    ) : (
                        props.gangs.map((gang) => (
                            <RadioCard
                                key={gang.value}
                                name="membership"
                                value={gang.value}
                                label={gang.label}
                                description={gang.description}
                                wrap
                                checked={selected === gang.value}
                                autoFocus={
                                    focusChoice && gang.value === focusValue
                                }
                                onChange={() => {
                                    setSelected(gang.value);
                                    select?.(gang.value);
                                }}
                            />
                        ))
                    )}
                </RadioCards>
            </FormSection>
        </>
    );
}

export function AssetGang(props: AssetGangProps) {
    if (props.presentation === "dialog")
        return <Choices {...props} focusChoice />;
    return <OwnershipForm {...props} />;
}

export type HoldingResult = {
    message: string;
    table?: unknown;
    detail?: unknown;
    changes?: unknown;
};

type HoldingPage =
    | ({ kind: "edit" } & EditHoldingProps)
    | ({
          kind: "remove";
          fromDetail: boolean;
          campaignHref: string;
          command: NonNullable<ConfirmActionProps["command"]>;
      } & ConfirmActionProps)
    | ({ kind?: undefined } & AssetGangProps);

export function useHoldingDialog(
    onSaved: (result: HoldingResult) => void,
    {
        onNavigate,
        refresh,
    }: {
        onNavigate?: (href: string) => void;
        refresh?: () => Promise<void>;
    } = {},
) {
    const [page, setPage] = useState<HoldingPage>();
    async function open(href: string) {
        const response = await fetch(href, {
            headers: { Accept: "application/json" },
            cache: "no-store",
        });
        if (!response.ok || response.redirected)
            throw new Error("Unavailable asset");
        const data = await response.json();
        if (
            !data.action ||
            !data.csrfToken ||
            !(data.kind === "edit"
                ? data.commandHref &&
                  data.values?.snapshot &&
                  data.fields?.name &&
                  data.fields?.income
                : data.kind === "remove"
                  ? data.command?.requestKey &&
                    data.command?.revision &&
                    Array.isArray(data.alerts)
                  : data.requestKey && Array.isArray(data.gangs))
        )
            throw new Error("Invalid asset form");
        setPage(data);
    }
    function dismiss() {
        setPage(undefined);
    }
    function saved(result: HoldingResult) {
        dismiss();
        onSaved(result);
        showSuccessToast(result.message);
    }
    function review() {
        if (!page?.kind) return;
        const href = page.action;
        const back =
            page.kind === "edit"
                ? page.campaignHref + "#assets"
                : page.campaignHref;
        dismiss();
        void runCampaignDialog(async () => {
            await refresh?.();
            await open(href);
        }).catch(() =>
            onNavigate ? onNavigate(back) : window.location.assign(back),
        );
    }
    let dialog;
    if (page?.kind === "edit") {
        dialog = (
            <EditHolding
                {...page}
                onDismiss={dismiss}
                onSaved={saved}
                onReview={review}
            />
        );
    } else if (page?.kind === "remove") {
        dialog = (
            <CommandConfirmation
                page={page}
                command={page.command}
                onNavigate={onNavigate}
                dialog={{
                    href: dialogHref(page.action),
                    onDismiss: dismiss,
                    onReview: review,
                    navigateOnSave: page.fromDetail,
                    onUpdated(data) {
                        if (typeof data.message !== "string" || !data.changes)
                            return false;
                        saved({ message: data.message, changes: data.changes });
                        return true;
                    },
                }}
            />
        );
    } else if (page) {
        dialog = <OwnershipForm {...page} dismiss={dismiss} onSaved={saved} />;
    }
    return { open, dialog };
}

function OwnershipForm(
    props: AssetGangProps & {
        dismiss?: () => void;
        onSaved?: (result: HoldingResult) => void;
    },
) {
    const { dismiss } = props;
    const form = useWorkflowForm({
        values: {
            request_key: props.requestKey,
            revision: props.revision,
            membership: props.gangs.find((g) => g.checked)?.value ?? "",
        },
        errors: { membership: props.membershipErrors, __all__: props.errors },
        csrfToken: props.csrfToken,
        commandHref: props.action,
        recoveryKey: props.recoveryKey,
        interpret(status, data) {
            if (
                status === 200 &&
                data.requestKey === form.values.request_key &&
                typeof data.nextUrl === "string" &&
                new URL(data.nextUrl, location.href).origin ===
                    location.origin &&
                typeof data.message === "string"
            ) {
                if (props.onSaved) {
                    props.onSaved({
                        message: data.message,
                        table: data.table,
                        detail: data.detail,
                    });
                    return { kind: "updated" };
                }
                return { kind: "saved", nextUrl: data.nextUrl };
            }
            if (
                status === 409 &&
                typeof data.currentRevision === "string" &&
                fieldErrors(data.errors)
            )
                return { kind: "conflict", errors: data.errors };
            if ((status === 422 || status === 409) && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        void form.submit(
            new URLSearchParams({
                ...form.values,
                dialog: dismiss ? "1" : "0",
            }),
        );
    }
    const issues = form.errors.membership ?? [];
    const messages = [form.notice, ...(form.errors.__all__ ?? [])].filter(
        Boolean,
    );
    const fields = (
        <fieldset disabled={form.frozen}>
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {props.bullets ? (
                <FormSection boxed>
                    <ul className="list-disc space-y-2 pl-5">
                        {props.bullets.map((b) => (
                            <li key={b}>{b}</li>
                        ))}
                    </ul>
                </FormSection>
            ) : (
                <Choices
                    {...props}
                    errors={[]}
                    membershipErrors={issues}
                    focusChoice={!!dismiss}
                    gangs={props.gangs.map((g) => ({
                        ...g,
                        checked: g.value === form.values.membership,
                    }))}
                    select={(membership) => {
                        form.clearFieldError("membership");
                        form.setValues({ ...form.values, membership });
                    }}
                />
            )}
        </fieldset>
    );
    const actions = (
        <FormActions
            issueCount={issues.length}
            issueRef={messages.length ? undefined : form.summary}
        >
            {messages.length > 0 && (
                <FieldErrorSummary ref={form.summary} aria-label="Save errors">
                    <FieldErrors errors={messages} />
                </FieldErrorSummary>
            )}
            {dismiss ? (
                <Button
                    variant="ghost"
                    onClick={dismiss}
                    disabled={form.pending}
                >
                    Cancel
                </Button>
            ) : (
                <ButtonLink href={props.cancelUrl} variant="ghost">
                    Cancel
                </ButtonLink>
            )}
            {form.conflicted ? (
                <Button onClick={() => form.review(props.cancelUrl)}>
                    Review ownership
                </Button>
            ) : (
                <Button
                    type="submit"
                    variant={props.bullets ? "danger" : "success"}
                    busy={form.pending}
                    disabled={form.pending}
                >
                    {form.uncertain ? "Retry save" : props.verb}
                </Button>
            )}
        </FormActions>
    );
    if (dismiss)
        return (
            <Dialog
                title={props.title}
                onDismiss={dismiss}
                pending={form.pending}
                onSubmit={save}
                formProps={{ noValidate: true }}
            >
                {fields}
                {actions}
            </Dialog>
        );
    return (
        <WorkflowPage
            method="post"
            action={props.action}
            aria-busy={form.pending}
            onSubmit={save}
            title={props.title}
            noValidate
            breadcrumb={
                <Breadcrumbs
                    items={props.breadcrumbs.map((crumb) =>
                        crumb.person
                            ? { label: <UserLink {...crumb.person} /> }
                            : {
                                  label: crumb.label,
                                  href: crumb.href || undefined,
                              },
                    )}
                />
            }
            footer={actions}
        >
            {fields}
        </WorkflowPage>
    );
}
