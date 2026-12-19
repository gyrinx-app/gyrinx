import { useEffect, useRef, useState } from "react";
import { fieldErrors, type FormErrors } from "../../http/command";
import { CommandActions } from "../../ui/CommandFormPage";
import {
    Alert,
    Breadcrumbs,
    Button,
    Dialog,
    Field,
    FormSection,
    Icon,
    Input,
    NativeSelect,
    SplitRow,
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
        revision: string;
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
        nextRoll: number | null;
    } | null;
    addTitle: string;
    assetLegend: string;
    assetPlaceholder: string;
    assets: { value: string; label: string }[];
    nothingTitle: string;
    nothingBody: string;
    lowLabel: string;
    highLabel: string;
    highDescription: string;
};

type Values = CampaignTableProps["values"];
type Removal = { row: Row; requestKey?: string };

function isPage(
    value: unknown,
    initial: CampaignTableProps,
): value is CampaignTableProps {
    const page = value as CampaignTableProps | undefined;
    return (
        !!page &&
        page.action === initial.action &&
        page.recoveryKey === initial.recoveryKey &&
        !!page.values?.request_key &&
        !!page.values.revision &&
        Array.isArray(page.assets) &&
        Array.isArray(page.rows) &&
        typeof page.csrfToken === "string"
    );
}

function interpret(
    status: number,
    data: Record<string, unknown>,
    initial: CampaignTableProps,
    requestKey: string,
    uncertain: boolean,
    onSaved: (page: CampaignTableProps) => void,
    onConflict: (page: CampaignTableProps) => void,
    onRejected?: (nextKey: string) => void,
): WorkflowResult | null {
    if ((status === 409 || status === 422) && fieldErrors(data.errors)) {
        if (data.recorded !== true) {
            return status === 422
                ? { kind: "invalid", errors: data.errors }
                : null;
        }
        if (data.requestKey !== requestKey || !isPage(data.page, initial))
            return null;
        if (status === 409 || uncertain) {
            onConflict(
                status === 409
                    ? data.page
                    : { ...data.page, errors: data.errors },
            );
            return { kind: "conflict", errors: data.errors };
        }
        onRejected?.(data.page.values.request_key);
        return { kind: "invalid", errors: data.errors };
    }
    if (!isPage(data.page, initial)) return null;
    if (
        status !== 200 ||
        data.requestKey !== requestKey ||
        typeof data.notice !== "string"
    )
        return null;
    onSaved(data.page);
    window.dispatchEvent(
        new CustomEvent("toast", {
            detail: {
                message: data.notice,
                variant: "success",
                duration: 4000,
            },
        }),
    );
    return { kind: "updated" };
}

function removalKey(page: CampaignTableProps) {
    return page.recoveryKey + ":remove";
}

function recoverRemoval(page: CampaignTableProps): Removal | undefined {
    try {
        const saved = sessionStorage.getItem(removalKey(page));
        if (!saved) return;
        // Match the pending submission to a server-provided row and command URL.
        // Older editors stored JSON and only sent the request key.
        const legacy = saved.startsWith("{") ? JSON.parse(saved) : null;
        const entry = legacy?.entry ?? new URLSearchParams(saved).get("entry");
        const row = page.rows.find((item) => item.entry === entry);
        if (row) return { row, requestKey: legacy?.requestKey };
    } catch {
        // The shared form reports blocked storage before making a new request.
    }
}

