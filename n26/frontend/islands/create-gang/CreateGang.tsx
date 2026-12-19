import {
    Breadcrumbs,
    Field,
    FormSection,
    Input,
    RadioCard,
    RadioCards,
    SvgArt,
    UserLink,
    type BadgeMark,
    type SvgNode,
} from "../../ui";
import { ColourPicker } from "../../ui/ColourPicker";
import { CommandFormPage } from "../../ui/CommandFormPage";
import { useCreation, type CreationProps } from "../../creation/useCreation";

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

export type CreateGangProps = CreationProps & {
    owner: { name: string; href: string; badge: BadgeMark | null };
    errors: string[];
    name: TextField;
    gangType: FieldProps;
    gangTypes: GangType[];
    startingCredits: TextField;
    colour: TextField;
};

export function CreateGang(props: CreateGangProps) {
    const { owner, name, gangType, gangTypes, startingCredits, colour } = props;
    const {
        workflow: form,
        keyInput,
        key,
        bind,
    } = useCreation(
        props,
        {
            name: name.value,
            gang_type: gangTypes.find((type) => type.checked)?.value ?? "",
            starting_credits: startingCredits.value,
            colour: colour.value,
        },
        {
            __all__: props.errors,
            name: name.errors,
            gang_type: gangType.errors,
            starting_credits: startingCredits.errors,
            colour: colour.errors,
        },
    );
    const { values, setValues, errors } = form;
    const picked = values.gang_type;
    const retained = form.recoveredSubmission?.labels;
    const selected = gangTypes.find((type) => type.value === picked);
    const previous = retained?.get("type");
    const choices =
        previous && retained && picked
            ? [
                  {
                      value: picked,
                      label: previous,
                      description: retained.get("description") ?? "",
                      icon: selected?.icon,
                  },
                  ...gangTypes.filter((type) => type.value !== picked),
              ]
            : gangTypes;
    const budget = retained?.has("budget")
        ? retained.get("budget") === ""
            ? null
            : Number(retained.get("budget"))
        : selected?.foundingBudget;
    const labels = selected
        ? new URLSearchParams({
              type: selected.label,
              description: selected.description,
              budget: selected.foundingBudget?.toString() ?? "",
          })
        : undefined;
    const creditsHelp =
        budget === undefined
            ? startingCredits.description
            : budget === null
              ? "Leave blank for no spending limit."
              : `Leave blank to start with ${budget.toLocaleString("en-GB")}¢.`;

    return (
        <CommandFormPage
            {...bind(labels)}
            title="Create a gang"
            lead="Required fields are marked with an asterisk (*)."
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: <UserLink {...owner} /> },
                        { label: "Gang" },
                    ]}
                />
            }
        >
            <input
                type="hidden"
                ref={keyInput}
                name="request_key"
                value={key}
            />
            {!selected && !form.frozen && (
                <input type="hidden" name="gang_type" value="" />
            )}
            <FormSection boxed title="General">
                <Field
                    label={`${name.label} *`}
                    htmlFor="gang-name"
                    description={name.description}
                    descriptionPlacement="before"
                    errors={errors.name}
                >
                    <Input
                        name="name"
                        autoComplete="off"
                        required
                        maxLength={200}
                        value={values.name}
                        onChange={(event) =>
                            setValues({ ...values, name: event.target.value })
                        }
                    />
                </Field>
                <RadioCards
                    legend={`${gangType.label} *`}
                    min="min(14rem, 100%)"
                    errors={errors.gang_type}
                >
                    {choices.map((type) => (
                        <RadioCard
                            key={type.value}
                            name="gang_type"
                            value={type.value}
                            label={type.label}
                            description={type.description}
                            wrap={false}
                            checked={picked === type.value}
                            onChange={() =>
                                setValues({ ...values, gang_type: type.value })
                            }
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
                description="You can leave these blank and change them later."
            >
                <Field
                    label={startingCredits.label}
                    htmlFor="starting-credits"
                    description={creditsHelp}
                    descriptionPlacement="before"
                    errors={errors.starting_credits}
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
                        value={values.starting_credits}
                        onChange={(event) =>
                            setValues({
                                ...values,
                                starting_credits: event.target.value,
                            })
                        }
                    />
                </Field>
                <ColourPicker
                    name="colour"
                    label={colour.label}
                    description={colour.description}
                    value={values.colour}
                    onChange={(colour) => setValues({ ...values, colour })}
                    errors={errors.colour}
                />
            </FormSection>
        </CommandFormPage>
    );
}
