import { useEffect, useRef, useState } from "react";
import { fieldErrors } from "../../http/command";
import {
    Button,
    FieldErrorSummary,
    FieldErrors,
    FormSection,
    SplitRow,
    Text,
    showSuccessToast,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";

type Choice = {
    key: string;
    dismissal: string;
    label: string;
    restoreHref: string;
    requestKey: string;
};
export type DismissedSettings = {
    tab: "dismissed";
    action: string;
    viewer: string;
    csrfToken: string;
    choices: Choice[];
};
export function isDismissed(
    value: unknown,
    action: string,
    viewer: string,
): value is DismissedSettings {
    const panel = value as DismissedSettings | undefined;
    return (
        panel?.tab === "dismissed" &&
        panel.action === action &&
        panel.viewer === viewer &&
        !!panel.csrfToken &&
        Array.isArray(panel.choices) &&
        panel.choices.every(
            (item) =>
                !!item?.key &&
                !!item.dismissal &&
                !!item.label &&
                !!item.restoreHref &&
                !!item.requestKey,
        )
    );
}

type PanelActions = {
    onPending: (pending: boolean) => void;
    refresh: () => void;
};
export function Dismissed({
    page,
    onPending,
    refresh,
}: { page: DismissedSettings } & PanelActions) {
    const [settings, setSettings] = useState(page);
    const [pending, setPending] = useState(false);
    const next = useRef<number | null>(null);
    const buttons = useRef<Array<HTMLButtonElement | null>>([]);
    const empty = useRef<HTMLParagraphElement>(null);
    useEffect(() => {
        if (next.current === null) return;
        const index = Math.min(next.current, settings.choices.length - 1);
        (buttons.current[index] ?? empty.current)?.focus();
        next.current = null;
    }, [settings]);
    return (
        <FormSection boxed title="Dismissed choices">
            {settings.choices.length ? (
                <ul className="divide-y divide-box-border">
                    {settings.choices.map((choice, index) => (
                        <li
                            key={choice.requestKey}
                            className="py-3 first:pt-0 last:pb-0"
                        >
                            <Restore
                                choice={choice}
                                settings={settings}
                                pending={pending}
                                button={(node) => {
                                    buttons.current[index] = node;
                                }}
                                onPending={(active) => {
                                    setPending(active);
                                    onPending(active);
                                }}
                                refresh={refresh}
                                onSaved={(saved) => {
                                    next.current = index;
                                    setSettings(saved);
                                    showSuccessToast(
                                        saved.choices.some(
                                            (row) => row.key === choice.key,
                                        )
                                            ? "The earlier restore was saved. Check the current choices."
                                            : `Restored ${choice.label}.`,
                                    );
                                }}
                            />
                        </li>
                    ))}
                </ul>
            ) : (
                <p tabIndex={-1} ref={empty}>
                    <Text as="span" variant="supporting">
                        No dismissed gang choices.
                    </Text>
                </p>
            )}
        </FormSection>
    );
}

function Restore({
    choice,
    settings,
    button,
    pending,
    onPending,
    onSaved,
    refresh,
}: PanelActions & {
    choice: Choice;
    settings: DismissedSettings;
    button: (node: HTMLButtonElement | null) => void;
    pending: boolean;
    onSaved: (settings: DismissedSettings) => void;
}) {
    const { viewer, action, csrfToken } = settings;
    const form = useWorkflowForm({
        values: {
            request_key: choice.requestKey,
            dismissal: choice.dismissal,
            panel: "dismissed",
            back: action + "?tab=dismissed",
        },
        csrfToken,
        commandHref: choice.restoreHref,
        // The same slot can be dismissed again after a successful restore.
        recoveryKey: "gang-restore:" + viewer + ":" + choice.dismissal,
        errors: {},
        onPending,
        interpret(status, data): WorkflowResult | null {
            const matches = data.requestKey === form.values.request_key;
            if (
                status === 200 &&
                matches &&
                data.outcome === "completed" &&
                isDismissed(data.panel, action, viewer)
            ) {
                onSaved(data.panel);
                return { kind: "updated" };
            }
            if (
                status === 409 &&
                matches &&
                data.terminal === true &&
                fieldErrors(data.errors)
            )
                return { kind: "conflict", errors: data.errors };
            if (status === 422 && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    const errors = [form.notice, ...Object.values(form.errors).flat()].filter(
        Boolean,
    );
    const label = form.conflicted
        ? "Review choices"
        : form.uncertain
          ? "Retry restore"
          : "Restore";
    return (
        <form
            method="post"
            action={choice.restoreHref}
            onSubmit={form.save}
            data-busy="off"
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            <input
                type="hidden"
                name="request_key"
                value={form.values.request_key}
            />
            <input type="hidden" name="dismissal" value={choice.dismissal} />
            <input type="hidden" name="panel" value="dismissed" />
            <input type="hidden" name="back" value={form.values.back} />
            <SplitRow>
                <Text variant="body">{choice.label}</Text>
                <Button
                    variant="ghost"
                    size="sm"
                    type={form.conflicted ? "button" : "submit"}
                    ref={button}
                    aria-label={`${label} ${choice.label}`}
                    busy={form.pending}
                    disabled={pending}
                    onClick={
                        form.conflicted ? () => form.review(refresh) : undefined
                    }
                >
                    {label}
                </Button>
            </SplitRow>
            {errors.length > 0 && (
                <FieldErrorSummary
                    ref={form.summary}
                    aria-label="Restore errors"
                >
                    <FieldErrors errors={errors} />
                </FieldErrorSummary>
            )}
        </form>
    );
}
