import { useId, useState } from "react";
import {
    Button,
    Stack,
    Text,
    ButtonLink,
    FieldErrorSummary,
    FieldErrors,
    FormActions,
    useWorkflowForm,
    RadioOption,
    FormSection,
    IncomeTooltip,
    type IncomeTooltipProps,
    CardControlsContext,
    ChoiceDismiss,
    type CardChoiceControl,
} from "../../ui";

export type TerritoryBoonChoicesProps = {
    detailUrl: string;
    details: {
        kind: string;
        catalogue: string;
        holder: string;
        holderHref: string;
        created: string;
        income: IncomeTooltipProps;
    };
    otherChoices: {
        label: string;
        choices: (CardChoiceControl & { chosen: string; dismissed: boolean })[];
    }[];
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

type EditorProps = TerritoryBoonChoicesProps & {
    onRefresh: () => Promise<TerritoryBoonChoicesProps>;
};

function choiceValues(
    editor: TerritoryBoonChoicesProps,
): Record<string, string> {
    return Object.fromEntries(
        editor.groups.map((group) => ["choice_" + group.key, group.selected]),
    );
}

export function TerritoryBoonChoices(initial: EditorProps) {
    // A holding edit refreshes income while an unsaved boon choice still
    // belongs to the original selection and its signed snapshot.
    const [saved, setSaved] = useState<{
        source: EditorProps["details"];
        editor: TerritoryBoonChoicesProps;
    }>({ source: initial.details, editor: initial });
    const props =
        saved.source === initial.details
            ? saved.editor
            : { ...saved.editor, details: initial.details };
    function setProps(editor: TerritoryBoonChoicesProps) {
        setSaved({ source: initial.details, editor });
    }
    const [revision, setRevision] = useState(0);
    return (
        <BoonForm
            key={revision}
            props={props}
            onSave={setProps}
            onRefresh={initial.onRefresh}
            onReview={(editor) => {
                setProps(editor);
                setRevision((value) => value + 1);
            }}
        />
    );
}

function BoonForm({
    props,
    onSave,
    onReview,
    onRefresh,
}: {
    props: TerritoryBoonChoicesProps;
    onSave: (editor: TerritoryBoonChoicesProps) => void;
    onReview: (editor: TerritoryBoonChoicesProps) => void;
    onRefresh: EditorProps["onRefresh"];
}) {
    const id = useId();
    const showLabels = props.showLabels ?? props.groups.length > 1;
    const original = choiceValues(props);
    const [refreshing, setRefreshing] = useState(false);
    const [refreshError, setRefreshError] = useState("");
    const form = useWorkflowForm<Record<string, string>>({
        values: { snapshot: props.snapshot, ...original },
        optionalRecoveryFields: Object.keys(original),
        errors: {},
        commandHref: props.saveUrl,
        recoveryKey: props.recoveryKey,
        csrfToken: props.csrfToken,
        interpret(status, data) {
            if (typeof data.error === "string") {
                if (status === 409)
                    return {
                        kind: "conflict",
                        errors: { choices: [data.error] },
                    };
                if (status === 400)
                    return {
                        kind: "invalid",
                        errors: { choices: [data.error] },
                    };
            }
            const editor = data.editor as TerritoryBoonChoicesProps | undefined;
            if (
                status !== 200 ||
                !editor?.snapshot ||
                !Array.isArray(editor.groups)
            )
                return null;
            form.setValues({
                snapshot: editor.snapshot,
                ...choiceValues(editor),
            });
            onSave(editor);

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
    const needsRefresh = form.conflicted;
    const pending = form.pending || refreshing;
    const error = refreshError || form.notice || form.errors.choices?.[0];
    const dirty = Object.keys(original).some(
        (key) => form.values[key] !== original[key],
    );
    async function refresh() {
        setRefreshing(true);
        try {
            const editor = await onRefresh();
            form.review(() => onReview(editor));
        } catch (failure) {
            setRefreshError(
                failure instanceof Error
                    ? failure.message
                    : "Could not load choices.",
            );
        } finally {
            setRefreshing(false);
        }
    }
    function save() {
        if (pending || needsRefresh || (!dirty && !form.uncertain)) return;
        const body = new URLSearchParams({ snapshot: props.snapshot });
        const labels = new URLSearchParams();
        for (const group of props.groups) {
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
    const unavailable = retained
        ? Array.from(retained.labels).filter(
              ([key]) =>
                  !props.groups.some(
                      (group) =>
                          "choice_" + group.key === key &&
                          group.options.some(
                              (option) =>
                                  option.value === retained.body.get(key),
                          ),
                  ),
          )
        : [];
    const details = props.details;
    return (
        <Stack spacing="page">
            <FormSection boxed title="Details">
                <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div>
                        <dt>Asset type</dt>
                        <dd>{details.kind}</dd>
                    </div>
                    {details.catalogue && (
                        <div>
                            <dt>Catalogue entry</dt>
                            <dd>{details.catalogue}</dd>
                        </div>
                    )}
                    <div>
                        <dt>Held by</dt>
                        <dd>
                            <a className="underline" href={details.holderHref}>
                                {details.holder}
                            </a>
                        </dd>
                    </div>
                    <div>
                        <dt>Income</dt>
                        <dd>
                            <IncomeTooltip {...details.income} />
                        </dd>
                    </div>
                </dl>
                <Text variant="supporting">
                    Added to the campaign {details.created}.
                </Text>
            </FormSection>
            <div id="n26-territory-boons">
                <FormSection boxed title="Boons">
                    <form
                        onSubmit={(event) => {
                            event.preventDefault();
                            void save();
                        }}
                    >
                        <div className="divide-y divide-box-border">
                            {props.groups.map((group, index) => (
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
                                        disabled={form.frozen || refreshing}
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
                                                    form.values[
                                                        "choice_" + group.key
                                                    ] === option.value
                                                }
                                                disabled={option.disabled}
                                                onChange={() => {
                                                    form.setValues(
                                                        (previous) => ({
                                                            ...previous,
                                                            ["choice_" +
                                                            group.key]:
                                                                option.value,
                                                        }),
                                                    );
                                                }}
                                            />
                                        ))}
                                    </fieldset>
                                </div>
                            ))}
                        </div>
                        {unavailable.map(([key, label]) => (
                            <Text key={key} variant="supporting">
                                Submitted {label} (no longer available).
                            </Text>
                        ))}
                        {props.effects.length > 0 && (
                            <div className="space-y-2 border-t border-box-border pt-3">
                                {props.effects.map((effect, index) => (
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
                                className="mt-3"
                            >
                                <FieldErrors errors={[error]} />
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
                        <FormActions className="border-t border-box-border pt-3">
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
                                {pending
                                    ? "Saving…"
                                    : form.uncertain
                                      ? "Retry save"
                                      : "Save"}
                            </Button>
                        </FormActions>
                    </form>
                    <CardControlsContext.Provider
                        value={{
                            csrfToken: props.csrfToken,
                            frozen: form.frozen || refreshing,
                        }}
                    >
                        {props.otherChoices.map((row) => (
                            <div key={row.label}>
                                <b>{row.label}</b>
                                {row.choices.map((choice) => (
                                    <div key={choice.key}>
                                        {choice.dismissed ? (
                                            "Dismissed"
                                        ) : choice.href ? (
                                            <ButtonLink
                                                data-busy="off"
                                                href={choice.href}
                                                className="max-w-full whitespace-normal! text-left"
                                            >
                                                {choice.resolved
                                                    ? choice.chosen
                                                    : choice.followsStatus
                                                      ? "Resolve →"
                                                      : "Choose"}
                                            </ButtonLink>
                                        ) : (
                                            choice.chosen || "—"
                                        )}
                                        <ChoiceDismiss choice={choice} />
                                    </div>
                                ))}
                            </div>
                        ))}
                    </CardControlsContext.Provider>
                </FormSection>
            </div>
        </Stack>
    );
}
