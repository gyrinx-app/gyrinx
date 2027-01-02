import { useId, useState } from "react";
import {
    Badge,
    Breadcrumbs,
    Button,
    Card,
    Field,
    FormActions,
    FormSection,
    Input,
    Link,
    LiveRegion,
    NativeSelect,
    PageHeader,
    RadioCard,
    RadioCards,
    Stack,
    Switch,
    Text,
    Textarea,
} from "../../ui";

type KindCard = {
    value: string;
    label: string;
    description: string;
    example: string;
    checked: boolean;
};

type ScopeCard = KindCard & {
    produces: string;
    disabled: boolean;
    reason: string;
    deprecated: boolean;
};

type EffectCard = KindCard & {
    accepts: string[];
};

type KindPicker = {
    submitLabel: string;
    served: { scope: string; effect: string };
    scope: { name: string; legend: string; cards: ScopeCard[] };
    effect: { name: string; legend: string; cards: EffectCard[] };
};

type FieldOption = { value: string; label: string };

export type AuthoringField = {
    kind:
        | "text"
        | "number"
        | "textarea"
        | "checkbox"
        | "select"
        | "selectmultiple";
    htmlName: string;
    id: string;
    label: string;
    helpText: string;
    required: boolean;
    value: string | boolean | string[];
    errors: string[];
    attrs: Record<string, string>;
    placeholder: string;
    options?: FieldOption[];
    maxLength?: number;
};

type HiddenField = { htmlName: string; value: string };

type FieldGroup = { hidden: HiddenField[]; fields: AuthoringField[] };

type NamingProps = {
    carrier: string;
    name: {
        htmlName: string;
        label: string;
        helpText: string;
        value: string;
        errors: string[];
    };
    reusable: {
        htmlName: string;
        label: string;
        helpText: string;
        value: boolean;
        errors: string[];
    };
};

type Composer = {
    scopeKind: string;
    effectKind: string;
    errors: string[];
    whoTitle: string;
    whatTitle: string;
    whoFields: FieldGroup;
    whatFields: FieldGroup;
    conditions: {
        management: HiddenField[];
        chips: { index: number; fields: FieldGroup }[];
    } | null;
    addConditionHref: string;
    addConditionLabel: string;
    removeConditionLabel: string;
    name: AuthoringField | null;
    naming: NamingProps | null;
    submitLabel: string;
    cancelUrl: string;
};

export type ModifierCreateProps = {
    title: string;
    lead: string;
    intro: string;
    breadcrumbs: { label: string; href?: string }[];
    action: string;
    csrfToken: string;
    carrier: { kind: string; pk: string } | null;
    kindPicker: KindPicker;
    composer: Composer | null;
};

function checked(cards: KindCard[]) {
    return cards.find((card) => card.checked)?.value ?? "";
}

function KindPickerForm({
    action,
    carrier,
    picker,
}: {
    action: string;
    carrier: ModifierCreateProps["carrier"];
    picker: KindPicker;
}) {
    const producesOf = (value: string) =>
        picker.scope.cards.find((card) => card.value === value)?.produces ?? "";
    const fits = (value: string, produces: string) => {
        const card = picker.effect.cards.find((entry) => entry.value === value);
        return !card || !produces || card.accepts.includes(produces);
    };
    const initialScope = checked(picker.scope.cards);
    const [scopeValue, setScopeValue] = useState(initialScope);
    const [effectValue, setEffectValue] = useState(() => {
        const value = checked(picker.effect.cards);
        return fits(value, producesOf(initialScope)) ? value : "";
    });
    const produces = producesOf(scopeValue);

    function chooseScope(value: string) {
        setScopeValue(value);
        setEffectValue((current) =>
            fits(current, producesOf(value)) ? current : "",
        );
    }

    return (
        <form method="get" action={action}>
            {carrier && (
                <>
                    <input type="hidden" name="for_kind" value={carrier.kind} />
                    <input type="hidden" name="for" value={carrier.pk} />
                </>
            )}
            <Stack spacing="roomy">
                <RadioCards legend={picker.scope.legend} min="15rem">
                    {picker.scope.cards.map((card) => (
                        <RadioCard
                            key={card.value}
                            name={picker.scope.name}
                            value={card.value}
                            label={card.label}
                            description={card.description}
                            example={card.example}
                            reason={card.reason}
                            disabled={card.disabled}
                            checked={scopeValue === card.value}
                            onChange={() => chooseScope(card.value)}
                            flair={
                                card.deprecated ? (
                                    <Badge>Deprecated</Badge>
                                ) : undefined
                            }
                        />
                    ))}
                </RadioCards>
                <RadioCards legend={picker.effect.legend} min="15rem">
                    {picker.effect.cards.map((card) => {
                        const allowed = fits(card.value, produces);
                        return (
                            <RadioCard
                                key={card.value}
                                name={picker.effect.name}
                                value={card.value}
                                label={card.label}
                                description={card.description}
                                example={card.example}
                                disabled={!allowed}
                                checked={effectValue === card.value}
                                onChange={() => {
                                    if (allowed) setEffectValue(card.value);
                                }}
                            />
                        );
                    })}
                </RadioCards>
                <FormActions>
                    <Button
                        type="submit"
                        variant="primary"
                        size="sm"
                        disabled={
                            scopeValue === picker.served.scope &&
                            effectValue === picker.served.effect
                        }
                    >
                        {picker.submitLabel}
                    </Button>
                </FormActions>
            </Stack>
        </form>
    );
}

