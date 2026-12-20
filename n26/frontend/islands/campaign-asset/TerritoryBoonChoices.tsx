import { useId, useLayoutEffect, useState, type ReactNode } from "react";
import { fieldErrors } from "../../http/command";
import {
    Button,
    ButtonLink,
    Text,
    FieldErrorSummary,
    FieldErrors,
    FormActions,
    type WorkflowResult,
    useWorkflowForm,
    RadioOption,
    FormSection,
} from "../../ui";
import type { AssetDetails, BoonChoice } from "./CampaignAsset";
import {
    readTerritory,
    territoryRead,
    type ChoiceContext,
    type TerritoryRead,
} from "./territoryRead";

export type TerritoryBoonChoicesProps = {
    detailUrl: string;
    details: AssetDetails;
    otherChoices: { label: string; choices: BoonChoice[] }[];
    requestKey: string;
    revision: string;
    groups: {
        key: string;
        label: string;
        selected: string;
        options: {
            value: string;
            label: string;
            description: string;
            disabled: boolean;
        }[];
    }[];
    showLabels?: boolean;
    effects: { name: string; text: string }[];
    saveUrl: string;
    csrfToken: string;
    recoveryKey: string;
    snapshot: string;
};

function values(editor: TerritoryBoonChoicesProps): Record<string, string> {
    return {
        snapshot: editor.snapshot,
        request_key: editor.requestKey,
        recovery_key: editor.recoveryKey,
        ...Object.fromEntries(
            editor.groups.map((group) => [
                "choice_" + group.key,
                group.selected,
            ]),
        ),
    };
}

