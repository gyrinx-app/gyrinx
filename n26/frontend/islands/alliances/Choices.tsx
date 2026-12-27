import {
    Alert,
    Button,
    CheckboxCard,
    FieldErrors,
    FormSection,
    ModelPreview,
    RadioCard,
    RadioCards,
    SectionHeading,
    SplitRow,
    Stack,
    Text,
    type ModelPreviewProps,
} from "../../ui";
import type { FormErrors } from "../../http/command";
import type { Draft, Fighter, Question, Review } from "./types";
import { choose, fighterName } from "./workflow";

type SelectionProps = {
    question: Question;
    selected: string[];
    onChange: (values: string[]) => void;
    errors?: string[];
    disabled?: boolean;
    unavailable?: Set<string>;
};

function Selection({
    question,
    selected,
    onChange,
    errors,
    disabled,
    unavailable,
}: SelectionProps) {
    const { minimum, maximum, key, prompt, options } = question;
    if (maximum === 1)
        return (
            <RadioCards
                legend={prompt}
                description={minimum ? "" : "Optional"}
                errors={errors}
            >
                {options.map((option) => (
                    <RadioCard
                        key={option.key}
                        name={key}
                        value={option.key}
                        label={option.label}
                        description={
                            unavailable?.has(option.key)
                                ? "Already chosen"
                                : option.summary
                        }
                        disabled={disabled || unavailable?.has(option.key)}
                        checked={selected.includes(option.key)}
                        onChange={() => onChange([option.key])}
                    />
                ))}
                {!minimum && (
                    <RadioCard
                        name={key}
                        value=""
                        label="None"
                        checked={selected.length === 0}
                        disabled={disabled}
                        onChange={() => onChange([])}
                    />
                )}
            </RadioCards>
        );

    return (
        <Stack as="fieldset" spacing="compact" disabled={disabled}>
            <Text as="legend" variant="strong">
                {prompt}
            </Text>
            {options.map((option) => {
                const checked = selected.includes(option.key);
                return (
                    <CheckboxCard
                        key={option.key}
                        name={key}
                        value={option.key}
                        label={option.label}
                        description={
                            unavailable?.has(option.key)
                                ? "Already chosen"
                                : option.summary
                        }
                        wrap
                        checked={checked}
                        disabled={
                            !checked &&
                            (selected.length >= maximum ||
                                unavailable?.has(option.key))
                        }
                        onCheckedChange={(checked) =>
                            onChange(
                                checked
                                    ? [...selected, option.key]
                                    : selected.filter(
                                          (value) => value !== option.key,
                                      ),
                            )
                        }
                    />
                );
            })}
            {errors?.length ? <FieldErrors errors={errors} /> : null}
        </Stack>
    );
}

export function Questions({
    review,
    draft,
    update,
    loading,
    errors,
}: {
    review: Review;
    draft: Draft;
    update: (draft: Draft, key: string) => void;
    loading: boolean;
    errors: FormErrors;
}) {
    return review.questions.map((question) => {
        const { key, prompt, target_key, options, minimum, maximum } = question;
        if (target_key && !draft.choices[target_key]?.length) return null;
        const selected = draft.choices[key] ?? [];
        if (!options.length)
            return (
                <Alert
                    key={key}
                    title={prompt}
                    tone={minimum ? "warning" : "info"}
                    dismissible={false}
                >
                    {minimum
                        ? "No eligible choices for this gang. Go back to choose another alliance."
                        : "No eligible choices for this gang. You can skip this choice."}
                </Alert>
            );
        return (
            <Stack key={key} spacing="compact">
                <Selection
                    question={question}
                    selected={selected}
                    disabled={!!target_key && loading}
                    errors={errors[key]}
                    onChange={(choices) =>
                        update(
                            {
                                ...draft,
                                choices: choose(
                                    review.questions,
                                    draft.choices,
                                    key,
                                    choices,
                                ),
                            },
                            key,
                        )
                    }
                />
                {maximum > 1 && (
                    <Text variant="supporting">
                        {minimum === maximum
                            ? `Choose ${maximum}.`
                            : minimum
                              ? `Choose between ${minimum} and ${maximum}.`
                              : `Choose up to ${maximum}.`}{" "}
                        {selected.length} selected.
                    </Text>
                )}
            </Stack>
        );
    });
}

