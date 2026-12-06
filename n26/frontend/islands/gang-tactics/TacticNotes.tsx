import { useRef, useState, type FormEvent } from "react";
import { postForm } from "../../http/command";
import {
    Button,
    Dialog,
    FormActions,
    InlineError,
    InlineGroup,
    RichText,
    SectionHeading,
    Stack,
    type RichTextNode,
} from "../../ui";
import { RichTextField } from "../../ui/RichTextField";
import type { Card } from "./TacticCard";

export type SavedNote = {
    notes: string;
    revision: number;
    content: RichTextNode[];
};
type Draft = { notes: string; revision: number };

function readDraft(key: string): Draft | undefined {
    try {
        const stored = JSON.parse(sessionStorage.getItem(key) ?? "null");
        if (
            stored &&
            typeof stored.notes === "string" &&
            Number.isSafeInteger(stored.revision)
        )
            return stored;
    } catch {
        /* Storage is optional. The editor still keeps its draft in memory. */
    }
}

function remember(key: string, draft?: Draft) {
    try {
        if (draft) sessionStorage.setItem(key, JSON.stringify(draft));
        else sessionStorage.removeItem(key);
    } catch {
        /* In-memory editing still works when storage is unavailable. */
    }
}

function summary(card: Card) {
    return [
        ["Timing", card.timing],
        ["Effect", card.effect],
    ]
        .filter(([, value]) => value)
        .map(([label, value]) => {
            const p = document.createElement("p");
            const strong = document.createElement("strong");
            strong.textContent = label + ": ";
            p.append(strong, value);
            return p.outerHTML;
        })
        .join("");
}

export function TacticNotes({
    card,
    url,
    actor,
    csrfToken,
    close,
    saved,
}: {
    card: Card;
    url: string;
    actor: string;
    csrfToken: string;
    close: () => void;
    saved: (note: SavedNote, confirmed: boolean) => void;
}) {
    const key = `n26:tactic-notes:${actor}:${card.pk}`;
    const [initial] = useState(
        () =>
            readDraft(key) ?? {
                notes: card.notes,
                revision: card.notes_revision,
            },
    );
    const [version, setVersion] = useState(initial.revision);
    const [field, setField] = useState({ html: initial.notes, generation: 0 });
    const draft = useRef(initial.notes);
    const recovered = useRef(
        initial.notes !== card.notes ||
            initial.revision !== card.notes_revision,
    );
    const [prior, setPrior] = useState<string | null>(null);
    const [conflict, setConflict] = useState<SavedNote | null>(null);
    const [error, setError] = useState("");
    const [pending, setPending] = useState(false);
    const sending = useRef(false);
    const suggestion = Boolean(card.timing || card.effect);
    function changed(html: string) {
        draft.current = html;
        if (recovered.current)
            remember(key, { notes: html, revision: version });
    }
    function replaceDraft(html: string) {
        changed(html);
        setField({ html, generation: field.generation + 1 });
    }
    function swap() {
        const html = prior === null ? summary(card) : prior;
        setPrior(prior === null ? draft.current : null);
        replaceDraft(html);
    }
    function dismiss() {
        remember(key);
        close();
    }
    async function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (!url || sending.current) return;
        sending.current = true;
        const sent = String(
            new FormData(event.currentTarget).get("notes") ?? draft.current,
        );
        draft.current = sent;
        const revision = conflict?.revision ?? version;
        setPending(true);
        setError("");
        recovered.current = true;
        remember(key, { notes: sent, revision });
        try {
            const { status, data } = await postForm(
                url,
                new URLSearchParams({
                    notes: sent,
                    revision: String(revision),
                }),
                csrfToken,
            );
            if (status !== 200 && status !== 409)
                throw new Error(
                    typeof data.error === "string"
                        ? data.error
                        : "Your notes could not be saved.",
                );
            if (
                typeof data.notes !== "string" ||
                typeof data.revision !== "number" ||
                !Number.isSafeInteger(data.revision) ||
                !Array.isArray(data.content)
            )
                throw new Error(
                    "The save could not be confirmed. Your draft is still here.",
                );
            const note = {
                notes: data.notes,
                revision: data.revision,
                content: data.content as RichTextNode[],
            };
            saved(note, status === 200);
            if (status === 409) {
                setConflict(note);
                return;
            }
            setVersion(note.revision);
            setConflict(null);
            if (draft.current === sent) dismiss();
            else
                remember(key, {
                    notes: draft.current,
                    revision: note.revision,
                });
        } catch (failure) {
            setError(
                failure instanceof Error
                    ? failure.message
                    : "Your notes could not be saved.",
            );
        } finally {
            sending.current = false;
            setPending(false);
        }
    }
    return (
        <Dialog
            title={url ? `Notes on ${card.name}` : card.name}
            onDismiss={dismiss}
            onSubmit={save}
            pending={pending}
            returnFocusId={`notes-${card.pk}`}
        >
            <Stack>
                {url ? (
                    <RichTextField
                        key={field.generation}
                        id="tactic-notes-field"
                        name="notes"
                        label="Card notes"
                        description="Anyone who can view this gang can read and print your saved notes."
                        initialValue={field.html}
                        rows={5}
                        config={{
                            license_key: "gpl",
                            menubar: false,
                            toolbar: false,
                            statusbar: false,
                            promotion: false,
                            branding: false,
                            height: 180,
                            plugins: "lists",
                            valid_elements: "p,br,strong/b,em/i,u,ul,ol,li",
                            formats: {
                                underline: { inline: "u", exact: true },
                            },
                        }}
                        onChange={changed}
                    />
                ) : (
                    <>
                        <SectionHeading level={3}>
                            Suggested summary
                        </SectionHeading>
                        {card.timing && <p>{card.timing}</p>}
                        {card.effect && <p>{card.effect}</p>}
                    </>
                )}
                {url && (suggestion || card.notes) && (
                    <InlineGroup>
                        {suggestion && (
                            <Button
                                size="sm"
                                variant="text"
                                disabled={pending}
                                onClick={swap}
                            >
                                {prior === null
                                    ? "Use suggested summary"
                                    : "Restore my notes"}
                            </Button>
                        )}
                        {card.notes && (
                            <Button
                                size="sm"
                                variant="text"
                                disabled={pending}
                                onClick={() => {
                                    setPrior(null);
                                    replaceDraft("");
                                }}
                            >
                                Clear notes
                            </Button>
                        )}
                    </InlineGroup>
                )}
                {conflict && (
                    <div>
                        <InlineError>
                            These notes changed in another tab. Review the saved
                            version before replacing it with your draft.
                        </InlineError>
                        {conflict.notes ? (
                            <RichText content={conflict.content} />
                        ) : (
                            <p>The saved note is empty.</p>
                        )}
                    </div>
                )}
                {error && <InlineError>{error}</InlineError>}
                <FormActions>
                    {url && (
                        <Button
                            type="submit"
                            variant="success"
                            busy={pending}
                            disabled={pending}
                        >
                            {conflict ? "Replace saved notes" : "Save notes"}
                        </Button>
                    )}
                    <Button onClick={dismiss} disabled={pending}>
                        {url ? "Cancel" : "Close"}
                    </Button>
                </FormActions>
            </Stack>
        </Dialog>
    );
}