function RemoveEntry({
    page,
    removal,
    onCancel,
    onSaved,
    onReview,
    onReload,
}: {
    page: CampaignTableProps;
    removal: Removal;
    onCancel: () => void;
    onSaved: (page: CampaignTableProps) => void;
    onReview: (page: CampaignTableProps) => void;
    onReload?: () => void;
}) {
    const { row } = removal;
    const [minimised, setMinimised] = useState(false);
    const latest = useRef<CampaignTableProps>(undefined);
    const form = useWorkflowForm({
        values: {
            request_key: removal.requestKey ?? row.requestKey,
            revision: page.values.revision,
            entry: row.entry,
        },
        errors: {},
        commandHref: row.removeHref,
        recoveryKey: removalKey(page),
        csrfToken: page.csrfToken,
        onReload,
        interpret: (status, data): WorkflowResult | null =>
            interpret(
                status,
                data,
                page,
                form.values.request_key,
                form.uncertain,
                onSaved,
                (updated) => {
                    latest.current = updated;
                },
            ),
    });
    function cancel() {
        if (form.pending) return;
        if (form.uncertain && !form.conflicted) setMinimised(true);
        else if (form.conflicted) form.review(() => onReview(latest.current!));
        else onCancel();
    }
    if (minimised)
        return (
            <Alert dismissible={false} tone="warning">
                <SplitRow>
                    The removal of {row.label} is still unconfirmed.
                    <Button
                        autoFocus
                        size="sm"
                        onClick={() => setMinimised(false)}
                    >
                        Check removal
                    </Button>
                </SplitRow>
            </Alert>
        );
    return (
        <Dialog
            title={"Remove " + row.label + "?"}
            lead={page.title}
            pending={form.pending}
            onDismiss={cancel}
            onSubmit={form.save}
            formProps={{ action: row.removeHref, method: "post" }}
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={page.csrfToken}
            />
            <input type="hidden" name="entry" value={row.entry} />
            <input
                type="hidden"
                name="request_key"
                value={form.values.request_key}
            />
            <input type="hidden" name="revision" value={form.values.revision} />
            <Text variant="body">
                {row.band
                    ? "This removes the result for " + row.band + "."
                    : "This removes " + row.label + " from the list."}{" "}
                The campaign keeps any copies already rolled.
            </Text>
            <CommandActions
                workflow={form}
                cancelUrl={page.action}
                onDismiss={cancel}
                submitLabel={
                    form.conflicted
                        ? "Review changes"
                        : form.uncertain
                          ? "Retry save"
                          : "Remove"
                }
                variant={form.conflicted ? "primary" : "danger"}
                onReview={
                    form.conflicted
                        ? () => form.review(() => onReview(latest.current!))
                        : undefined
                }
            />
        </Dialog>
    );
}

function draftFor(page: CampaignTableProps, values: Values): Values {
    return {
        ...page.values,
        asset: values.asset,
        ...(page.rolled
            ? {
                  roll_low: values.roll_low ?? "",
                  roll_high: values.roll_high ?? "",
              }
            : {}),
    };
}

type Props = CampaignTableProps & { onReload?: () => void };

export function CampaignTable(initial: Props) {
    const [review, setReview] = useState<CampaignTableProps>();
    return (
        <TableEditor
            key={review?.values.request_key ?? initial.values.request_key}
            initial={review ?? initial}
            reviewed={!!review}
            onReview={setReview}
            onReload={initial.onReload}
        />
    );
}

