import { useState } from "react";
import {
    Alert,
    Button,
    ButtonLink,
    Card,
    Field,
    FormActions,
    FormSection,
    Input,
    Link,
    NativeSelect,
    Stack,
    StagedBadge,
    Switch,
    Table,
    Text,
    Textarea,
} from "../../ui";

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

type KindCard = { label: string; blurb: string };

type Carrier = {
    pk: string;
    label: string;
    qualifier: string;
    url: string;
    staged: boolean;
    kindName: string;
    help: string;
};

export type ModifierEditProps = {
    action: string;
    csrfToken: string;
    carriersTitle: string;
    carriers: Carrier[];
    shared: boolean;
    sharedTitle: string;
    sharedText: string;
    emptyCarriers: string;
    editTitle: string;
    editDescription: string;
    errors: string[];
    whoTitle: string;
    whatTitle: string;
    whoCard: KindCard | null;
    whatCard: KindCard | null;
    whoFields: FieldGroup;
    whatFields: FieldGroup;
    conditions: {
        management: HiddenField[];
        chips: { index: number; fields: FieldGroup }[];
    } | null;
    addConditionHref: string;
    addConditionLabel: string;
    removeConditionLabel: string;
    name: AuthoringField;
    submitLabel: string;
    deleteTitle: string;
    deleteText: string;
    deleteHref: string;
    deleteLabel: string;
};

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

function KindNote({ card }: { card: KindCard | null }) {
    if (!card) return null;
    return (
        <Text variant="supporting">
            <strong>{card.label}.</strong> {card.blurb}
        </Text>
    );
}

function NameCell({
    row,
}: {
    row: { label: string; qualifier: string; url: string; staged: boolean };
}) {
    return (
        <td>
            {row.url ? <Link href={row.url}>{row.label}</Link> : row.label}
            {row.qualifier ? ` — ${row.qualifier}` : null}
            {row.staged ? (
                <>
                    {" "}
                    <StagedBadge />
                </>
            ) : null}
        </td>
    );
}

export function ModifierEdit(props: ModifierEditProps) {
    return (
        <Stack spacing="page">
            <FormSection boxed title={props.carriersTitle}>
                {props.carriers.length ? (
                    <>
                        {props.shared ? (
                            <Alert tone="warning" title={props.sharedTitle}>
                                {props.sharedText}
                            </Alert>
                        ) : null}
                        <Table>
                            <tbody>
                                {props.carriers.map((carrier) => (
                                    <tr key={carrier.pk}>
                                        <NameCell row={carrier} />
                                        <td>
                                            <Text as="span" variant="muted">
                                                {carrier.kindName}
                                                {carrier.help
                                                    ? ` · ${carrier.help}`
                                                    : ""}
                                            </Text>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </Table>
                    </>
                ) : (
                    <Text variant="supporting">{props.emptyCarriers}</Text>
                )}
            </FormSection>
            <FormSection
                boxed
                title={props.editTitle}
                description={props.editDescription}
            >
                <form method="post" action={props.action}>
                    <Stack spacing="generous">
                        <input
                            type="hidden"
                            name="csrfmiddlewaretoken"
                            value={props.csrfToken}
                        />
                        {props.errors.map((error) => (
                            <Text key={error} variant="supporting">
                                {error}
                            </Text>
                        ))}
                        <FormSection title={props.whoTitle}>
                            <KindNote card={props.whoCard} />
                            <FieldGroupView group={props.whoFields} />
                            {props.conditions && (
                                <>
                                    {props.conditions.management.map(
                                        (field) => (
                                            <input
                                                key={field.htmlName}
                                                type="hidden"
                                                name={field.htmlName}
                                                value={field.value}
                                            />
                                        ),
                                    )}
                                    {props.conditions.chips.map((chip) => (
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
                                                {props.removeConditionLabel}
                                            </Button>
                                        </Card>
                                    ))}
                                    <Link
                                        href={props.addConditionHref}
                                        tone="muted"
                                    >
                                        {props.addConditionLabel}
                                    </Link>
                                </>
                            )}
                        </FormSection>
                        <FormSection title={props.whatTitle}>
                            <KindNote card={props.whatCard} />
                            <FieldGroupView group={props.whatFields} />
                        </FormSection>
                        <FieldGroupView
                            group={{ hidden: [], fields: [props.name] }}
                        />
                        <FormActions submitLabel={props.submitLabel} />
                    </Stack>
                </form>
            </FormSection>
            <FormSection boxed title={props.deleteTitle}>
                <Text variant="supporting">{props.deleteText}</Text>
                <ButtonLink href={props.deleteHref} variant="danger" size="sm">
                    {props.deleteLabel}
                </ButtonLink>
            </FormSection>
        </Stack>
    );
}
