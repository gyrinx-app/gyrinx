import { useState } from "react";
import {
    Button,
    Field,
    FieldErrors,
    Input,
    NativeSelect,
    Stack,
    Switch,
    Textarea,
} from "../ui";
import type { AuthoringField, AuthoringFormData } from "./types";

const EXTRAS_LABEL = "Qualifier and author help — only if you need them";

function fieldLabel(field: AuthoringField) {
    if (field.kind === "checkbox") return field.label;
    return field.required ? `${field.label} *` : field.label;
}

function unionHidden(
    field: AuthoringField,
    values: Record<string, string>,
    prefixes: Record<string, string>,
) {
    if (!field.unionOf || !(field.unionOf in prefixes)) return false;
    const kindName = `${prefixes[field.unionOf]}${field.unionOf}_kind`;
    const chosen = values[kindName] ?? "";
    return !field.unionMember.split(" ").includes(chosen);
}

function Control({
    field,
    value,
    values,
    checked,
    onValue,
    onValues,
    onChecked,
}: {
    field: AuthoringField;
    value: string;
    values: string[];
    checked: boolean;
    onValue: (value: string) => void;
    onValues: (values: string[]) => void;
    onChecked: (checked: boolean) => void;
}) {
    const unionAttrs = {
        ...(field.unionKind ? { "data-union-kind": field.unionKind } : {}),
        ...(field.unionOf
            ? {
                  "data-union-of": field.unionOf,
                  "data-union-member": field.unionMember,
              }
            : {}),
    };
    if (field.kind === "checkbox") {
        return (
            <Switch
                embedded
                id={field.id}
                name={field.name}
                checked={checked}
                onCheckedChange={onChecked}
                label=""
            />
        );
    }
    if (field.kind === "textarea") {
        return (
            <Textarea
                id={field.id}
                name={field.name}
                value={value}
                required={field.required}
                maxLength={field.maxLength ?? undefined}
                onChange={(event) => onValue(event.target.value)}
            />
        );
    }
    if (field.kind === "select" || field.kind === "selectmultiple") {
        const multiple = field.kind === "selectmultiple";
        return (
            <NativeSelect
                id={field.id}
                name={field.name}
                multiple={multiple}
                required={field.required}
                value={multiple ? values : value}
                onChange={(event) => {
                    if (multiple) {
                        onValues(
                            Array.from(event.target.selectedOptions).map(
                                (option) => option.value,
                            ),
                        );
                    } else {
                        onValue(event.target.value);
                    }
                }}
                {...unionAttrs}
            >
                {(field.choices ?? []).map((choice) => (
                    <option key={choice.value} value={choice.value}>
                        {choice.label}
                    </option>
                ))}
            </NativeSelect>
        );
    }
    if (field.kind === "file") {
        return (
            <Input
                id={field.id}
                name={field.name}
                type="file"
                accept={field.accept || undefined}
                required={field.required}
            />
        );
    }
    return (
        <Input
            id={field.id}
            name={field.name}
            type={field.kind === "number" ? "number" : "text"}
            value={value}
            required={field.required}
            min={field.min ?? undefined}
            max={field.max ?? undefined}
            maxLength={field.maxLength ?? undefined}
            placeholder={field.placeholder || undefined}
            onChange={(event) => onValue(event.target.value)}
            {...unionAttrs}
        />
    );
}

function AuthoringFieldView({
    field,
    hidden,
    value,
    values,
    checked,
    onValue,
    onValues,
    onChecked,
}: {
    field: AuthoringField;
    hidden: boolean;
    value: string;
    values: string[];
    checked: boolean;
    onValue: (value: string) => void;
    onValues: (values: string[]) => void;
    onChecked: (checked: boolean) => void;
}) {
    return (
        <div hidden={hidden} data-field="">
            <Field
                label={fieldLabel(field)}
                htmlFor={field.id}
                description={field.help || undefined}
                errors={field.errors}
                variant={field.kind === "checkbox" ? "toggle" : "block"}
            >
                <Control
                    field={field}
                    value={value}
                    values={values}
                    checked={checked}
                    onValue={onValue}
                    onValues={onValues}
                    onChecked={onChecked}
                />
            </Field>
        </div>
    );
}

export function AuthoringFormFields({ form }: { form: AuthoringFormData }) {
    const initialValues: Record<string, string> = {};
    const initialMulti: Record<string, string[]> = {};
    const initialChecked: Record<string, boolean> = {};
    const prefixes: Record<string, string> = {};
    for (const field of [...form.fields, ...form.extras]) {
        initialValues[field.name] = field.value;
        initialMulti[field.name] = field.values ?? [];
        initialChecked[field.name] = Boolean(field.checked);
        if (field.unionKind) {
            prefixes[field.unionKind] = field.name.slice(
                0,
                field.name.length - `${field.unionKind}_kind`.length,
            );
        }
    }
    const [values, setValues] = useState(initialValues);
    const [multi, setMulti] = useState(initialMulti);
    const [checked, setChecked] = useState(initialChecked);
    const [extrasOpen, setExtrasOpen] = useState(form.extrasOpen);

    const renderField = (field: AuthoringField) => (
        <AuthoringFieldView
            key={field.name}
            field={field}
            hidden={unionHidden(field, values, prefixes)}
            value={values[field.name] ?? ""}
            values={multi[field.name] ?? []}
            checked={Boolean(checked[field.name])}
            onValue={(value) =>
                setValues((current) => ({ ...current, [field.name]: value }))
            }
            onValues={(next) =>
                setMulti((current) => ({ ...current, [field.name]: next }))
            }
            onChecked={(next) =>
                setChecked((current) => ({ ...current, [field.name]: next }))
            }
        />
    );

    return (
        <Stack spacing="roomy">
            <FieldErrors errors={form.errors} />
            {form.hidden.map((field) => (
                <input
                    key={field.name}
                    type="hidden"
                    name={field.name}
                    value={field.value}
                />
            ))}
            {form.fields.map(renderField)}
            {form.extras.length > 0 && (
                <Stack spacing="compact">
                    <Button
                        type="button"
                        variant="text"
                        onClick={() => setExtrasOpen((open) => !open)}
                    >
                        {EXTRAS_LABEL}
                    </Button>
                    <div hidden={!extrasOpen}>
                        {form.extras.map(renderField)}
                    </div>
                </Stack>
            )}
        </Stack>
    );
}