function TableEditor({
    initial,
    reviewed,
    onReview,
    onReload,
}: {
    initial: CampaignTableProps;
    reviewed: boolean;
    onReview: (page: CampaignTableProps) => void;
    onReload?: () => void;
}) {
    const [page, setPage] = useState(initial);
    const [removal, setRemoval] = useState(() => recoverRemoval(initial));
    const [reviewMessage, setReviewMessage] = useState(
        reviewed && !Object.keys(initial.errors).length
            ? "Check the updated table and your selection before saving."
            : "",
    );
    const latest = useRef<CampaignTableProps>(undefined);
    const focus = useRef(reviewed ? "entry-asset" : "");
    const form = useWorkflowForm({
        values: page.values,
        optionalRecoveryFields: ["revision"],
        errors: page.errors,
        commandHref: page.action,
        csrfToken: page.csrfToken,
        recoveryKey: page.recoveryKey,
        onReload,
        interpret: (status, data): WorkflowResult | null =>
            interpret(
                status,
                data,
                page,
                form.values.request_key,
                form.uncertain,
                (saved) => {
                    form.setValues(saved.values);
                    setReviewMessage("");
                    focus.current = "entry-asset";
                    setPage(saved);
                },
                (updated) => {
                    latest.current = updated;
                },
                (nextKey) =>
                    form.setValues({ ...form.values, request_key: nextKey }),
            ),
    });
    const { values, errors } = form;
    const selectedGone =
        !!values.asset &&
        !page.assets.some((item) => item.value === values.asset);
    useEffect(() => {
        if (!focus.current) return;
        const target =
            document.getElementById(focus.current) ??
            document.getElementById("entry-asset") ??
            document.getElementById("table-results");
        focus.current = "";
        target?.focus();
    }, [page]);
    useEffect(() => {
        if (removal) return;
        // A fresh GET without that row confirms it is no longer on the table.
        try {
            sessionStorage.removeItem(removalKey(initial));
        } catch {
            /* Storage can be unavailable. */
        }
    }, [removal, initial]);

    function refreshed(next: CampaignTableProps, message = "") {
        const index = page.rows.findIndex(
            (row) => row.entry === removal?.row.entry,
        );
        const neighbour = next.rows[index] ?? next.rows[index - 1];
        focus.current = neighbour
            ? "remove-" + neighbour.entry
            : "table-results";
        form.setValues(draftFor(next, values));
        setReviewMessage(message);
        setRemoval(undefined);
        setPage(next);
    }
    function change(field: "asset" | "roll_low" | "roll_high", value: string) {
        form.setValues({ ...values, [field]: value });
        form.clearFieldError(field);
        setReviewMessage("");
    }
    const nextRoll = page.coverage?.nextRoll;
    const { save } = form;
    return (
        <>
            <WorkflowPage
                method="post"
                action={page.action}
                onSubmit={save}
                noValidate
                aria-busy={form.pending}
                title={page.title}
                lead={page.lead}
                breadcrumb={
                    <Breadcrumbs
                        items={page.breadcrumbs.map((crumb) =>
                            crumb.person
                                ? { label: <UserLink {...crumb.person} /> }
                                : { label: crumb.label, href: crumb.href },
                        )}
                    />
                }
                footer={
                    <CommandActions
                        workflow={form}
                        variant={
                            form.conflicted ? "primary" : page.submitVariant
                        }
                        cancelLabel={page.cancelLabel}
                        cancelUrl={page.cancelUrl}
                        inlineFields={["asset", "roll_low", "roll_high"]}
                        submitLabel={
                            removal
                                ? ""
                                : form.conflicted
                                  ? "Review changes"
                                  : form.uncertain
                                    ? "Retry save"
                                    : page.assets.length
                                      ? page.submitLabel
                                      : ""
                        }
                        onReview={
                            form.conflicted
                                ? () =>
                                      form.review(() => {
                                          const current = latest.current!;
                                          onReview({
                                              ...current,
                                              values: draftFor(current, values),
                                          });
                                      })
                                : undefined
                        }
                    />
                }
            >
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={page.csrfToken}
                />
                <input
                    type="hidden"
                    name="request_key"
                    value={values.request_key}
                />
                <input type="hidden" name="revision" value={values.revision} />
                <div tabIndex={-1} id="table-results">
                    <FormSection boxed title={page.listTitle}>
                        {page.coverage && (
                            <Alert
                                tone={page.coverage.tone}
                                dismissible={false}
                            >
                                {page.coverage.summary}
                                {page.coverage.lines.map((line, index) => (
                                    <span key={index} className="block">
                                        {line}
                                    </span>
                                ))}
                            </Alert>
                        )}
                        {page.rows.length ? (
                            <Table>
                                <tbody>
                                    {page.rows.map((row) => (
                                        <tr key={row.entry}>
                                            {page.rolled && (
                                                <td className="w-16 text-right tabular-nums">
                                                    <Text
                                                        as="span"
                                                        variant="muted"
                                                    >
                                                        {row.band || "—"}
                                                    </Text>
                                                </td>
                                            )}
                                            <td className="whitespace-normal! [overflow-wrap:anywhere]">
                                                {row.label}
                                            </td>
                                            <td className="text-right">
                                                <Button
                                                    type="button"
                                                    id={"remove-" + row.entry}
                                                    size="xs"
                                                    variant="ghost"
                                                    aria-label={row.removeLabel}
                                                    title={page.removeTitle}
                                                    disabled={
                                                        form.frozen || !!removal
                                                    }
                                                    onClick={() => {
                                                        setReviewMessage("");
                                                        setRemoval({ row });
                                                    }}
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
                                    ))}
                                </tbody>
                            </Table>
                        ) : (
                            <Text variant="supporting">{page.emptyList}</Text>
                        )}
                    </FormSection>
                </div>
                {reviewMessage && (
                    <Alert tone="info" key={page.values.request_key}>
                        {reviewMessage}
                    </Alert>
                )}
                <fieldset
                    disabled={form.frozen || !!removal}
                    className="contents"
                >
                    <FormSection boxed title={page.addTitle}>
                        {page.assets.length || form.uncertain ? (
                            <>
                                <Field
                                    label={page.assetLegend + " *"}
                                    htmlFor="entry-asset"
                                    errors={errors.asset}
                                >
                                    <NativeSelect
                                        name="asset"
                                        value={values.asset}
                                        onChange={(event) =>
                                            change("asset", event.target.value)
                                        }
                                    >
                                        <option value="">
                                            {page.assetPlaceholder}
                                        </option>
                                        {selectedGone && (
                                            <option
                                                value={values.asset}
                                                disabled
                                            >
                                                Unavailable
                                            </option>
                                        )}
                                        {page.assets.map((item) => (
                                            <option
                                                key={item.value}
                                                value={item.value}
                                            >
                                                {item.label}
                                            </option>
                                        ))}
                                    </NativeSelect>
                                </Field>
                                {page.rolled && (
                                    <div className="grid grid-cols-2 gap-4">
                                        <Field
                                            label={page.lowLabel}
                                            htmlFor="entry-roll-low"
                                            errors={errors.roll_low}
                                            description={
                                                nextRoll != null &&
                                                values.roll_low !==
                                                    String(nextRoll) ? (
                                                    <Button
                                                        size="xs"
                                                        variant="text"
                                                        className="px-0!"
                                                        onClick={() => {
                                                            change(
                                                                "roll_low",
                                                                String(
                                                                    nextRoll,
                                                                ),
                                                            );
                                                            document
                                                                .getElementById(
                                                                    "entry-roll-low",
                                                                )
                                                                ?.focus();
                                                        }}
                                                    >
                                                        Use roll {nextRoll}
                                                    </Button>
                                                ) : undefined
                                            }
                                        >
                                            <Input
                                                name="roll_low"
                                                type="number"
                                                min={1}
                                                inputMode="numeric"
                                                value={values.roll_low ?? ""}
                                                onChange={(event) =>
                                                    change(
                                                        "roll_low",
                                                        event.target.value,
                                                    )
                                                }
                                            />
                                        </Field>
                                        <Field
                                            label={page.highLabel}
                                            htmlFor="entry-roll-high"
                                            description={page.highDescription}
                                            errors={errors.roll_high}
                                        >
                                            <Input
                                                name="roll_high"
                                                type="number"
                                                min={1}
                                                inputMode="numeric"
                                                value={values.roll_high ?? ""}
                                                onChange={(event) =>
                                                    change(
                                                        "roll_high",
                                                        event.target.value,
                                                    )
                                                }
                                            />
                                        </Field>
                                    </div>
                                )}
                            </>
                        ) : (
                            <Alert
                                tone="info"
                                title={page.nothingTitle}
                                dismissible={false}
                            >
                                {page.nothingBody}
                            </Alert>
                        )}
                    </FormSection>
                </fieldset>
            </WorkflowPage>
            {removal && (
                <RemoveEntry
                    page={page}
                    removal={removal}
                    onReload={onReload}
                    onCancel={() => setRemoval(undefined)}
                    onSaved={refreshed}
                    onReview={(current) =>
                        refreshed(
                            current,
                            "Check the updated table before removing a result.",
                        )
                    }
                />
            )}
        </>
    );
}
