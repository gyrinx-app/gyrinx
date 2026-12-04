import { useEffect, useRef, useState } from "react";
import {
    Button,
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
                    description={startingCredits.description}
                    descriptionPlacement="before"
                    errors={startingCredits.errors}
                >
                    <Input
                        type="number"
                        min={0}
                        inputMode="numeric"
                        name="starting_credits"
                        rightAddon="¢"
                        placeholder="No limit"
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
                <FormActions>
                    <Button
                        type="submit"
                        variant="success"
                        busy={pending}
                        disabled={pending}
                    >
                        {submitLabel}
                    </Button>
                </FormActions>
            </div>
        </Stack>
    );
}
