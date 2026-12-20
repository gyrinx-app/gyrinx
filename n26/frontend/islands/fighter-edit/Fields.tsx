import { useEffect, useState, type FormEvent } from "react";
import {
    Alert,
    Button,
    Card,
    RichText,
    FieldErrors,
    FormActions,
    Input,
    SectionHeading,
    TabLinks,
    Text,
} from "../../ui";
import { PickList, type PickListProps } from "../../ui/PickList";
import { RichTextField, type RichTextFieldProps } from "../../ui/RichTextField";
import type { FormErrors } from "../../http/command";
import type { FighterEditProps, StatInput, TextConflict } from "./types";

type EditFormProps = {
    here: string;
    csrfToken: string;
    pending: string;
    blocked: boolean;
    errors: FormErrors;
    clearError?: (key: string) => void;
    onSave: (event: FormEvent<HTMLFormElement>) => void;
};

type ChoiceDraft = Pick<PickListProps, "initialEdits" | "onEditsChange">;

export function FighterTextField({
    field,
    conflict,
    onUseSaved,
    ...form
}: EditFormProps & {
    field: RichTextFieldProps;
    conflict?: TextConflict;
    onUseSaved: () => void;
}) {
    const label = field.label.toLowerCase();
    const editing = form.pending === field.name;
    const errors = [
        ...(field.errors ?? []),
        ...(form.errors[field.name] ?? []),
    ];
    return (
        <Card
            header={
                <SectionHeading level={2} variant="card">
                    {field.label}
                </SectionHeading>
            }
        >
            <form method="post" action={form.here} onSubmit={form.onSave}>
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={form.csrfToken}
                />
                <input type="hidden" name="act" value={field.name} />
                <RichTextField {...field} errors={errors} announceErrors />
                {conflict && (
                    <Alert tone="warning" dismissible={false} className="mt-3">
                        <p>
                            The saved {label} changed while you were editing.
                            Check this version before replacing it with your
                            draft.
                        </p>
                        {conflict.content.length ? (
                            <RichText content={conflict.content} />
                        ) : (
                            <p>The saved version is empty.</p>
                        )}
                    </Alert>
                )}
                <FormActions
                    className="mt-3 border-t border-box-border pt-3"
                    issueCount={errors.length}
                >
                    <FieldErrors errors={form.errors.__all__ ?? []} />
                    {conflict && (
                        <Button
                            variant="ghost"
                            size="sm"
                            disabled={form.blocked}
                            onClick={onUseSaved}
                        >
                            Use saved {label}
                        </Button>
                    )}
                    <Button
                        type="submit"
                        variant="success"
                        size="sm"
                        disabled={form.blocked}
                        busy={editing}
                    >
                        {conflict ? "Replace saved " : "Save "}
                        {label}
                    </Button>
                </FormActions>
            </form>
        </Card>
    );
}

export function Characteristics({
    stats,
    initialDraft,
    onDraft,
    ...form
}: EditFormProps & {
    stats: StatInput[];
    initialDraft?: Record<string, string>;
    onDraft?: (draft: Record<string, string>) => void;
}) {
    const [draft, setDraft] = useState<Record<string, string>>(
        initialDraft ?? {},
    );
    useEffect(() => {
        onDraft?.(draft);
    }, [draft, onDraft]);
    const issueCount = stats.reduce(
        (count, cell) =>
            count +
            (cell.error ? 1 : 0) +
            (form.errors[cell.name.replace(/^statline-/, "")]?.length ?? 0),
        0,
    );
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
        <Card
            header={
                <SectionHeading level={2} variant="card">
                    Characteristics
                </SectionHeading>
            }
        >
            <form method="post" action={form.here} onSubmit={form.onSave}>
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={form.csrfToken}
                />
                <input type="hidden" name="act" value="statline" />
                <Text variant="supporting" className="mb-3">
                    Leave a field blank to use the model’s default. Rules apply
                    to the value you enter.
                </Text>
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
                                <Text
                                    as="label"
                                    variant="compactLabel"
                                    htmlFor={id}
                                    title={cell.description}
                                >
                                    {cell.label}
                                </Text>
                                <Input
                                    id={id}
                                    name={cell.name}
                                    value={values[cell.name] ?? cell.value}
                                    readOnly={form.blocked}
                                    onChange={(event) => {
                                        form.clearError?.(
                                            cell.name.replace(/^statline-/, ""),
                                        );
                                        setDraft({
                                            ...values,
                                            [cell.name]: event.target.value,
                                        });
                                    }}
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
                                    className="w-12! px-1! py-1.5! text-center tabular-nums aria-invalid:border-red-500 aria-invalid:ring-2 aria-invalid:ring-red-500 dark:aria-invalid:border-red-500"
                                />
                                {errors.length > 0 && (
                                    <div className="max-w-48">
                                        <FieldErrors
                                            id={`${id}-errors`}
                                            errors={errors}
                                        />
                                    </div>
                                )}
                            </div>
                        );
                    })}
                </div>
                <FormActions
                    className="mt-3 border-t border-box-border pt-3"
                    issueCount={issueCount}
                >
                    <FieldErrors errors={form.errors.__all__ ?? []} />
                    <Button
                        type="submit"
                        variant="success"
                        size="sm"
                        disabled={form.blocked}
                        busy={form.pending === "statline"}
                    >
                        Save characteristics
                    </Button>
                </FormActions>
            </form>
        </Card>
    );
}

export function SkillPicker({
    initialEdits,
    onEditsChange,
    skills,
    ...form
}: EditFormProps &
    ChoiceDraft & { skills: NonNullable<FighterEditProps["skills"]> }) {
    return (
        <Card
            header={
                <SectionHeading level={2} variant="card">
                    Skills &amp; powers
                </SectionHeading>
            }
        >
            <div id="n26-skills-box" tabIndex={-1} className="scroll-mt-32">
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
                        <Text variant="supporting" className="mb-3">
                            This model has no skill sets in a tier. Browse All
                            sets or search by name.
                        </Text>
                    )}
                    <PickList
                        {...skills}
                        initialEdits={initialEdits}
                        onEditsChange={onEditsChange}
                        errors={Object.values(form.errors).flat()}
                        busy={form.pending === "skills"}
                        disabled={form.blocked}
                    />
                </form>
            </div>
        </Card>
    );
}

export function RulePicker({
    initialEdits,
    onEditsChange,
    list,
    title,
    kind,
    ...form
}: EditFormProps &
    ChoiceDraft & { list: PickListProps; title: string; kind: string }) {
    return (
        <div>
            <SectionHeading level={3} variant="card" className="mb-1">
                {title}
            </SectionHeading>
            <form method="post" action={form.here} onSubmit={form.onSave}>
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={form.csrfToken}
                />
                <input type="hidden" name="act" value={list.name} />
                <PickList
                    {...list}
                    initialEdits={initialEdits}
                    onEditsChange={onEditsChange}
                    errors={Object.values(form.errors).flat()}
                    busy={form.pending === list.name}
                    resetting={form.pending === "reset:" + list.name}
                    disabled={form.blocked}
                />
            </form>
            {list.resetForm && (
                <ResetEdits id={list.resetForm} kind={kind} form={form} />
            )}
        </div>
    );
}

function ResetEdits({
    id,
    kind,
    form,
}: {
    id: string;
    kind: string;
    form: EditFormProps;
}) {
    return (
        <form id={id} method="post" action={form.here} onSubmit={form.onSave}>
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={form.csrfToken}
            />
            <input type="hidden" name="act" value="reset-edits" />
            <input type="hidden" name="kind" value={kind} />
        </form>
    );
}