function shownValue(field: AuthoringField) {
    const value = String(field.value ?? "");
    if (value) return value;
    return field.options?.[0]?.value ?? "";
}

function unionKind(fields: AuthoringField[]) {
    const kinds: Record<string, string> = {};
    for (const field of fields) {
        const union = field.attrs["data-union-kind"];
        if (union) kinds[union] = shownValue(field);
    }
    return kinds;
}

function visibleField(field: AuthoringField, unions: Record<string, string>) {
    const union = field.attrs["data-union-of"];
    if (!union) return true;
    const members = (field.attrs["data-union-member"] ?? "").split(" ");
    return members.includes(unions[union] ?? "");
}

function FieldControl({
    field,
    unions,
    onUnion,
}: {
    field: AuthoringField;
    unions: Record<string, string>;
    onUnion: (union: string, value: string) => void;
}) {
    const visible = visibleField(field, unions);
    const label = `${field.label}${field.required ? " *" : ""}`;
    const unionKindName = field.attrs["data-union-kind"];
    if (field.kind === "checkbox") {
        return (
            <div hidden={!visible}>
                <ToggleField field={field} />
            </div>
        );
    }
    return (
        <div data-field="" hidden={!visible}>
            <Field
                label={label}
                htmlFor={field.id}
                description={field.helpText || undefined}
                errors={field.errors}
            >
                {field.kind === "textarea" ? (
                    <Textarea
                        id={field.id}
                        name={field.htmlName}
                        defaultValue={String(field.value ?? "")}
                        maxLength={field.maxLength}
                    />
                ) : field.kind === "select" ||
                  field.kind === "selectmultiple" ? (
                    <NativeSelect
                        id={field.id}
                        name={field.htmlName}
                        multiple={field.kind === "selectmultiple"}
                        defaultValue={
                            field.kind === "selectmultiple"
                                ? (field.value as string[])
                                : shownValue(field)
                        }
                        data-union-kind={unionKindName}
                        data-union-of={field.attrs["data-union-of"]}
                        data-union-member={field.attrs["data-union-member"]}
                        onChange={
                            unionKindName
                                ? (event) =>
                                      onUnion(unionKindName, event.target.value)
                                : undefined
                        }
                    >
                        {(field.options ?? []).map((option) => (
                            <option key={option.value} value={option.value}>
                                {option.label}
                            </option>
                        ))}
                    </NativeSelect>
                ) : (
                    <Input
                        id={field.id}
                        type={field.kind === "number" ? "number" : "text"}
                        name={field.htmlName}
                        defaultValue={String(field.value ?? "")}
                        placeholder={field.placeholder || undefined}
                        maxLength={field.maxLength}
                        data-union-of={field.attrs["data-union-of"]}
                        data-union-member={field.attrs["data-union-member"]}
                    />
                )}
            </Field>
        </div>
    );
}

function ToggleField({ field }: { field: AuthoringField }) {
    const [checkedValue, setCheckedValue] = useState(Boolean(field.value));
    return (
        <div data-field="">
            <Field
                label={field.label}
                htmlFor={field.id}
                description={field.helpText || undefined}
                errors={field.errors}
                variant="toggle"
            >
                <Switch
                    id={field.id}
                    name={field.htmlName}
                    checked={checkedValue}
                    onCheckedChange={setCheckedValue}
                    label={field.label}
                />
            </Field>
        </div>
    );
}

