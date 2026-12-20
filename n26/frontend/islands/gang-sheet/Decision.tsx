import { useEffect, useRef, useState } from "react";
import {
    Button,
    Dialog,
    FormActions,
    InlineError,
    Text,
    useWorkflowForm,
} from "../../ui";
import { fieldErrors } from "../../http/command";
import { object, type Sheet } from "./sheet";

export type Action = "budget" | "clean" | "founding";
export type Decision = {
    kind: Action;
    title: string;
    lead: string;
    confirm: string;
    rows: string[];
    fields: Record<string, string>;
};

export function localDecision(
    sheet: Sheet,
    kind: "budget" | "clean",
): Decision | null {
    const { budget, activities } = sheet;
    if (kind === "clean") {
        const recovery = activities?.recovery;
        if (!recovery?.names.length) return null;
        return {
            kind,
            title: "Clean House?",
            lead:
                recovery.names.length === 1
                    ? "This model will return from Recovery and become Active."
                    : "These models will return from Recovery and become Active.",
            rows: recovery.names,
            confirm: "Clean House",
            fields: { revision: recovery.revision },
        };
    }
    if (
        !budget?.useHref ||
        budget.amount === null ||
        budget.remaining === null ||
        budget.remaining < 0
    )
        return null;
    return {
        kind,
        title: "Use the campaign budget?",
        lead: "Gyrinx will track this gang’s credits. Its rating and stash value count towards the budget.",
        rows: [
            `Campaign budget ${budget.amount}¢`,
            `Rating and stash ${budget.amount - budget.remaining}¢`,
            `Available credits ${budget.remaining}¢`,
        ],
        confirm: "Use campaign budget",
        fields: { revision: budget.revision },
    };
}

export function foundingDecision(
    sheet: Sheet,
    review: unknown,
): Decision | null {
    const current = sheet.activities?.founding;
    const act = current ? "finish" : "start";
    if (
        !object(review) ||
        !sheet.activities ||
        (!current && !sheet.activities.startFounding) ||
        review.act !== act ||
        typeof review.revision !== "string" ||
        typeof review.activity !== "string" ||
        (current && current.activity_id !== review.activity) ||
        !Array.isArray(review.allowances) ||
        !review.allowances.every(
            (row) =>
                typeof row?.name === "string" &&
                Number.isInteger(row.remaining),
        )
    )
        return null;
    return {
        kind: "founding",
        title: current
            ? "Complete Spend founding TP?"
            : "Start Spend founding TP?",
        lead: current
            ? "To spend any remaining points later, reopen this action in Trade Points."
            : "Equip each model at the Trading Post up to its own allowance. Complete this action before starting a Trading Post visit.",
        rows: review.allowances.map(
            (row) => `${row.name} · ${row.remaining} TP left`,
        ),
        confirm: current ? "Complete action" : "Start action",
        fields: {
            revision: review.revision,
            act,
            activity: review.activity,
            source: "sheet",
        },
    };
}

export type SaveControls = {
    recoveryKey: string;
    onSaved: (message: string) => void;
    onFrozen: (frozen: boolean) => void;
    review: () => void;
};

export function ConfirmAction({
    sheet,
    decision,
    controls,
    dismiss,
}: {
    sheet: Sheet;
    decision: Decision;
    controls: SaveControls;
    dismiss: () => void;
}) {
    const [requestKey] = useState(() => crypto.randomUUID());
    const message = useRef("");
    const href = sheet.commands![decision.kind];
    const form = useWorkflowForm({
        values: { request_key: requestKey },
        recoveryKey: controls.recoveryKey,
        errors: {},
        csrfToken: sheet.csrfToken,
        commandHref: href,
        onComplete: () => controls.onSaved(message.current),
        interpret(code, data) {
            if (
                code === 200 &&
                data.requestKey === form.values.request_key &&
                typeof data.message === "string" &&
                data.message
            ) {
                message.current = data.message;
                return { kind: "completed" };
            }
            if (
                code === 409 &&
                data.code === "sheet_changed" &&
                typeof data.error === "string"
            ) {
                return { kind: "conflict", errors: { form: [data.error] } };
            }
            if (code === 422) {
                if (typeof data.error === "string")
                    return { kind: "invalid", errors: { form: [data.error] } };
                if (fieldErrors(data.errors))
                    return { kind: "invalid", errors: data.errors };
            }
            return null;
        },
    });
    const { onFrozen } = controls;
    useEffect(() => {
        onFrozen(form.frozen);
    }, [onFrozen, form.frozen]);
    const error = form.notice || Object.values(form.errors).flat()[0];
    return (
        <Dialog
            title={decision.title}
            lead={decision.lead}
            pending={form.frozen}
            onDismiss={dismiss}
            formProps={{ action: href, method: "post" }}
            onSubmit={(event) => {
                event.preventDefault();
                if (form.pending) return;
                if (form.conflicted) {
                    form.review(controls.review);
                    return;
                }
                void form.submit(
                    new URLSearchParams({
                        ...decision.fields,
                        request_key: form.values.request_key,
                    }),
                    new URLSearchParams({ decision: JSON.stringify(decision) }),
                );
            }}
        >
            <Text
                as="ul"
                variant="small"
                className="divide-y divide-box-border"
            >
                {decision.rows.map((line, index) => (
                    <li key={index} className="break-words py-2">
                        {line}
                    </li>
                ))}
            </Text>
            {error && <InlineError>{error}</InlineError>}
            <FormActions>
                <Button
                    variant="ghost"
                    onClick={dismiss}
                    disabled={form.frozen}
                >
                    Cancel
                </Button>
                <Button type="submit" variant="success" busy={form.pending}>
                    {form.conflicted
                        ? "Review roster"
                        : form.uncertain
                          ? "Retry save"
                          : decision.confirm}
                </Button>
            </FormActions>
        </Dialog>
    );
}
