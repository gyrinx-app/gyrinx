import { useEffect, useRef, useState } from "react";
import {
    CommandError,
    fieldErrors,
    postForm,
    type FormErrors,
} from "../../http/command";
import {
    Alert,
    Breadcrumbs,
    Button,
    ButtonLink,
    Field,
    FieldErrorSummary,
    FieldErrors,
    FormActions,
    FormSection,
    Icon,
    Input,
    RadioCard,
    RadioCards,
    Table,
    Text,
    UserLink,
    WorkflowPage,
    type BadgeMark,
    type WorkflowResult,
    useWorkflowForm,
} from "../../ui";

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

type Row = {
    entry: string;
    band: string;
    label: string;
    removeLabel: string;
    requestKey: string;
    removeHref: string;
};

type PendingRemove = { href: string; requestKey: string; entry: string };

export type CampaignTableProps = {
    title: string;
    lead: string;
    action: string;
    csrfToken: string;
    submitLabel: string;
    submitVariant: "primary" | "success";
    cancelUrl: string;
    cancelLabel: string;
    recoveryKey: string;
    breadcrumbs: Crumb[];
    errors: FormErrors;
    values: {
        request_key: string;
        asset: string;
        roll_low?: string;
        roll_high?: string;
    };
    rolled: boolean;
    listTitle: string;
    emptyList: string;
    removeTitle: string;
    rows: Row[];
    coverage: {
        tone: "success" | "warning";
        summary: string;
        lines: string[];
    } | null;
    addTitle: string;
    assetLegend: string;
    assetDescription: string;
    assets: { value: string; label: string }[];
    nothingTitle: string;
    nothingBody: string;
    lowLabel: string;
    lowDescription: string;
    highLabel: string;
    highDescription: string;
};

const UNCONFIRMED =
    "An earlier save has not been confirmed. Retry it before making another change.";

function interpret(
    status: number,
    data: Record<string, unknown>,
): WorkflowResult | null {
    if (status === 200 && typeof data.nextUrl === "string")
        return { kind: "saved", nextUrl: data.nextUrl };
    if ((status === 422 || status === 409) && fieldErrors(data.errors))
        return { kind: "invalid", errors: data.errors };
    return null;
}

function readPending(key: string): PendingRemove | null {
    try {
        const raw = sessionStorage.getItem(key);
        if (!raw) return null;
        const data = JSON.parse(raw) as PendingRemove;
        if (!data.href || !data.requestKey || !data.entry) return null;
        return data;
    } catch {
        return null;
    }
}

