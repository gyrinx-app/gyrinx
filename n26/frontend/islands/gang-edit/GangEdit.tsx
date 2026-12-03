import { type FormEvent, useEffect, useRef, useState } from "react";
import {
    CommandError,
    fieldErrors,
    postForm,
    type FormErrors,
} from "../../http/command";
import {
    Button,
    ButtonLink,
    Field,
    FieldErrors,
    FormActions,
    FormSection,
    Input,
} from "../../ui";
import { ColourPicker } from "../../ui/ColourPicker";
import {
    PictureEditor,
    type PictureChange,
    type PictureEditorProps,
    type PictureSaveResult,
} from "../../ui/PictureEditor";
import { RichTextField, type RichTextFieldProps } from "../../ui/RichTextField";

type EditBase = { action: string; csrfToken: string };

type GeneralEdit = EditBase & {
    tab: "general";
    cancelUrl: string;
    name: string;
    nameMaxLength: number;
    gangType: string;
    budget: string;
    wealth: number;
    colour: string;
    errors: FormErrors;
};

type NotesEdit = EditBase & {
    tab: "notes";
    readUrl: string;
    notes: RichTextFieldProps;
    lore: RichTextFieldProps;
    picture: Pick<
        PictureEditorProps,
        "id" | "alt" | "ratio" | "maxPx" | "imageUrl"
    >;
};
export type GangEditProps = GeneralEdit | NotesEdit;

export function GangEdit(props: GangEditProps) {
    return props.tab === "general" ? (
        <General {...props} />
    ) : (
        <Writing {...props} />
    );
}

function General({
    action,
    csrfToken,
    cancelUrl,
    name,
    nameMaxLength,
    gangType,
    budget,
    wealth,
    colour,
    errors,
}: GeneralEdit) {
    useEffect(() => {
        if (window.location.hash === "#starting-credits") {
            document.getElementById("starting-credits")?.scrollIntoView();
        }
    }, []);
    return (
        <form method="post" action={action} className="space-y-8">
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {errors.__all__?.length ? (
                <FieldErrors errors={errors.__all__} />
            ) : null}
            <FormSection title="General" boxed>
                <Field
                    label="Gang name (required)"
                    htmlFor="gang-name"
                    errors={errors.name}
                >
                    <Input
                        name="name"
                        defaultValue={name}
                        autoComplete="off"
                        maxLength={nameMaxLength}
                        required
                    />
                </Field>
                <div className="flex flex-col gap-1">
                    <span className="text-sm font-medium text-ink-900 dark:text-ink-100">
                        Gang type
                    </span>
                    <p className="text-ink-900 dark:text-ink-100">{gangType}</p>
                    <p className="text-sm text-muted">Fixed at founding.</p>
                </div>
            </FormSection>
            <FormSection title="Setup" boxed>
                <Field
                    label="Credits budget"
                    htmlFor="starting-credits"
                    description={`Leave blank for unlimited credits. A new budget must cover the gang's current value of ${wealth}¢. The rest becomes credits in hand.`}
                    descriptionPlacement="before"
                    errors={errors.starting_credits}
                >
                    <Input
                        name="starting_credits"
                        defaultValue={budget}
                        type="number"
                        min={0}
                        inputMode="numeric"
                        placeholder="No limit"
                        rightAddon="¢"
                    />
                </Field>
                <ColourPicker
                    name="colour"
                    label="Colour"
                    description="Shown beside the gang’s name."
                    value={colour}
                    errors={errors.colour}
                />
            </FormSection>
            <div className="border-t border-box-border pt-6">
                <FormActions>
                    <ButtonLink variant="ghost" href={cancelUrl}>
                        Cancel
                    </ButtonLink>
                    <Button type="submit" variant="success">
                        Save changes
                    </Button>
                </FormActions>
            </div>
        </form>
    );
}

type SavedWriting = { notes: string; lore: string; imageUrl: string };

async function readWriting(url: string): Promise<SavedWriting | null> {
    try {
        const response = await fetch(url, {
            headers: { Accept: "application/json" },
            credentials: "same-origin",
            redirect: "error",
            cache: "no-store",
        });
        if (!response.ok) return null;
        const data: Partial<SavedWriting> | null = await response.json();
        return data &&
            typeof data.notes === "string" &&
            typeof data.lore === "string" &&
            typeof data.imageUrl === "string"
            ? { notes: data.notes, lore: data.lore, imageUrl: data.imageUrl }
            : null;
    } catch {
        return null;
    }
}

function resultErrors(result: Record<string, unknown>) {
    return fieldErrors(result.errors)
        ? Object.values(result.errors).flat()
        : [];
}