export function TerritoryBoonChoices({
    editor: props,
    context,
    onSave,
    onReview,
    onStatus,
    busy,
    stale,
    children,
}: {
    editor: TerritoryBoonChoicesProps | null;
    context: ChoiceContext;
    onSave: (read: TerritoryRead) => void;
    onReview: (read: TerritoryRead) => void;
    onStatus: (status: { dirty: boolean; frozen: boolean }) => void;
    busy: boolean;
    stale: boolean;
    children?: ReactNode;
}) {
    const id = useId();
    const groups = props?.groups ?? [];
    const effects = props?.effects ?? [];
    const showLabels = props?.showLabels ?? groups.length > 1;
    const original = props
        ? values(props)
        : {
              snapshot: "",
              request_key: "",
              recovery_key: context.recoveryKey,
          };
    const [refreshing, setRefreshing] = useState(false);
    const [refreshError, setRefreshError] = useState("");
    const form = useWorkflowForm<Record<string, string>>({
        values: original,
        // An interrupted submission from the old form has only the signed
        // snapshot and changed groups. Keep its exact payload for recovery.
        optionalRecoveryFields: Object.keys(original).filter(
            (key) => key !== "snapshot",
        ),
        errors: {},
        commandHref: context.saveUrl,
        recoveryKey: context.recoveryKey,
        csrfToken: context.csrfToken,
        refreshSession: async () =>
            (await readTerritory(context)).choiceContext.csrfToken,
        interpret(status, data): WorkflowResult | null {
            const legacy =
                form.recoveredSubmission &&
                !form.recoveredSubmission.body.has("request_key");
            if (
                !legacy &&
                (data.requestKey !== form.values.request_key ||
                    data.recoveryKey !== context.recoveryKey)
            )
                return null;
            if (
                status === 409 &&
                typeof data.error === "string" &&
                (legacy || data.code === "revision_conflict")
            )
                return { kind: "conflict", errors: { __all__: [data.error] } };
            if (
                status === 422 &&
                fieldErrors(data.errors) &&
                Object.values(data.errors).some((errors) => errors.length)
            ) {
                // A keyed rejection has already checked the receipt under
                // the gang lock. Even a lost first response is safe to edit.
                return {
                    kind: "invalid",
                    errors: data.errors,
                    terminal: !legacy,
                };
            }
            if (status === 400 && typeof data.error === "string")
                return { kind: "invalid", errors: { __all__: [data.error] } };
            if (
                status !== 200 ||
                (!legacy && typeof data.replayed !== "boolean")
            )
                return null;
            const next = territoryRead(data, context);
            if (next.editor) {
                if (next.editor.requestKey === form.values.request_key)
                    return null;
                form.setValues(values(next.editor));
            }
            onSave(next);
            window.dispatchEvent(
                new CustomEvent("toast", {
                    detail: {
                        message:
                            typeof data.message === "string"
                                ? data.message
                                : "Boons saved.",
                        variant: "success",
                        duration: 4000,
                    },
                }),
            );
            return { kind: "updated" };
        },
    });
    const needsRefresh = form.conflicted || stale;
    useLayoutEffect(() => {
        if (stale) form.summary.current?.focus();
    }, [stale, form.summary]);
    const pending = form.pending || refreshing || busy;
    const frozen = form.frozen || refreshing || stale;
    const fields = groups.map((group) => "choice_" + group.key);
    const dirty = fields.some((key) => form.values[key] !== original[key]);
    useLayoutEffect(
        () => onStatus({ dirty, frozen }),
        [dirty, frozen, onStatus],
    );
    const issues = fields.filter((key) => form.errors[key]?.length).length;
    const otherErrors = Object.entries(form.errors)
        .filter(([key]) => !fields.includes(key))
        .flatMap(([, errors]) => errors);
    const error =
        refreshError ||
        form.notice ||
        otherErrors[0] ||
        (stale
            ? "The saved boons changed. Load the latest choices to replace this draft."
            : "");
    async function refresh() {
        setRefreshing(true);
        setRefreshError("");
        try {
            const next = await readTerritory(context);
            if (form.conflicted) form.review(() => onReview(next));
            else onReview(next);
        } catch {
            setRefreshError(
                "Could not load the latest choices. Reopen the territory to check who holds it.",
            );
        } finally {
            setRefreshing(false);
        }
    }
    function save() {
        if (pending || needsRefresh || (!dirty && !form.uncertain)) return;
        const body = new URLSearchParams({
            snapshot: form.values.snapshot,
            request_key: form.values.request_key,
            recovery_key: form.values.recovery_key,
        });
        const labels = new URLSearchParams();
        for (const group of groups) {
            const key = "choice_" + group.key;
            if (form.values[key] === original[key]) continue;
            body.set(key, form.values[key]);
            const option = group.options.find(
                (option) => option.value === form.values[key],
            );
            if (option) labels.set(key, group.label + " — " + option.label);
        }
        void form.submit(body, labels);
    }
    const retained = form.recoveredSubmission;
    if (!props && !retained) return null;
    const unavailable = retained
        ? Array.from(retained.labels).filter(
              ([key]) =>
                  !groups.some(
                      (group) =>
                          "choice_" + group.key === key &&
                          group.options.some(
                              (option) =>
                                  option.value === retained.body.get(key),
                          ),
                  ),
          )
        : [];

    return (
        <div id={props ? "n26-territory-boons" : undefined}>
            <FormSection
                boxed
                title={props ? "Boons" : "Confirm previous save"}
            >
                <form
                    onSubmit={(event) => {
                        event.preventDefault();
                        void save();
                    }}
                >
                    <div className="divide-y divide-box-border">
                        {groups.map((group, index) => {
                            const name = "choice_" + group.key;
                            const errors = form.errors[name] ?? [];
                            const errorId = id + "-error-" + index;
                            return (
                                <div
                                    key={group.key}
                                    className={
                                        showLabels
                                            ? "grid min-w-0 gap-2 py-3 first:pt-0 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] sm:gap-4"
                                            : "min-w-0 py-3 first:pt-0"
                                    }
                                >
                                    <Text
                                        as="div"
                                        id={`${id}-group-${index}`}
                                        variant="small"
                                        className={
                                            showLabels ? "pt-2" : "sr-only"
                                        }
                                    >
                                        <Text as="span" variant="emphasis">
                                            {group.label}
                                        </Text>
                                    </Text>
                                    <fieldset
                                        aria-labelledby={`${id}-group-${index}`}
                                        aria-invalid={
                                            errors.length > 0 || undefined
                                        }
                                        aria-describedby={
                                            errors.length ? errorId : undefined
                                        }
                                        disabled={frozen || busy}
                                        className="min-w-0"
                                    >
                                        {group.options.map((option) => (
                                            <RadioOption
                                                key={option.value}
                                                name={`choice_${group.key}`}
                                                value={option.value}
                                                label={option.label}
                                                description={option.description}
                                                checked={
                                                    form.values[name] ===
                                                    option.value
                                                }
                                                disabled={option.disabled}
                                                onChange={() => {
                                                    form.clearFieldError(name);
                                                    form.setValues(
                                                        (previous) => ({
                                                            ...previous,
                                                            [name]: option.value,
                                                        }),
                                                    );
                                                }}
                                            />
                                        ))}
                                        <FieldErrors
                                            id={errorId}
                                            errors={errors}
                                        />
                                    </fieldset>
                                </div>
                            );
                        })}
                        {children}
                    </div>
                    {unavailable.map(([key, label]) => (
                        <Text key={key} variant="supporting">
                            Submitted {label} (no longer available).
                        </Text>
                    ))}
                    {effects.length > 0 && (
                        <div className="space-y-2 border-t border-box-border pt-3">
                            {effects.map((effect, index) => (
                                <Text
                                    key={`${index}-${effect.name}`}
                                    variant="small"
                                >
                                    <Text as="span" variant="muted">
                                        {effect.name}
                                    </Text>{" "}
                                    {effect.text}
                                </Text>
                            ))}
                        </div>
                    )}
                    {error && (
                        <FieldErrorSummary
                            ref={form.summary}
                            aria-label="Boon save errors"
                            className="my-3 space-y-2"
                        >
                            <FieldErrors errors={[error]} />
                            {form.needsSession && (
                                <ButtonLink
                                    size="sm"
                                    variant="ghost"
                                    href={context.signInHref}
                                    target="_blank"
                                    rel="noopener"
                                >
                                    Sign in again
                                </ButtonLink>
                            )}
                            {needsRefresh && (
                                <Button
                                    type="button"
                                    variant="default"
                                    disabled={pending}
                                    onClick={refresh}
                                >
                                    Load latest choices
                                </Button>
                            )}
                        </FieldErrorSummary>
                    )}
                    <FormActions
                        issueCount={issues}
                        issueRef={error ? undefined : form.summary}
                        className="border-t border-box-border pt-3"
                    >
                        <Button
                            type="submit"
                            variant="success"
                            size="sm"
                            disabled={
                                (!dirty && !form.uncertain) ||
                                pending ||
                                needsRefresh
                            }
                        >
                            {form.pending
                                ? "Saving…"
                                : form.uncertain && !needsRefresh
                                  ? "Retry save"
                                  : "Save"}
                        </Button>
                    </FormActions>
                </form>
            </FormSection>
        </div>
    );
}
