import {
    type FormEvent,
    useCallback,
    useEffect,
    useRef,
    useState,
} from "react";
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
    type PictureCheckResult,
    type PictureEditorProps,
    type PictureSaveResult,
} from "../../ui/PictureEditor";
import { RichTextField, type RichTextFieldProps } from "../../ui/RichTextField";

type EditBase = { action: string; csrfToken: string };
type WritingField = "notes" | "lore";
type EditSection = WritingField | "picture";
type EditRevisions = Record<EditSection, string>;
type TextRevision = { value: string; revision: string };
type WritingDraft = TextRevision & { submitted: TextRevision | null };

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
    recoveryKey: string;
    revisions: EditRevisions;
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

type CheckedWriting = {
    notes: string;
    lore: string;
    imageUrl: string;
    revisions: EditRevisions;
    unchanged: boolean;
};

async function checkWriting(
    action: string,
    csrfToken: string,
    field: EditSection,
    revision: string,
): Promise<CheckedWriting | null> {
    try {
        const body = new URLSearchParams({
            act: "check-edit",
            field,
            revision,
        });
        const { status, data } = await postForm(action, body, csrfToken);
        const revisions = data.revisions as EditRevisions | undefined;
        return status === 200 &&
            typeof data.notes === "string" &&
            typeof data.lore === "string" &&
            typeof data.imageUrl === "string" &&
            typeof data.unchanged === "boolean" &&
            typeof revisions?.notes === "string" &&
            typeof revisions.lore === "string" &&
            typeof revisions.picture === "string"
            ? {
                  notes: data.notes,
                  lore: data.lore,
                  imageUrl: data.imageUrl,
                  revisions,
                  unchanged: data.unchanged,
              }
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

function isTextRevision(value: unknown): value is TextRevision {
    return (
        !!value &&
        typeof value === "object" &&
        "value" in value &&
        typeof value.value === "string" &&
        "revision" in value &&
        typeof value.revision === "string"
    );
}

function readDraft(key: string): WritingDraft | null {
    try {
        const draft: unknown = JSON.parse(
            sessionStorage.getItem(key) ?? "null",
        );
        if (!isTextRevision(draft)) return null;
        const submitted = "submitted" in draft ? draft.submitted : null;
        return {
            value: draft.value,
            revision: draft.revision,
            submitted: isTextRevision(submitted) ? submitted : null,
        };
    } catch {
        return null;
    }
}

function useWritingNavigation() {
    const unsettled = useRef(new Set<EditSection>());
    const allowUnloadUntil = useRef(0);
    const reportUnsettled = useCallback(
        (field: EditSection, active: boolean) => {
            if (active) unsettled.current.add(field);
            else unsettled.current.delete(field);
        },
        [],
    );

    useEffect(() => {
        function beforeUnload(event: BeforeUnloadEvent) {
            if (
                !unsettled.current.size ||
                Date.now() < allowUnloadUntil.current
            )
                return;
            event.preventDefault();
            event.returnValue = "";
        }
        function guardLink(event: MouseEvent) {
            if (
                !unsettled.current.size ||
                event.defaultPrevented ||
                event.button !== 0 ||
                event.ctrlKey ||
                event.metaKey ||
                event.shiftKey ||
                event.altKey ||
                !(event.target instanceof Element)
            )
                return;

            const link = event.target.closest<HTMLAnchorElement>("a[href]");
            if (
                !link ||
                (link.target && link.target !== "_self") ||
                link.download
            )
                return;
            const destination = new URL(link.href);
            if (
                destination.protocol !== "http:" &&
                destination.protocol !== "https:"
            )
                return;
            if (
                destination.hash &&
                destination.origin === location.origin &&
                destination.pathname === location.pathname &&
                destination.search === location.search
            )
                return;

            if (
                !link.hasAttribute("data-gang-edit-reload") &&
                !window.confirm("A save still needs checking. Leave this page?")
            ) {
                event.preventDefault();
                return;
            }
            // The link already asked the reader or is the explicit recovery route.
            allowUnloadUntil.current = Date.now() + 1_000;
        }
        window.addEventListener("beforeunload", beforeUnload);
        document.addEventListener("click", guardLink, true);
        return () => {
            window.removeEventListener("beforeunload", beforeUnload);
            document.removeEventListener("click", guardLink, true);
        };
    }, []);

    return reportUnsettled;
}

function Writing({
    action,
    readUrl,
    csrfToken,
    notes,
    lore,
    picture,
    revisions,
    recoveryKey,
}: NotesEdit) {
    const reportUnsettled = useWritingNavigation();
    const [imageUrl, setImageUrl] = useState(picture.imageUrl);
    const [pictureRevision, setPictureRevision] = useState(revisions.picture);
    const reportPictureUnsettled = useCallback(
        (active: boolean) => reportUnsettled("picture", active),
        [reportUnsettled],
    );

    async function savePicture(
        change: PictureChange,
    ): Promise<PictureSaveResult> {
        const body = new FormData();
        body.set("act", "picture");
        body.set("revision", pictureRevision);
        if ("image" in change) body.set("image", change.image);
        else body.set("remove_image", "on");
        try {
            const { status, data } = await postForm(action, body, csrfToken);
            if (
                typeof data.imageUrl === "string" &&
                typeof data.revision === "string"
            ) {
                if (status === 200 && typeof data.message === "string") {
                    setImageUrl(data.imageUrl);
                    setPictureRevision(data.revision);
                    return {
                        kind: "saved",
                        imageUrl: data.imageUrl,
                        message: data.message,
                    };
                }
                if (status === 409) {
                    setImageUrl(data.imageUrl);
                    setPictureRevision(data.revision);
                }
            }
            if (status === 409 || status === 422) {
                return {
                    kind: "rejected",
                    message:
                        resultErrors(data).join(" ") ||
                        "The picture could not be saved. Reload the page and try again.",
                };
            }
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

    async function checkPicture(): Promise<PictureCheckResult> {
        const saved = await checkWriting(
            action,
            csrfToken,
            "picture",
            pictureRevision,
        );
        if (!saved)
            return {
                kind: "rejected",
                message: "The saved picture could not be loaded. Try again.",
            };
        setImageUrl(saved.imageUrl);
        setPictureRevision(saved.revisions.picture);
        return { kind: saved.unchanged ? "unchanged" : "changed" };
    }

    return (
        <div className="space-y-8">
            <WritingForm
                action={action}
                readUrl={readUrl}
                csrfToken={csrfToken}
                field={notes}
                name="notes"
                initialRevision={revisions.notes}
                storageKey={`${recoveryKey}:notes`}
                reportUnsettled={reportUnsettled}
            />
            <WritingForm
                action={action}
                readUrl={readUrl}
                csrfToken={csrfToken}
                field={lore}
                name="lore"
                initialRevision={revisions.lore}
                storageKey={`${recoveryKey}:lore`}
                reportUnsettled={reportUnsettled}
            />
            <FormSection title="Picture">
                <PictureEditor
                    {...picture}
                    imageUrl={imageUrl}
                    description="Shown on the gang’s notes and lore pages."
                    onSave={savePicture}
                    onCheck={checkPicture}
                    onUnsettled={reportPictureUnsettled}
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
    initialRevision,
    storageKey,
    reportUnsettled,
}: EditBase & {
    readUrl: string;
    field: RichTextFieldProps;
    name: WritingField;
    initialRevision: string;
    storageKey: string;
    reportUnsettled: (field: EditSection, active: boolean) => void;
}) {
    const label = name === "notes" ? "Notes" : "Lore";
    const uncertainMessage = `The save could not be confirmed. Check the saved ${name} before trying again.`;
    const [restored] = useState(() => readDraft(storageKey));
    const baseline = useRef(field.initialValue);
    const text = useRef(restored?.value ?? field.initialValue);
    const revision = useRef(restored?.revision ?? initialRevision);
    const [earlier, setEarlier] = useState(restored?.submitted ?? null);
    const submitted = useRef(earlier);
    const [pending, setPending] = useState(false);
    const [reading, setReading] = useState(false);
    const [errors, setErrors] = useState<string[]>(
        earlier ? [uncertainMessage] : [],
    );
    const [message, setMessage] = useState(
        restored && !earlier ? "Unsaved draft restored." : "",
    );
    const [reload, setReload] = useState(false);
    const busy = useRef(false);
    const mounted = useRef(true);

    useEffect(() => {
        mounted.current = true;
        reportUnsettled(name, submitted.current !== null);
        return () => {
            mounted.current = false;
            reportUnsettled(name, false);
        };
    }, [name, reportUnsettled]);

    function remember() {
        try {
            if (
                !submitted.current &&
                text.current.trim() === baseline.current.trim()
            ) {
                sessionStorage.removeItem(storageKey);
                return;
            }
            const draft: WritingDraft = {
                value: text.current,
                revision: revision.current,
                submitted: submitted.current,
            };
            sessionStorage.setItem(storageKey, JSON.stringify(draft));
        } catch {
            // In-page recovery remains available if browser storage is blocked.
        }
    }

    function retain(value: TextRevision | null) {
        submitted.current = value;
        setEarlier(value);
        reportUnsettled(name, value !== null);
        remember();
    }

    function change(value: string) {
        text.current = value;
        remember();
    }

    async function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (busy.current || earlier !== null) return;
        const body = new URLSearchParams();
        const fields = new FormData(event.currentTarget);
        fields.forEach((value, key) => {
            if (typeof value === "string") body.append(key, value);
        });
        body.set("revision", revision.current);
        const sent = body.get(name) ?? "";
        text.current = sent;
        busy.current = true;
        setPending(true);
        setErrors([]);
        setMessage("");
        setReload(false);
        retain({ value: sent, revision: revision.current });
        try {
            const { status, data } = await postForm(action, body, csrfToken);
            if (!mounted.current) return;
            const savedValue = data[name];
            if (
                status === 200 &&
                typeof data.revision === "string" &&
                typeof data.message === "string"
            ) {
                revision.current = data.revision;
                baseline.current =
                    typeof savedValue === "string" ? savedValue : sent;
                setMessage(data.message);
                retain(null);
                return;
            }
            if (status === 409 || status === 422) {
                if (
                    status === 409 &&
                    typeof data.revision === "string" &&
                    typeof savedValue === "string"
                ) {
                    revision.current = data.revision;
                    baseline.current = savedValue;
                }
                const validation = resultErrors(data);
                setErrors(
                    validation.length
                        ? validation
                        : [
                              `The ${name} could not be saved. Reload the page and try again.`,
                          ],
                );
                setReload(!validation.length);
                retain(null);
                return;
            }
        } catch (error) {
            if (!mounted.current) return;
            if (error instanceof CommandError && error.outcome === "rejected") {
                setErrors([error.message]);
                setReload(true);
                retain(null);
                return;
            }
        } finally {
            busy.current = false;
            if (mounted.current) setPending(false);
        }
        setErrors([uncertainMessage]);
        setReload(true);
    }

    async function check() {
        if (busy.current || earlier === null) return;
        busy.current = true;
        setReading(true);
        try {
            const saved = await checkWriting(
                action,
                csrfToken,
                name,
                earlier.revision,
            );
            if (!mounted.current) return;
            if (!saved) {
                setErrors([
                    `The previous ${name} save still needs checking. Try again or reload the editor.`,
                ]);
                setReload(true);
                return;
            }
            setErrors([]);
            setReload(false);
            revision.current = saved.revisions[name];
            baseline.current = saved[name];
            if (saved[name] === earlier.value.trim()) {
                setMessage(`${label} saved.`);
            } else if (saved.unchanged) {
                setMessage(
                    `Your draft is still here. Save ${name} to try again.`,
                );
            } else {
                setMessage(
                    `The gang has different saved ${name}. Your draft is still here.`,
                );
            }
            retain(null);
        } finally {
            busy.current = false;
            if (mounted.current) setReading(false);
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
                <div>
                    <RichTextField
                        {...field}
                        initialValue={restored?.value ?? field.initialValue}
                        onChange={change}
                    />
                    <div role="alert" aria-atomic="true">
                        {errors.length > 0 && (
                            <div className="mt-1.5">
                                <FieldErrors errors={errors} />
                            </div>
                        )}
                    </div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <p role="status" className="text-sm text-muted">
                        {message}
                    </p>
                    <div className="ml-auto flex flex-wrap items-center gap-2">
                        {(reload || (earlier && !pending)) && (
                            <ButtonLink
                                href={readUrl}
                                variant="ghost"
                                size="sm"
                                data-gang-edit-reload
                            >
                                Reload editor
                            </ButtonLink>
                        )}
                        {!earlier || pending ? (
                            <Button
                                type="submit"
                                variant="success"
                                size="sm"
                                busy={pending}
                                disabled={pending}
                            >
                                Save {name}
                            </Button>
                        ) : (
                            <Button
                                type="button"
                                size="sm"
                                busy={reading}
                                disabled={reading}
                                onClick={() => void check()}
                            >
                                Check saved {name}
                            </Button>
                        )}
                    </div>
                </div>
            </FormSection>
        </form>
    );
}