export function CampaignTable({
    onNavigate,
    onReload,
    ...props
}: CampaignTableProps & {
    onNavigate?: (url: string) => void;
    onReload?: () => void;
}) {
    const form = useWorkflowForm({
        values: props.values,
        errors: props.errors,
        commandHref: props.action,
        csrfToken: props.csrfToken,
        recoveryKey: props.recoveryKey,
        onNavigate,
        interpret,
    });
    const {
        values,
        setValues,
        errors,
        pending,
        uncertain,
        notice,
        summary,
        hasErrors,
        save,
    } = form;
    const removeStore = `${props.recoveryKey}:remove`;
    const [pendingRemove, setPendingRemove] = useState<PendingRemove | null>(
        () => readPending(removeStore),
    );
    const warnOnUnload = useRef(pendingRemove !== null);
    const [removeNotice, setRemoveNotice] = useState(
        pendingRemove ? UNCONFIRMED : "",
    );
    const [removeBusy, setRemoveBusy] = useState(false);

    useEffect(() => {
        if (
            pendingRemove &&
            !props.rows.some((row) => row.entry === pendingRemove.entry)
        ) {
            sessionStorage.removeItem(removeStore);
            warnOnUnload.current = false;
            setPendingRemove(null);
            setRemoveNotice("");
        }
    }, [pendingRemove, props.rows, removeStore]);

    useEffect(() => {
        const restore = (event: PageTransitionEvent) => {
            if (!event.persisted) return;
            if (readPending(removeStore) || warnOnUnload.current)
                (onReload ?? (() => window.location.reload()))();
        };
        window.addEventListener("pageshow", restore);
        return () => window.removeEventListener("pageshow", restore);
    }, [onReload, removeStore]);

    useEffect(() => {
        const warn = (event: BeforeUnloadEvent) => {
            if (!warnOnUnload.current) return;
            event.preventDefault();
            event.returnValue = true;
        };
        window.addEventListener("beforeunload", warn);
        return () => window.removeEventListener("beforeunload", warn);
    }, []);

    async function removeEntry(row: Row) {
        if (removeBusy || form.frozen) return;
        const command =
            pendingRemove?.entry === row.entry
                ? pendingRemove
                : {
                      href: row.removeHref,
                      requestKey: row.requestKey,
                      entry: row.entry,
                  };
        const retrying = pendingRemove !== null;
        warnOnUnload.current = true;
        setRemoveBusy(true);
        setRemoveNotice("");
        try {
            try {
                sessionStorage.setItem(removeStore, JSON.stringify(command));
            } catch {
                throw new CommandError(
                    "Your browser could not keep this save for recovery. Allow this site to store data, then try again.",
                    "rejected",
                );
            }
            setPendingRemove(command);
            const body = new URLSearchParams({
                request_key: command.requestKey,
            });
            const { status, data } = await postForm(
                command.href,
                body,
                props.csrfToken,
            );
            const result = interpret(status, data);
            if (result?.kind === "saved") {
                sessionStorage.removeItem(removeStore);
                warnOnUnload.current = false;
                setPendingRemove(null);
                setRemoveNotice("");
                setRemoveBusy(false);
                (onNavigate ?? ((url: string) => window.location.assign(url)))(
                    result.nextUrl,
                );
                return;
            }
            if (result?.kind === "invalid") {
                if (!retrying) {
                    sessionStorage.removeItem(removeStore);
                    warnOnUnload.current = false;
                    setPendingRemove(null);
                }
                setRemoveNotice(
                    result.errors.__all__?.[0] ??
                        result.errors.request_key?.[0] ??
                        "Check the form and try again.",
                );
                return;
            }
            throw new CommandError(UNCONFIRMED, "unknown");
        } catch (error) {
            const problem =
                error instanceof CommandError
                    ? error
                    : new CommandError(UNCONFIRMED, "unknown");
            if (problem.outcome === "rejected" && !retrying) {
                try {
                    sessionStorage.removeItem(removeStore);
                } catch (failure) {
                    if (!(failure instanceof DOMException)) throw failure;
                }
                warnOnUnload.current = false;
                setPendingRemove(null);
            }
            setRemoveNotice(problem.message);
        } finally {
            setRemoveBusy(false);
        }
    }

    const rolls = props.rolled
        ? {
              low: values.roll_low ?? "",
              high: values.roll_high ?? "",
          }
        : null;

    return (
        <WorkflowPage
            method="post"
            action={props.action}
            onSubmit={save}
            aria-busy={pending || removeBusy}
            title={props.title}
            lead={props.lead}
            breadcrumb={
                <Breadcrumbs
                    items={props.breadcrumbs.map((crumb) =>
                        crumb.person
                            ? { label: <UserLink {...crumb.person} /> }
                            : { label: crumb.label, href: crumb.href },
                    )}
                />
            }
            footer={
                <FormActions>
                    <ButtonLink href={props.cancelUrl} variant="ghost">
                        {props.cancelLabel}
                    </ButtonLink>
                    {(props.assets.length > 0 || uncertain) && (
                        <Button
                            type="submit"
                            variant={props.submitVariant}
                            busy={pending}
                            disabled={pending || pendingRemove !== null}
                        >
                            {uncertain ? "Retry save" : props.submitLabel}
                        </Button>
                    )}
                </FormActions>
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            <input
                type="hidden"
                name="request_key"
                value={values.request_key}
            />
            {values.asset === "" && (
                <input type="hidden" name="asset" value="" />
            )}
            {(hasErrors || removeNotice) && (
                <FieldErrorSummary ref={summary} aria-label="Save errors">
                    <FieldErrors
                        errors={[
                            ...(errors.__all__ ?? []),
                            ...(errors.request_key ?? []),
                            ...(notice ? [notice] : []),
                            ...(removeNotice ? [removeNotice] : []),
                        ]}
                    />
                    {!notice &&
                        !removeNotice &&
                        !errors.__all__?.length &&
                        !errors.request_key?.length && (
                            <p>Check the highlighted fields.</p>
                        )}
                </FieldErrorSummary>
            )}
            <FormSection boxed title={props.listTitle}>
                {props.coverage && (
                    <Alert tone={props.coverage.tone} dismissible={false}>
                        {props.coverage.summary}
                        {props.coverage.lines.map((line) => (
                            <span key={line} className="block">
                                {line}
                            </span>
                        ))}
                    </Alert>
                )}
                {props.rows.length > 0 ? (
                    <Table>
                        <tbody>
                            {props.rows.map((row) => {
                                const retrying =
                                    pendingRemove?.entry === row.entry;
                                return (
                                    <tr key={row.entry}>
                                        <td className="w-16 text-right tabular-nums">
                                            <Text as="span" variant="muted">
                                                {row.band}
                                            </Text>
                                        </td>
                                        <td>{row.label}</td>
                                        <td className="text-right">
                                            <Button
                                                type="button"
                                                size="xs"
                                                variant="ghost"
                                                aria-label={
                                                    retrying
                                                        ? "Retry save"
                                                        : row.removeLabel
                                                }
                                                title={props.removeTitle}
                                                busy={retrying && removeBusy}
                                                disabled={
                                                    pending ||
                                                    removeBusy ||
                                                    (pendingRemove !== null &&
                                                        !retrying)
                                                }
                                                onClick={() => removeEntry(row)}
                                            >
                                                <span className="n26-icon-only">
                                                    <Icon
                                                        name="x"
                                                        className="size-4"
                                                    />
                                                </span>
                                            </Button>
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </Table>
                ) : (
                    <Text variant="supporting">{props.emptyList}</Text>
                )}
            </FormSection>
            <fieldset
                disabled={form.frozen || pendingRemove !== null}
                className="contents"
            >
                <FormSection boxed title={props.addTitle}>
                    {props.assets.length > 0 ? (
                        <RadioCards
                            legend={props.assetLegend}
                            description={props.assetDescription}
                            min="12rem"
                            errors={errors.asset}
                        >
                            {props.assets.map((asset) => (
                                <RadioCard
                                    key={asset.value}
                                    name="asset"
                                    value={asset.value}
                                    label={asset.label}
                                    checked={values.asset === asset.value}
                                    onChange={() =>
                                        setValues({
                                            ...values,
                                            asset: asset.value,
                                        })
                                    }
                                />
                            ))}
                        </RadioCards>
                    ) : (
                        <Alert
                            tone="info"
                            title={props.nothingTitle}
                            dismissible={false}
                        >
                            {props.nothingBody}
                        </Alert>
                    )}
                    {rolls && (
                        <div className="grid gap-4 sm:grid-cols-2">
                            <Field
                                label={props.lowLabel}
                                htmlFor="entry-roll-low"
                                description={props.lowDescription}
                                errors={errors.roll_low}
                            >
                                <Input
                                    name="roll_low"
                                    type="number"
                                    min={1}
                                    inputMode="numeric"
                                    value={rolls.low}
                                    onChange={(event) =>
                                        setValues({
                                            ...values,
                                            roll_low: event.target.value,
                                        })
                                    }
                                />
                            </Field>
                            <Field
                                label={props.highLabel}
                                htmlFor="entry-roll-high"
                                description={props.highDescription}
                                errors={errors.roll_high}
                            >
                                <Input
                                    name="roll_high"
                                    type="number"
                                    min={1}
                                    inputMode="numeric"
                                    value={rolls.high}
                                    onChange={(event) =>
                                        setValues({
                                            ...values,
                                            roll_high: event.target.value,
                                        })
                                    }
                                />
                            </Field>
                        </div>
                    )}
                </FormSection>
            </fieldset>
        </WorkflowPage>
    );
}