function FieldGroupView({ group }: { group: FieldGroup }) {
    const [unions, setUnions] = useState(() => unionKind(group.fields));
    return (
        <>
            {group.hidden.map((hidden) => (
                <input
                    key={hidden.htmlName}
                    type="hidden"
                    name={hidden.htmlName}
                    value={hidden.value}
                />
            ))}
            {group.fields.map((field) => (
                <FieldControl
                    key={field.htmlName}
                    field={field}
                    unions={unions}
                    onUnion={(union, value) =>
                        setUnions((current) => ({ ...current, [union]: value }))
                    }
                />
            ))}
        </>
    );
}

function NamingControls({ naming }: { naming: NamingProps }) {
    const nameId = useId();
    const reusableId = useId();
    const [name, setName] = useState(naming.name.value);
    const [reusable, setReusable] = useState(naming.reusable.value);
    const typed = name.trim();
    const preview =
        typed ||
        (reusable ? "what it does" : `${naming.carrier}: what it does`);

    return (
        <Stack spacing="generous">
            <Field
                label={naming.name.label}
                htmlFor={nameId}
                description={naming.name.helpText}
                errors={naming.name.errors}
            >
                <Input
                    id={nameId}
                    type="text"
                    name={naming.name.htmlName}
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                />
            </Field>
            <div>
                <Field
                    label={naming.reusable.label}
                    htmlFor={reusableId}
                    description={naming.reusable.helpText}
                    errors={naming.reusable.errors}
                    variant="toggle"
                >
                    <Switch
                        id={reusableId}
                        name={naming.reusable.htmlName}
                        checked={reusable}
                        onCheckedChange={setReusable}
                        label={naming.reusable.label}
                    />
                </Field>
                <LiveRegion>
                    <Text variant="supporting">Will be named {preview}</Text>
                </LiveRegion>
            </div>
        </Stack>
    );
}

export function ModifierCreate(props: ModifierCreateProps) {
    const composer = props.composer;
    return (
        <Stack spacing="page">
            <PageHeader
                title={props.title}
                lead={props.lead}
                breadcrumb={<Breadcrumbs items={props.breadcrumbs} />}
            />
            {props.intro ? (
                <Text variant="supporting">{props.intro}</Text>
            ) : null}
            <FormSection boxed>
                <KindPickerForm
                    action={props.action}
                    carrier={props.carrier}
                    picker={props.kindPicker}
                />
                {composer && (
                    <form method="post" action={props.action}>
                        <input
                            type="hidden"
                            name="csrfmiddlewaretoken"
                            value={props.csrfToken}
                        />
                        <input type="hidden" name="act" value="compose" />
                        <input
                            type="hidden"
                            name="scope_kind"
                            value={composer.scopeKind}
                        />
                        <input
                            type="hidden"
                            name="effect_kind"
                            value={composer.effectKind}
                        />
                        {props.carrier && (
                            <>
                                <input
                                    type="hidden"
                                    name="for_kind"
                                    value={props.carrier.kind}
                                />
                                <input
                                    type="hidden"
                                    name="for"
                                    value={props.carrier.pk}
                                />
                            </>
                        )}
                        {composer.errors.map((error) => (
                            <Text key={error} variant="supporting">
                                {error}
                            </Text>
                        ))}
                        <FormSection title={composer.whoTitle}>
                            <FieldGroupView group={composer.whoFields} />
                            {composer.conditions && (
                                <>
                                    {composer.conditions.management.map(
                                        (field) => (
                                            <input
                                                key={field.htmlName}
                                                type="hidden"
                                                name={field.htmlName}
                                                value={field.value}
                                            />
                                        ),
                                    )}
                                    {composer.conditions.chips.map((chip) => (
                                        <Card key={chip.index}>
                                            <FieldGroupView
                                                group={chip.fields}
                                            />
                                            <Button
                                                type="submit"
                                                variant="ghost"
                                                size="sm"
                                                name="drop_condition"
                                                value={String(chip.index)}
                                                formNoValidate
                                            >
                                                {composer.removeConditionLabel}
                                            </Button>
                                        </Card>
                                    ))}
                                    <Link
                                        href={composer.addConditionHref}
                                        tone="muted"
                                    >
                                        {composer.addConditionLabel}
                                    </Link>
                                </>
                            )}
                        </FormSection>
                        <FormSection title={composer.whatTitle}>
                            <FieldGroupView group={composer.whatFields} />
                        </FormSection>
                        {composer.naming ? (
                            <NamingControls naming={composer.naming} />
                        ) : composer.name ? (
                            <FieldGroupView
                                group={{ hidden: [], fields: [composer.name] }}
                            />
                        ) : null}
                        <FormActions
                            cancelUrl={composer.cancelUrl}
                            submitLabel={composer.submitLabel}
                        />
                    </form>
                )}
            </FormSection>
        </Stack>
    );
}