function Writing({
    action,
    readUrl,
    csrfToken,
    notes,
    lore,
    picture,
}: NotesEdit) {
    const [imageUrl, setImageUrl] = useState(picture.imageUrl);

    async function savePicture(
        change: PictureChange,
    ): Promise<PictureSaveResult> {
        const body = new FormData();
        body.set("act", "picture");
        if ("image" in change) body.set("image", change.image);
        else body.set("remove_image", "on");
        try {
            const { status, data } = await postForm(action, body, csrfToken);
            if (
                status === 200 &&
                typeof data.imageUrl === "string" &&
                typeof data.message === "string"
            ) {
                setImageUrl(data.imageUrl);
                return {
                    kind: "saved",
                    imageUrl: data.imageUrl,
                    message: data.message,
                };
            }
            const errors = status === 422 ? resultErrors(data) : [];
            if (errors.length)
                return { kind: "rejected", message: errors.join(" ") };
        } catch (error) {
            if (error instanceof CommandError && error.outcome === "rejected") {
                return { kind: "rejected", message: error.message };
            }
        }
        return {
            kind: "unknown",
            message:
                "The picture save could not be confirmed. Check the saved picture before trying again.",
        };
    }

    async function checkPicture() {
        const saved = await readWriting(readUrl);
        if (!saved)
            return {
                kind: "rejected" as const,
                message: "The saved picture could not be loaded. Try again.",
            };
        setImageUrl(saved.imageUrl);
        return { kind: "checked" as const };
    }

    return (
        <div className="space-y-8">
            <WritingForm
                action={action}
                readUrl={readUrl}
                csrfToken={csrfToken}
                field={notes}
                name="notes"
            />
            <WritingForm
                action={action}
                readUrl={readUrl}
                csrfToken={csrfToken}
                field={lore}
                name="lore"
            />
            <FormSection title="Picture">
                <PictureEditor
                    {...picture}
                    imageUrl={imageUrl}
                    description="Shown on the gang’s notes and lore pages."
                    onSave={savePicture}
                    onCheck={checkPicture}
                />
            </FormSection>
        </div>
    );
}

function WritingForm({
    action,
    readUrl,
    csrfToken,
    field,
    name,
}: EditBase & {
    readUrl: string;
    field: RichTextFieldProps;
    name: "notes" | "lore";
}) {
    const label = name === "notes" ? "Notes" : "Lore";
    const [pending, setPending] = useState(false);
    const [reading, setReading] = useState(false);
    const [errors, setErrors] = useState<string[]>([]);
    const [message, setMessage] = useState("");
    const [earlier, setEarlier] = useState<string | null>(null);
    const busy = useRef(false);

    async function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (busy.current || earlier !== null) return;
        const body = new URLSearchParams();
        const fields = new FormData(event.currentTarget);
        fields.forEach((value, key) => {
            if (typeof value === "string") body.append(key, value);
        });
        const sent = body.get(name) ?? "";
        busy.current = true;
        setPending(true);
        setErrors([]);
        setMessage("");
        try {
            const result = await postForm(action, body, csrfToken);
            if (
                result.status === 200 &&
                typeof result.data.message === "string"
            ) {
                setMessage(result.data.message);
                return;
            }
            const validation =
                result.status === 422 ? resultErrors(result.data) : [];
            if (validation.length) {
                setErrors(validation);
                return;
            }
        } catch (error) {
            if (error instanceof CommandError && error.outcome === "rejected") {
                setErrors([error.message]);
                return;
            }
        } finally {
            busy.current = false;
            setPending(false);
        }
        setEarlier(sent);
        setErrors([
            `The save could not be confirmed. Check the saved ${name} before trying again.`,
        ]);
    }

    async function check() {
        if (busy.current || earlier === null) return;
        busy.current = true;
        setReading(true);
        try {
            const saved = await readWriting(readUrl);
            if (!saved) {
                setErrors([
                    `The saved ${name} could not be loaded. Try again.`,
                ]);
                return;
            }
            setErrors([]);
            setMessage(
                saved[name] === earlier.trim()
                    ? `${label} saved.`
                    : `The gang has different saved ${name}. Your draft is still here.`,
            );
            setEarlier(null);
        } finally {
            busy.current = false;
            setReading(false);
        }
    }

    return (
        <form
            method="post"
            action={action}
            data-busy="off"
            onSubmit={(event) => void save(event)}
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            <input type="hidden" name="act" value={name} />
            <FormSection title={label}>
                <RichTextField {...field} errors={errors} />
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <p role="status" className="text-sm text-muted">
                        {message}
                    </p>
                    {earlier === null ? (
                        <Button
                            size="sm"
                            type="submit"
                            variant="success"
                            busy={pending}
                            disabled={pending}
                        >
                            Save {name}
                        </Button>
                    ) : (
                        <Button
                            size="sm"
                            busy={reading}
                            disabled={reading}
                            onClick={() => void check()}
                        >
                            Check saved {name}
                        </Button>
                    )}
                </div>
            </FormSection>
        </form>
    );
}
