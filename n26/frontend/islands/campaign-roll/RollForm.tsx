import { useState } from "react";
import { fieldErrors } from "../../http/command";
import {
    Alert,
    Dialog,
    Text,
    FormSection,
    useWorkflowForm,
    type WorkflowResult,
    applyCampaignChanges,
    campaignViewHref,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";
import { initialRoll, RollFields, type RollValues } from "./RollFields";
import {
    validPrompt,
    validResult,
    type CampaignRollProps,
    type Prompt,
    type RollResult,
} from "./roll";

function reviewed(page: Prompt, draft: RollValues): Prompt {
    // Keep the typed fields. A withdrawn table cannot supply the new revision.
    return {
        ...page,
        table: page.tables.some((t) => t.value === draft.table)
            ? draft.table
            : page.table,
        count: page.count && { ...page.count, value: draft.count },
        rolled: { ...page.rolled, value: draft.rolled },
        avoidDuplicates: page.avoidDuplicates && {
            ...page.avoidDuplicates,
            checked: !!draft.avoid_duplicates,
        },
    };
}

export function RollForm({
    page,
    onPending,
    onSaved,
    onChange,
    onDismiss,
    openPool,
    opening,
    error,
}: {
    page: CampaignRollProps;
    onPending: (pending: boolean) => void;
    onSaved: (result: RollResult, notice: string) => void;
    onChange: (prompt: Prompt) => void;
    onDismiss: () => void;
    openPool: (href: string) => void;
    opening: boolean;
    error: string;
}) {
    const prompt = page.prompt;
    const [latest, setLatest] = useState<Prompt | null>(null);
    const form = useWorkflowForm({
        values: initialRoll(prompt),
        errors: prompt?.errors ?? {},
        commandHref: campaignViewHref(page.action),
        csrfToken: page.csrfToken,
        recoveryKey: page.recoveryKey,
        onPending,
        interpret(status, data): WorkflowResult | null {
            const { values } = form;
            if (status === 422 && !data.recorded && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            if (data.requestKey !== values.request_key) return null;
            if (
                status === 200 &&
                validResult(data.result) &&
                typeof data.notice === "string"
            ) {
                const result = data.result;
                const url = new URL(result.href, location.href);
                if (
                    result.assetType !== values.type ||
                    result.gangId !== values.gang ||
                    url.origin !== location.origin ||
                    url.pathname !== page.href ||
                    url.searchParams.get("asset_roll") !== values.request_key ||
                    !applyCampaignChanges(data.changes)
                )
                    return null;
                onSaved(result, data.notice);
                return { kind: "updated" };
            }
            if (
                (status === 409 || status === 422) &&
                data.recorded === true &&
                fieldErrors(data.errors)
            ) {
                const next = data.prompt;
                if (
                    next !== null &&
                    (!validPrompt(next) ||
                        next.assetType !== values.type ||
                        next.gangId !== values.gang ||
                        next.action !== page.action ||
                        next.requestKey === values.request_key)
                )
                    return null;
                if (!applyCampaignChanges(data.changes)) return null;
                const current = next?.tables.find(
                    (t) => t.value === values.table,
                );
                if (
                    status === 409 ||
                    form.uncertain ||
                    !next ||
                    current?.revision !== values.revision
                ) {
                    setLatest(next);
                    return { kind: "conflict", errors: data.errors };
                }
                form.setValues({ ...values, request_key: next.requestKey });
                return { kind: "invalid", errors: data.errors };
            }
            return null;
        },
    });
    const { values } = form;
    const table = prompt?.tables.find((t) => t.value === values.table);
    const retained = form.recoveredSubmission?.labels;
    const empty = prompt?.allocating && table?.availableCount === 0;
    const busy = form.pending || opening;
    function change(name: keyof RollValues, value: string) {
        if (form.frozen || opening) return;
        const next = { ...values, [name]: value };
        if (name === "table") {
            next.revision = prompt!.tables.find(
                (t) => t.value === value,
            )!.revision;
            form.clearFieldError("rolled");
        }
        if (name === "rolled" && value && prompt?.count) {
            next.count = "1";
            form.clearFieldError("count");
        }
        form.clearFieldError(name);
        form.setValues(next);
    }
    function close() {
        if (busy) return;
        if (form.conflicted) form.review(onDismiss);
        else onDismiss();
    }
    const submitLabel = prompt?.allocating
        ? values.rolled
            ? "Use my roll and allocate"
            : "Roll and allocate"
        : values.rolled
          ? "Use my roll"
          : prompt?.kind === "pool"
            ? "Add to pool"
            : "Roll";
    const fillPool = empty && !!prompt.poolHref && !form.frozen;
    return (
        <Dialog
            title={retained?.get("title") || prompt?.title || "Check your roll"}
            lead={retained ? undefined : prompt?.lead}
            pending={busy}
            footer={
                <CommandActions
                    workflow={opening ? { ...form, pending: true } : form}
                    cancelUrl=""
                    onDismiss={close}
                    cancelLabel={form.uncertain ? "Close" : "Cancel"}
                    inlineFields={
                        retained
                            ? []
                            : ["table", "rolled", "count", "avoid_duplicates"]
                    }
                    submitDisabled={
                        opening || (!!empty && !fillPool && !form.frozen)
                    }
                    submitLabel={
                        fillPool
                            ? "Roll for the pool"
                            : form.conflicted
                              ? latest
                                  ? "Review changes"
                                  : ""
                              : form.uncertain
                                ? "Retry roll"
                                : submitLabel
                    }
                    onReview={
                        fillPool
                            ? () => openPool(prompt.poolHref)
                            : form.conflicted && latest
                              ? () =>
                                    form.review(() =>
                                        onChange(reviewed(latest, values)),
                                    )
                              : undefined
                    }
                />
            }
            onDismiss={close}
            formProps={{
                method: "post",
                action: page.action,
                noValidate: true,
            }}
            onSubmit={(event) => {
                event.preventDefault();
                if (
                    busy ||
                    form.conflicted ||
                    (!form.uncertain && (!table || empty))
                )
                    return;
                // A number field can look nonempty while its DOM value is
                // empty. Never turn an incomplete manual roll into a random one.
                const rolled = event.currentTarget.elements.namedItem("rolled");
                if (
                    !form.uncertain &&
                    rolled instanceof HTMLInputElement &&
                    rolled.validity.badInput
                ) {
                    rolled.reportValidity();
                    return;
                }
                const body = new URLSearchParams(values);
                if (values.rolled) body.set("avoid_duplicates", "");
                void form.submit(
                    body,
                    new URLSearchParams({
                        title: prompt?.title ?? "",
                        table: table?.label ?? "",
                    }),
                );
            }}
        >
            {prompt && table && !retained ? (
                <RollFields
                    page={prompt}
                    values={values}
                    errors={form.errors}
                    change={change}
                    table={table}
                    frozen={form.frozen || opening}
                />
            ) : (
                <FormSection boxed>
                    <Text variant="strong">{retained?.get("table")}</Text>
                    <Text variant="body">
                        {values.rolled
                            ? "Your own roll was " + values.rolled + "."
                            : values.count && values.count !== "1"
                              ? values.count + " generated rolls."
                              : "One generated roll."}
                    </Text>
                    {values.avoid_duplicates && (
                        <Text variant="supporting">Avoid duplicates</Text>
                    )}
                </FormSection>
            )}
            {form.uncertain && !form.conflicted && (
                <Text variant="supporting">
                    Retry sends the same roll. If you close this form, you can
                    check it the next time you open a roll.
                </Text>
            )}
            {form.conflicted &&
                latest &&
                !latest.tables.some(
                    (option) => option.value === values.table,
                ) && (
                    <Alert tone="warning" dismissible={false}>
                        Your table is no longer available. Check the new table
                        before rolling.
                    </Alert>
                )}
            {error && (
                <Alert tone="error" dismissible={false}>
                    {error}
                </Alert>
            )}
        </Dialog>
    );
}
