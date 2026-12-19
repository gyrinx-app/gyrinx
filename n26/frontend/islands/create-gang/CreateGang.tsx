import { useEffect, useRef, useState } from "react";
import {
    Field,
    FieldErrors,
    FormActions,
    FormSection,
    Input,
    RadioCard,
    RadioCards,
    Stack,
    SvgArt,
    type SvgNode,
} from "../../ui";
import { ColourPicker } from "../../ui/ColourPicker";

type FieldProps = { label: string; description: string; errors: string[] };
type TextField = FieldProps & { value: string };
type GangType = {
    value: string;
    label: string;
    description: string;
    foundingBudget: number | null;
    checked: boolean;
    icon: SvgNode | null;
};

export type CreateGangProps = {
    action: string;
    submitLabel: string;
    csrfToken: string;
    errors: string[];
    name: TextField;
    gangType: FieldProps;
    gangTypes: GangType[];
    startingCredits: TextField;
    colour: TextField;
};

export function CreateGang({
    action,
    submitLabel,
    csrfToken,
    errors,
    name,
    gangType,
    gangTypes,
    startingCredits,
    colour,
}: CreateGangProps) {
    const [picked, setPicked] = useState(
        gangTypes.find((type) => type.checked)?.value,
    );
    const budget = gangTypes.find(
        (type) => type.value === picked,
    )?.foundingBudget;
    const creditsHelp =
        budget === undefined
            ? startingCredits.description
            : budget === null
              ? "Leave blank for no spending limit."
              : `Leave blank to start with ${budget.toLocaleString("en-GB")}¢.`;
    const [pending, setPending] = useState(false);
    const submitting = useRef(false);

    useEffect(() => {
        function restored(event: PageTransitionEvent) {
            if (!event.persisted) return;
            submitting.current = false;
            setPending(false);
        }
        window.addEventListener("pageshow", restored);
        return () => window.removeEventListener("pageshow", restored);
    }, []);

    return (
        <Stack
            method="post"
            action={action}
            spacing="page"
            as="form"
            aria-busy={pending}
            data-busy="off"
            onSubmit={(event) => {
                if (submitting.current) {
                    event.preventDefault();
                    return;
                }
                submitting.current = true;
                setPending(true);
            }}
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {errors.length > 0 && <FieldErrors errors={errors} />}
            <FormSection boxed title="General">
                <Field
                    label={`${name.label} *`}
                    htmlFor="gang-name"
                    description={name.description}
                    descriptionPlacement="before"
                    errors={name.errors}
                >
                    <Input
                        name="name"
                        autoComplete="off"
                        defaultValue={name.value}
                    />
                </Field>
                <RadioCards
                    legend={`${gangType.label} *`}
                    min="min(14rem, 100%)"
                    errors={gangType.errors}
                >
                    {gangTypes.map((type) => (
                        <RadioCard
                            key={type.value}
                            name="gang_type"
                            value={type.value}
                            label={type.label}
                            description={type.description}
                            wrap={false}
                            checked={picked === type.value}
                            onChange={() => setPicked(type.value)}
                            flair={
                                type.icon ? (
                                    <SvgArt node={type.icon} />
                                ) : undefined
                            }
                        />
                    ))}
                </RadioCards>
            </FormSection>
            <FormSection
                boxed
                title="Setup"
                description="Both optional, and both changeable once the gang exists."
            >
                <Field
                    label={startingCredits.label}
                    htmlFor="starting-credits"
                    description={creditsHelp}
                    descriptionPlacement="before"
                    errors={startingCredits.errors}
                >
                    <Input
                        type="number"
                        min={0}
                        inputMode="numeric"
                        name="starting_credits"
                        rightAddon="¢"
                        placeholder={
                            budget === null ? "No limit" : budget?.toString()
                        }
                        defaultValue={startingCredits.value}
                    />
                </Field>
                <ColourPicker
                    name="colour"
                    label={colour.label}
                    description={colour.description}
                    value={colour.value}
                    errors={colour.errors}
                />
            </FormSection>
            <div className="border-t border-box-border pt-6">
                <FormActions submitLabel={submitLabel} pending={pending} />
            </div>
        </Stack>
    );
}
