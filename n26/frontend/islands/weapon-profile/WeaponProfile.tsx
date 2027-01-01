import { useState } from "react";
import {
    Button,
    Field,
    FieldErrors,
    FormActions,
    FormSection,
    Input,
    Link,
    NativeSelect,
    Stack,
    Switch,
    Table,
    Text,
    Textarea,
} from "../../ui";

export type FieldOption = {
    value: string;
    label: string;
    selected: boolean;
};

export type AuthoringField = {
    name: string;
    id: string;
    label: string;
    required: boolean;
    help: string;
    kind:
        | "text"
        | "number"
        | "textarea"
        | "checkbox"
        | "select"
        | "selectmultiple";
    value: string;
    checked: boolean;
    selected: string[];
    errors: string[];
    options: FieldOption[];
    placeholder: string;
    maxLength: number | null;
    min: number | null;
    max: number | null;
};

export type StatlineCell = {
    name: string;
    shortName: string;
    fullName: string;
    value: string;
    placeholder: string;
    error: string;
};

export type WeaponProfileProps = {
    csrfToken: string;
    mode: "edit" | "add";
    hidden: { name: string; value: string }[];
    fields: AuthoringField[];
    extras: AuthoringField[];
    extrasOpen: boolean;
    extrasLabel: string;
    errors: string[];
    multipart: boolean;
    sectionTitle: string;
    fieldsTitle: string;
    staged: AuthoringField | null;
    stagedTitle: string;
    statline: {
        title: string;
        description: string;
        cells: StatlineCell[];
    } | null;
    statlineMissing: string;
    submitLabel: string;
    cancelUrl: string;
    backUrl: string;
    backLabel: string;
};

function issueCount(props: WeaponProfileProps) {
    const fields = [
        ...props.fields,
        ...props.extras,
        ...(props.staged ? [props.staged] : []),
    ];
    return (
        props.errors.length +
        fields.reduce((count, field) => count + field.errors.length, 0) +
        (props.statline?.cells.filter((cell) => cell.error).length ?? 0)
    );
}

function AuthoringControl({ field }: { field: AuthoringField }) {
    const [checked, setChecked] = useState(field.checked);
    const label = field.required ? `${field.label} *` : field.label;
    if (field.kind === "checkbox") {
        return (
            <Field
                label={field.label}
                htmlFor={field.id}
                description={field.help || undefined}
                variant="toggle"
                errors={field.errors}
            >
                <Switch
                    id={field.id}
                    name={field.name}
                    checked={checked}
                    onCheckedChange={setChecked}
                    label=""
                    embedded
                />
            </Field>
        );
    }
    return (
        <Field
            label={label}
            htmlFor={field.id}
            description={field.help || undefined}
            errors={field.errors}
        >
            {field.kind === "textarea" ? (
                <Textarea
                    id={field.id}
                    name={field.name}
                    defaultValue={field.value}
                    maxLength={field.maxLength ?? undefined}
                    rows={3}
                />
            ) : field.kind === "select" || field.kind === "selectmultiple" ? (
                <NativeSelect
                    id={field.id}
                    name={field.name}
                    multiple={field.kind === "selectmultiple"}
                    defaultValue={
                        field.kind === "selectmultiple"
                            ? field.selected
                            : field.value
                    }
                    required={field.required}
                >
                    {field.options.map((option) => (
                        <option key={option.value} value={option.value}>
                            {option.label}
                        </option>
                    ))}
                </NativeSelect>
            ) : (
                <Input
                    id={field.id}
                    name={field.name}
                    type={field.kind === "number" ? "number" : "text"}
                    defaultValue={field.value}
                    placeholder={field.placeholder || undefined}
                    maxLength={field.maxLength ?? undefined}
                    min={field.min ?? undefined}
                    max={field.max ?? undefined}
                    required={field.required}
                />
            )}
        </Field>
    );
}

function FieldStack({ fields }: { fields: AuthoringField[] }) {
    return (
        <Stack spacing="generous">
            {fields.map((field) => (
                <AuthoringControl key={field.name} field={field} />
            ))}
        </Stack>
    );
}

function ExtraFields({
    extras,
    extrasOpen,
    extrasLabel,
}: {
    extras: AuthoringField[];
    extrasOpen: boolean;
    extrasLabel: string;
}) {
    const [open, setOpen] = useState(extrasOpen);
    if (!extras.length) return null;
    return (
        <Stack spacing="generous">
            <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setOpen((current) => !current)}
            >
                {extrasLabel}
            </Button>
            {/* Keep collapsed extras in the form so a save cannot blank stored values. */}
            <div hidden={!open}>
                <FieldStack fields={extras} />
            </div>
        </Stack>
    );
}

function StatlineEditor({
    statline,
}: {
    statline: NonNullable<WeaponProfileProps["statline"]>;
}) {
    const errors = statline.cells
        .filter((cell) => cell.error)
        .map((cell) => cell.error);
    return (
        <FormSection
            boxed
            title={statline.title}
            description={statline.description}
        >
            <Table hover={false} density="compact">
                <thead>
                    <tr>
                        {statline.cells.map((cell) => (
                            <th key={cell.name} title={cell.fullName}>
                                {cell.shortName}
                            </th>
                        ))}
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        {statline.cells.map((cell) => (
                            <td key={cell.name}>
                                <Input
                                    id={`id_${cell.name}`}
                                    name={cell.name}
                                    defaultValue={cell.value}
                                    placeholder={cell.placeholder}
                                    aria-label={cell.fullName}
                                    aria-invalid={cell.error ? true : undefined}
                                />
                            </td>
                        ))}
                    </tr>
                </tbody>
            </Table>
            {errors.length > 0 && <FieldErrors errors={errors} />}
        </FormSection>
    );
}

export function WeaponProfile(props: WeaponProfileProps) {
    const fieldsCard = (
        <FormSection
            boxed
            title={props.sectionTitle || props.fieldsTitle || undefined}
        >
            {props.errors.length > 0 && <FieldErrors errors={props.errors} />}
            <FieldStack fields={props.fields} />
            <ExtraFields
                extras={props.extras}
                extrasOpen={props.extrasOpen}
                extrasLabel={props.extrasLabel}
            />
        </FormSection>
    );
    return (
        <Stack
            as="form"
            spacing="generous"
            method="post"
            encType={props.multipart ? "multipart/form-data" : undefined}
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {props.hidden.map((hidden) => (
                <input
                    key={hidden.name}
                    type="hidden"
                    name={hidden.name}
                    value={hidden.value}
                />
            ))}
            {fieldsCard}
            {props.staged && (
                <FormSection boxed title={props.stagedTitle}>
                    <AuthoringControl field={props.staged} />
                </FormSection>
            )}
            {props.statline ? (
                <StatlineEditor statline={props.statline} />
            ) : (
                props.statlineMissing && (
                    <Text variant="supporting">{props.statlineMissing}</Text>
                )
            )}
            <FormActions
                submitLabel={props.submitLabel}
                cancelUrl={props.cancelUrl || undefined}
                issueCount={issueCount(props)}
            />
            {props.backUrl && (
                <Link href={props.backUrl}>{props.backLabel}</Link>
            )}
        </Stack>
    );
}
