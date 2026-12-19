import { useEffect, useState, type FormEvent } from "react";
import {
    Alert,
    Field,
    FormSection,
    Input,
    NativeSelect,
    RadioCard,
    RadioCards,
    Text,
    WorkflowPage,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";
import { fieldErrors, type FormErrors } from "../../http/command";
import {
    isForm,
    isResult,
    trail,
    useRetryGuard,
    type DiceActions,
    type DiceDetails,
} from "./dice";
import {
    CampaignRollAttribution,
    type CampaignRollAttributionProps,
} from "./CampaignRollAttribution";
import {
    CampaignRollSource,
    type CampaignRollSourceProps,
} from "./CampaignRollSource";

type Choice = {
    id: string;
    name: string;
    label: string;
    value: string;
    errors: string[];
    options: Array<{ value: string; label: string }>;
};

export type RecordCampaignRollProps = DiceDetails & {
    kind: "new";
    warning: string;
    requestKeyErrors: string[];
    reason: { value: string; errors: string[] };
    dice: {
        value: string;
        errors: string[];
        choices: Array<{ value: string; label: string }>;
    };
    source: CampaignRollSourceProps;
    attribution: CampaignRollAttributionProps;
    battle: Choice;
};

function initial(page: RecordCampaignRollProps) {
    return {
        request_key: page.source.requestKey,
        reason: page.reason.value,
        dice: page.dice.value,
        count: page.source.count,
        source: page.source.source,
        rolled: page.source.rolled,
        modifier: page.source.modifier,
        modifier_application: page.source.modifierApplication,
        gang: page.attribution.gang,
        miniature: page.attribution.miniature,
        battle: page.battle.value,
    };
}
type Values = ReturnType<typeof initial>;
type Props = DiceActions & { page: RecordCampaignRollProps };
type Draft = {
    page: RecordCampaignRollProps;
    values: Values;
    labels: URLSearchParams;
};

export function RecordCampaignRoll(props: Props) {
    const [draft, setDraft] = useState<Draft | null>(null);
    return (
        <RollForm
            {...props}
            key={draft?.page.source.requestKey ?? props.page.source.requestKey}
            page={draft?.page ?? props.page}
            draft={draft}
            onReview={setDraft}
        />
    );
}

function RollForm({
    page,
    draft,
    headingRef,
    onRetry,
    onPending,
    onSaved,
    onReview,
}: Props & {
    draft: Draft | null;
    onReview: (draft: Draft) => void;
}) {
    const [latest, setLatest] = useState(page);
    const [badNumber, setBadNumber] = useState<FormErrors>({});
    const [labels, setLabels] = useState(draft?.labels);
    const form = useWorkflowForm({
        values: draft?.values ?? initial(page),
        errors: {
            __all__: [...page.errors, ...page.requestKeyErrors],
            reason: page.reason.errors,
            dice: page.dice.errors,
            count: page.source.countErrors,
            source: page.source.sourceErrors,
            rolled: page.source.rolledErrors,
            modifier: page.source.modifierErrors,
            modifier_application: page.source.modifierApplicationErrors,
            gang: page.attribution.gangErrors,
            miniature: page.attribution.miniatureErrors,
            battle: page.battle.errors,
        },
        commandHref: page.action,
        csrfToken: latest.csrfToken,
        recoveryKey: page.recoveryKey,
        onPending,
        interpret(status, data): WorkflowResult | null {
            const next = data.page;
            if (data.requestKey !== form.values.request_key) return null;
            if (
                status === 200 &&
                isResult(next, page) &&
                typeof data.notice === "string"
            ) {
                onSaved(next, data.notice);
                return { kind: "updated" };
            }
            if (
                (status === 422 || status === 409) &&
                isForm(next, page) &&
                next.source.requestKey !== data.requestKey &&
                (!form.uncertain || data.recorded === true) &&
                fieldErrors(data.errors)
            ) {
                setLatest(next);
                if (status === 409 || form.uncertain)
                    return { kind: "conflict", errors: data.errors };
                form.setValues({
                    ...form.values,
                    request_key: next.source.requestKey,
                });
                return { kind: "invalid", errors: data.errors };
            }
            return null;
        },
    });

    useRetryGuard(form.uncertain, onRetry);
    const { values, frozen, summary } = form;
    const errors: FormErrors = { ...form.errors, ...badNumber };
    useEffect(() => {
        if (Object.keys(badNumber).length) summary.current?.focus();
    }, [badNumber, summary]);

    function change(changes: Partial<Values>) {
        if (frozen) return;
        for (const key of Object.keys(changes)) {
            form.clearFieldError(key);
            if (badNumber[key]) setBadNumber({});
        }
        if ("source" in changes || "count" in changes || "dice" in changes) {
            form.clearFieldError("rolled");
            if ("source" in changes && badNumber.rolled) setBadNumber({});
        }
        form.setValues({ ...values, ...changes });
    }

    // Keep a removed choice identifiable until the player replaces it.
    const names = form.recoveredSubmission?.labels ?? labels;
    function choices(
        name: "gang" | "miniature" | "battle",
        options: Choice["options"],
    ) {
        const selected = values[name];
        if (!selected || options.some((option) => option.value === selected))
            return options;
        const label = names?.get(name);
        return [
            ...options,
            {
                value: selected,
                label: label ? label + " (unavailable)" : "No longer available",
            },
        ];
    }
    const models = latest.attribution.models.filter(
        (model) => model.gang === values.gang,
    );
    function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (form.pending || form.conflicted) return;
        if (form.uncertain) {
            void form.submit(new URLSearchParams(values));
            return;
        }
        const elements = event.currentTarget.elements;
        // A partially typed number can look nonempty and still submit an empty string.
        for (const name of ["count", "rolled", "modifier"]) {
            const input = elements.namedItem(name);
            if (
                input instanceof HTMLInputElement &&
                !input.disabled &&
                input.validity.badInput
            ) {
                setBadNumber({ [name]: ["Enter a whole number."] });
                return;
            }
        }
        const selected = new URLSearchParams();
        const options = {
            gang: latest.attribution.gangs,
            miniature: models,
            battle: latest.battle.options,
        };
        for (const name of ["gang", "miniature", "battle"] as const) {
            if (!values[name]) continue;
            const choice = options[name].find(
                (option) => option.value === values[name],
            );
            selected.set(name, choice?.label ?? names?.get(name) ?? "");
        }
        setLabels(selected);
        void form.submit(
            new URLSearchParams({
                ...values,
                rolled: values.source === "manual" ? values.rolled : "",
            }),
            selected,
        );
    }

    return (
        <WorkflowPage
            method="post"
            action={page.action}
            noValidate
            aria-busy={form.pending}
            onSubmit={save}
            title={page.title}
            lead={page.lead}
            headingRef={headingRef}
            breadcrumb={trail(page)}
            footer={
                <CommandActions
                    workflow={{ ...form, errors }}
                    cancelUrl={page.cancelUrl}
                    inlineFields={[
                        "reason",
                        "dice",
                        "count",
                        "source",
                        "rolled",
                        "modifier",
                        "modifier_application",
                        "gang",
                        "miniature",
                        "battle",
                    ]}
                    submitLabel={
                        form.conflicted
                            ? "Review changes"
                            : form.uncertain
                              ? "Retry save"
                              : page.submitLabel
                    }
                    onReview={
                        form.conflicted
                            ? () =>
                                  form.review(() =>
                                      onReview({
                                          page: latest,
                                          labels:
                                              names ?? new URLSearchParams(),
                                          values: {
                                              ...values,
                                              request_key:
                                                  latest.source.requestKey,
                                          },
                                      }),
                                  )
                            : undefined
                    }
                />
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={latest.csrfToken}
            />
            {page.warning && <Alert dismissible={false}>{page.warning}</Alert>}
            <FormSection boxed title="The roll">
                <Field
                    label="Reason *"
                    htmlFor="roll-reason"
                    errors={errors.reason}
                >
                    <Input
                        id="roll-reason"
                        name="reason"
                        maxLength={200}
                        required
                        value={values.reason}
                        disabled={frozen}
                        onChange={(event) =>
                            change({ reason: event.target.value })
                        }
                        placeholder="e.g. Rare trade availability"
                    />
                </Field>
                <RadioCards legend="Dice *" min="6rem" errors={errors.dice}>
                    {page.dice.choices.map((option) => (
                        <RadioCard
                            key={option.value}
                            name="dice"
                            value={option.value}
                            label={option.label}
                            checked={values.dice === option.value}
                            disabled={frozen}
                            onChange={() => change({ dice: option.value })}
                        />
                    ))}
                </RadioCards>
                <Text variant="supporting">
                    D66 uses two D6s, one for tens and one for units.
                </Text>
                <CampaignRollSource
                    {...page.source}
                    {...values}
                    frozen={frozen}
                    requestKey={values.request_key}
                    modifierApplication={values.modifier_application}
                    sourceErrors={errors.source ?? []}
                    countErrors={errors.count ?? []}
                    rolledErrors={errors.rolled ?? []}
                    modifierErrors={errors.modifier ?? []}
                    modifierApplicationErrors={
                        errors.modifier_application ?? []
                    }
                    onChange={({ modifierApplication, ...changed }) =>
                        change(
                            modifierApplication
                                ? { modifier_application: modifierApplication }
                                : changed,
                        )
                    }
                />
            </FormSection>
            <FormSection
                boxed
                title="Related to"
                description="Optionally link this roll to a gang, model or battle in this campaign."
            >
                <CampaignRollAttribution
                    {...latest.attribution}
                    gang={values.gang}
                    miniature={values.miniature}
                    gangs={choices("gang", latest.attribution.gangs)}
                    models={choices("miniature", models).map((model) => ({
                        ...model,
                        gang: values.gang,
                    }))}
                    gangErrors={errors.gang ?? []}
                    miniatureErrors={errors.miniature ?? []}
                    frozen={frozen}
                    onChange={change}
                />
                <Field
                    label={page.battle.label}
                    htmlFor={page.battle.id}
                    errors={errors.battle}
                >
                    <NativeSelect
                        id={page.battle.id}
                        name={page.battle.name}
                        disabled={frozen}
                        value={values.battle}
                        onChange={(event) =>
                            change({ battle: event.target.value })
                        }
                    >
                        {choices("battle", latest.battle.options).map(
                            (option) => (
                                <option
                                    key={option.value || "blank"}
                                    value={option.value}
                                >
                                    {option.label}
                                </option>
                            ),
                        )}
                    </NativeSelect>
                </Field>
            </FormSection>
        </WorkflowPage>
    );
}
