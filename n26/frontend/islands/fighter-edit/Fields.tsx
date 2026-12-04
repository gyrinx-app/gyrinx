import { useState, type FormEvent } from "react";
import { Button, Card, FieldErrors, TabLinks } from "../../ui";
import { PickList, type PickListProps } from "../../ui/PickList";
import { RichTextField, type RichTextFieldProps } from "../../ui/RichTextField";
import type { FormErrors } from "../../http/command";
import type { FighterEditProps, StatInput } from "./types";

type EditFormProps = {
    here: string;
    csrfToken: string;
    pending: string;
    blocked: boolean;
    errors: FormErrors;
    onSave: (event: FormEvent<HTMLFormElement>) => void;
};

export function FighterTextField({
    field,
    ...form
}: EditFormProps & { field: RichTextFieldProps }) {
    const editing = form.pending === field.name;
    return (
        <Card header={<h2 className="font-semibold">{field.label}</h2>}>
            <form method="post" action={form.here} onSubmit={form.onSave}>
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={form.csrfToken}
                />
                <input type="hidden" name="act" value={field.name} />
                <RichTextField
                    {...field}
                    errors={[
                        ...(field.errors ?? []),
                        ...(form.errors[field.name] ?? []),
                    ]}
                />
                <div className="mt-3 flex justify-end">
                    <Button
                        type="submit"
                        variant="success"
                        size="sm"
                        disabled={form.blocked}
                        busy={editing}
                    >
                        Save {field.label.toLowerCase()}
                    </Button>
                </div>
            </form>
        </Card>
    );
}

export function Characteristics({
    stats,
    ...form
}: EditFormProps & { stats: StatInput[] }) {
    const [draft, setDraft] = useState<Record<string, string>>({});
    const values = Object.fromEntries(
        stats.flatMap(({ name, value }) =>
            draft[name] !== undefined && draft[name] !== value
                ? [[name, draft[name]] as const]
                : [],
        ),
    );
    if (Object.keys(values).length !== Object.keys(draft).length) {
        setDraft(values);
    }
    return (
        <Card header={<h2 className="font-semibold">Characteristics</h2>}>
            <form method="post" action={form.here} onSubmit={form.onSave}>
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={form.csrfToken}
                />
                <input type="hidden" name="act" value="statline" />
                <p className="mb-3 text-sm text-muted">
                    Leave a field blank to use the model’s default. Rules apply
                    to the value you enter.
                </p>
                <div className="flex flex-wrap gap-x-1 gap-y-2">
                    {stats.map((cell, index) => {
                        const id = `id_${cell.name}`;
                        const errors = [
                            ...(cell.error ? [cell.error] : []),
                            ...(form.errors[
                                cell.name.replace(/^statline-/, "")
                            ] ?? []),
                        ];
                        return (
                            <div
                                key={cell.name}
                                className={`flex flex-col items-center gap-1 rounded-control px-1 py-0.5 ${cell.firstOfGroup && index ? "ml-1 border-l border-box-border pl-2" : ""} ${cell.highlighted ? "bg-ink-500/10" : ""}`}
                            >
                                <label
                                    htmlFor={id}
                                    title={cell.description}
                                    className="text-xs font-semibold text-ink-900 dark:text-ink-100"
                                >
                                    {cell.label}
                                </label>
                                <input
                                    id={id}
                                    name={cell.name}
                                    value={values[cell.name] ?? cell.value}
                                    readOnly={form.blocked}
                                    onChange={(event) =>
                                        setDraft({
                                            ...values,
                                            [cell.name]: event.target.value,
                                        })
                                    }
                                    aria-label={cell.description}
                                    aria-invalid={
                                        errors.length ? true : undefined
                                    }
                                    aria-describedby={
                                        errors.length
                                            ? `${id}-errors`
                                            : undefined
                                    }
                                    placeholder={cell.placeholder}
                                    className={`w-12 rounded-control border bg-[var(--color-input-bg)] px-1 py-1.5 text-center text-sm tabular-nums text-ink-900 shadow-[var(--shadow-input)] focus-ring placeholder:text-ink-400 dark:text-ink-100 dark:placeholder:text-ink-500 ${errors.length ? "border-red-500 ring-2 ring-red-500" : "border-ink-300 dark:border-ink-700"}`}
                                />
                            </div>
                        );
                    })}
                </div>
                {stats.map((cell) => (
                    <FieldErrors
                        key={cell.name}
                        id={`id_${cell.name}-errors`}
                        errors={[
                            ...(cell.error ? [cell.error] : []),
                            ...(form.errors[
                                cell.name.replace(/^statline-/, "")
                            ] ?? []),
                        ]}
                    />
                ))}
                <div className="mt-3 flex justify-end">
                    <Button
                        type="submit"
                        variant="success"
                        size="sm"
                        disabled={form.blocked}
                        busy={form.pending === "statline"}
                    >
                        Save characteristics
                    </Button>
                </div>
            </form>
        </Card>
    );
}

export function SkillPicker({
    skills,
    ...form
}: EditFormProps & { skills: NonNullable<FighterEditProps["skills"]> }) {
    return (
        <Card header={<h2 className="font-semibold">Skills &amp; powers</h2>}>
            <div id="n26-skills-box" className="scroll-mt-32">
                <TabLinks
                    label="Which sets"
                    tabs={skills.tabs}
                    className="mb-3"
                />
                <form method="post" action={form.here} onSubmit={form.onSave}>
                    <input
                        type="hidden"
                        name="csrfmiddlewaretoken"
                        value={form.csrfToken}
                    />
                    <input type="hidden" name="act" value="skills" />
                    <input type="hidden" name="tab" value={skills.tab} />
                    {skills.empty && (
                        <p className="mb-3 text-sm text-muted">
                            This model has no skill sets in a tier. Browse All
                            sets or search by name.
                        </p>
                    )}
                    <PickList
                        {...skills}
                        busy={form.pending === "skills"}
                        disabled={form.blocked}
                    />
                </form>
            </div>
        </Card>
    );
}

export function RulePicker({
    list,
    title,
    kind,
    ...form
}: EditFormProps & { list: PickListProps; title: string; kind: string }) {
    return (
        <div>
            <h3 className="mb-1 text-base font-semibold">{title}</h3>
            <form method="post" action={form.here} onSubmit={form.onSave}>
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={form.csrfToken}
                />
                <input type="hidden" name="act" value={list.name} />
                <PickList
                    {...list}
                    busy={form.pending === list.name}
                    disabled={form.blocked}
                />
            </form>
            {list.resetForm && (
                <form
                    id={list.resetForm}
                    method="post"
                    action={form.here}
                    onSubmit={form.onSave}
                >
                    <input
                        type="hidden"
                        name="csrfmiddlewaretoken"
                        value={form.csrfToken}
                    />
                    <input type="hidden" name="act" value="reset-edits" />
                    <input type="hidden" name="kind" value={kind} />
                </form>
            )}
        </div>
    );
}