function FighterPreview(profile: ModelPreviewProps) {
    // Before recruitment the player can only change the offered equipment.
    const details = profile.details.filter((row) =>
        row.parts.some(
            (part) => part.kind !== "choice" || part.chosen !== null,
        ),
    );
    return <ModelPreview {...profile} details={details} />;
}

export function FighterOptions({
    fighter,
    profile,
    selected,
    change,
}: {
    fighter: Fighter;
    profile: ModelPreviewProps;
    selected: string[];
    change: (selected: string[]) => void;
}) {
    const choices = fighter.groups.filter((group) => group.offersChoice);
    const picked = fighter.groups
        .flatMap((group) => group.options)
        .filter((option) => selected.includes(option.key));
    return (
        <Stack spacing="roomy">
            {choices.length > 0 && (
                <FormSection boxed>
                    {choices.map(({ choose, options }, index) => {
                        const included = (key: string) =>
                            options.some((o) => o.key === key);
                        const available = options.filter(
                            (option) => option.key,
                        );
                        // A radio choice replaces its own group's selection. It cannot
                        // repeat a granted pick still held in another group.
                        const held = new Set(
                            picked
                                .filter(
                                    (option) =>
                                        choose === "any" ||
                                        !included(option.key),
                                )
                                .flatMap(
                                    (option) => option.exclusivePickKeys ?? [],
                                ),
                        );
                        const unavailable = new Set(
                            available
                                .filter(
                                    (option) =>
                                        !selected.includes(option.key) &&
                                        option.exclusivePickKeys?.some((key) =>
                                            held.has(key),
                                        ),
                                )
                                .map((option) => option.key),
                        );
                        const prompt =
                            choose === "any" ? "Choose any" : "Choose one";
                        return (
                            <Selection
                                key={index}
                                unavailable={unavailable}
                                selected={selected.filter(included)}
                                onChange={(next) =>
                                    change([
                                        ...selected.filter(
                                            (key) => !included(key),
                                        ),
                                        ...next,
                                    ])
                                }
                                question={{
                                    key: "options-" + index,
                                    prompt:
                                        choices.length > 1
                                            ? prompt +
                                              " (" +
                                              (index + 1) +
                                              " of " +
                                              choices.length +
                                              ")"
                                            : prompt,
                                    minimum: choose === "one" ? 1 : 0,
                                    maximum:
                                        choose === "any" ? available.length : 1,
                                    target_key: "",
                                    options: available.map(({ key, name }) => ({
                                        key,
                                        label: name,
                                        summary: "",
                                    })),
                                }}
                            />
                        );
                    })}
                </FormSection>
            )}
            <FighterPreview {...profile} />
            {!choices.length && (
                <Text variant="supporting">
                    This fighter comes with the equipment shown.
                </Text>
            )}
        </Stack>
    );
}

export function Profiles({
    fighters,
    review,
    draft,
    edit,
}: {
    fighters: Fighter[];
    review: Review;
    draft: Draft;
    edit?: (index: number) => void;
}) {
    return fighters.map((fighter, index) => {
        const name = fighterName(fighter, fighters);
        const selected = draft.members[index].options;
        const options = fighter.groups
            .flatMap((group) => group.options)
            .filter((option) => selected.includes(option.key))
            .map((option) => option.name);
        return (
            <Stack
                as="section"
                key={fighter.line + "-" + fighter.ordinal}
                spacing="compact"
            >
                <SplitRow>
                    <SectionHeading level={3} variant="strong">
                        {name}
                    </SectionHeading>
                    {edit &&
                        fighter.groups.some((group) => group.offersChoice) && (
                            <Button
                                variant="ghost"
                                size="sm"
                                aria-label={`Edit ${name}`}
                                onClick={() => edit(index)}
                            >
                                Edit
                            </Button>
                        )}
                </SplitRow>
                {options.length > 0 && (
                    <Text variant="supporting">{options.join(" · ")}</Text>
                )}
                <FighterPreview {...review.profiles[index]} />
            </Stack>
        );
    });
}
