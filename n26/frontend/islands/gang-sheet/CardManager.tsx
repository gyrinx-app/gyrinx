import { useState, useEffect, useLayoutEffect, useRef } from "react";
import {
    Button,
    Checkbox,
    Dialog,
    Field,
    FormActions,
    Input,
    InlineError,
    Stack,
    Text,
    useWorkflowForm,
} from "../../ui";
import { ColourPicker } from "../../ui/ColourPicker";
import type { SaveControls } from "./Decision";
import type { Layout, Sheet } from "./sheet";
import {
    combine,
    initialLayout,
    type Arrangement,
    type Group,
} from "./cardLayout";
import {
    DepartureReview,
    recoveredReview,
    removalParams,
    validPreview,
    type Queue,
    type Preview,
} from "./CardDepartures";
import { read } from "./useSheet";
import { ManageList } from "./ManageList";

export function CardManager({
    sheet,
    layout,
    controls,
    dismiss,
    groupId,
}: {
    sheet: Sheet;
    layout: Layout;
    controls: SaveControls & {
        onCardBack: (handler: (() => void) | null) => void;
    };
    dismiss: () => void;
    groupId?: string;
}) {
    const [key] = useState(() => crypto.randomUUID());
    const [queue, setQueue] = useState<Queue>({});
    const staged = Object.keys(queue).length > 0;
    const [preview, setPreview] = useState<Preview>();
    const [stash, setStash] = useState<string[]>([]);
    const [checking, setChecking] = useState(false);
    const [problem, report] = useState("");
    const pendingReview = useRef<AbortController | null>(null);
    useEffect(() => () => pendingReview.current?.abort(), []);

    function stage(ids: string[], action?: "refund" | "delete") {
        const next = { ...queue };
        for (const id of ids) {
            if (action) next[id] = action;
            else delete next[id];
        }
        setQueue(next);
        report("");
        setStash([]);
    }
    async function checkSelection() {
        if (!layout.previewHref || pendingReview.current) return;
        const work = new AbortController();
        pendingReview.current = work;
        setChecking(true);
        report("");
        try {
            const data = await read(
                layout.previewHref + "?" + removalParams(queue),
                work.signal,
            );
            if (validPreview(data, queue)) setPreview(data);
            else
                report(
                    typeof data === "object" &&
                        data &&
                        "error" in data &&
                        typeof data.error === "string"
                        ? data.error
                        : "Could not review these models. Reload the roster and try again.",
                );
        } catch {
            if (!work.signal.aborted)
                report(
                    "Could not load the review. Check your connection and try again.",
                );
        } finally {
            pendingReview.current = null;
            setChecking(false);
        }
    }
    const initial = initialLayout(layout);
    const [draft, setDraft] = useState<Arrangement | null>(
        layout.custom ? initial : null,
    );
    const [resetKey, setResetKey] = useState(0);
    const current = draft ?? initialLayout(layout, true);
    const [edit, setEdit] = useState<Group | undefined>(() =>
        initial.groups.find((group) => group.ids[0] === groupId),
    );
    const [regroup, setRegroup] = useState<{
        groups: Group[];
        partial: boolean;
        next: Arrangement;
    }>();
    const [discard, setDiscard] = useState(false);
    const dirty =
        (layout.custom && resetKey > 0) ||
        staged ||
        JSON.stringify(draft) !==
            JSON.stringify(layout.custom ? initial : null);
    const form = useWorkflowForm({
        values: { request_key: key },
        recoveryKey: controls.recoveryKey,
        errors: {},
        csrfToken: sheet.csrfToken,
        commandHref: layout.href,
        onComplete: (): void =>
            controls.onSaved(
                staged || retryingRemovals
                    ? "Roster updated."
                    : "Card layout saved.",
            ),
        interpret(code, data) {
            if (code === 200 && data.requestKey === form.values.request_key)
                return { kind: "completed" };
            if (
                code === 409 &&
                data.code === "sheet_changed" &&
                typeof data.error === "string"
            )
                return { kind: "conflict", errors: { form: [data.error] } };
            if (code === 422 && typeof data.error === "string")
                return { kind: "invalid", errors: { form: [data.error] } };
            return null;
        },
    });
    const recovered = form.recoveredSubmission;
    const retryingRemovals = recovered?.body.has("confirmation");
    const review =
        preview ??
        (retryingRemovals && recovered
            ? recoveredReview(recovered)
            : undefined);
    const { onFrozen, onCardBack } = controls;
    useEffect(() => {
        onFrozen(form.frozen || checking);
    }, [onFrozen, form.frozen, checking]);
    useLayoutEffect(() => {
        if (!dirty || form.frozen || checking) return;
        onCardBack(() => {
            setPreview(undefined);
            setEdit(undefined);
            setRegroup(undefined);
            setDiscard(true);
        });
        return () => onCardBack(null);
    }, [dirty, form.frozen, checking, onCardBack]);

    function cancel() {
        if (preview) setPreview(undefined);
        else if (regroup) setRegroup(undefined);
        else if (edit) setEdit(undefined);
        else if (dirty) setDiscard(!discard);
        else dismiss();
    }
    function submitLabel() {
        if (form.conflicted) return "Reload roster";
        if (form.uncertain) return "Retry save";
        if (!preview) return staged ? "Review changes" : "Save";
        if (preview.rows.every((row) => row.kind === "refund"))
            return "Confirm refund";
        if (preview.rows.every((row) => row.kind === "delete"))
            return "Confirm deletion";
        return "Refund and delete";
    }
    const error =
        problem || form.notice || Object.values(form.errors).flat()[0];
    return (
        <Dialog
            title={
                review || retryingRemovals
                    ? "Review roster changes"
                    : regroup
                      ? "Replace groups?"
                      : edit
                        ? "Card group"
                        : discard
                          ? "Discard changes?"
                          : "Manage cards"
            }
            headerAction={
                !review &&
                !retryingRemovals &&
                !edit &&
                !regroup &&
                !discard && (
                    <Button
                        size="sm"
                        variant="subtle"
                        disabled={!draft || form.frozen || checking}
                        onClick={() => {
                            setDraft(null);
                            setResetKey((key) => key + 1);
                        }}
                    >
                        Reset layout
                    </Button>
                )
            }
            pending={form.frozen || checking}
            onDismiss={cancel}
            formProps={{ action: layout.href, method: "post" }}
            onSubmit={(event) => {
                event.preventDefault();
                if (form.pending || checking || discard || regroup) return;
                if (edit) {
                    if (edit.name.trim()) {
                        setDraft(
                            combine(current, {
                                ...edit,
                                name: edit.name.trim(),
                            }),
                        );
                        setEdit(undefined);
                    }
                    return;
                }
                if (form.conflicted) {
                    form.review(controls.review);
                    return;
                }
                if (staged && !preview && !form.uncertain) {
                    void checkSelection();
                    return;
                }
                if (!dirty && !form.uncertain) return;
                const payload = removalParams(queue);
                payload.set("request_key", form.values.request_key);
                payload.set("revision", layout.revision);
                const arrangement = draft ?? { order: [] };
                payload.set(
                    "layout",
                    JSON.stringify(
                        resetKey
                            ? { ...arrangement, reset: true }
                            : arrangement,
                    ),
                );
                if (preview) {
                    payload.set("confirmation", preview.confirmation);
                    for (const id of stash) payload.append("stash", id);
                }
                const labels = new URLSearchParams({ cards: "1" });
                if (preview) labels.set("review", JSON.stringify(preview));
                void form.submit(payload, labels);
            }}
            footer={
                <>
                    {error && <InlineError>{error}</InlineError>}
                    <FormActions>
                        {regroup ? (
                            <>
                                <Button onClick={cancel}>Back</Button>
                                <Button
                                    key="regroup"
                                    onClick={() => {
                                        setDraft(regroup.next);
                                        setRegroup(undefined);
                                    }}
                                >
                                    Group by profile
                                </Button>
                            </>
                        ) : discard ? (
                            <>
                                <Button onClick={cancel}>Keep editing</Button>
                                <Button variant="danger" onClick={dismiss}>
                                    Discard
                                </Button>
                            </>
                        ) : (
                            <>
                                <Button
                                    variant="ghost"
                                    disabled={form.frozen || checking}
                                    onClick={cancel}
                                >
                                    {preview ? "Back" : "Cancel"}
                                </Button>
                                {edit ? (
                                    <Button
                                        type="submit"
                                        disabled={!edit.name.trim()}
                                    >
                                        Done
                                    </Button>
                                ) : (
                                    <Button
                                        type="submit"
                                        variant={
                                            review || retryingRemovals
                                                ? "danger"
                                                : "success"
                                        }
                                        busy={form.pending || checking}
                                        disabled={!dirty && !form.frozen}
                                    >
                                        {submitLabel()}
                                    </Button>
                                )}
                            </>
                        )}
                    </FormActions>
                </>
            }
        >
            {review ? (
                <DepartureReview
                    preview={review}
                    disabled={form.frozen}
                    stash={recovered?.body.getAll("stash") ?? stash}
                    onStash={setStash}
                />
            ) : retryingRemovals ? (
                <Text variant="body">
                    Retrying completes the refunds or deletions you confirmed.
                    You can’t undo them.
                </Text>
            ) : regroup ? (
                <Stack>
                    <Text variant="body">
                        Grouping by profile will replace these groups.
                        {regroup.partial &&
                            " Unselected models will leave these groups."}
                    </Text>
                    <Text as="ul" variant="small">
                        {regroup.groups.map((g) => (
                            <li key={g.ids[0]}>{g.name}</li>
                        ))}
                    </Text>
                </Stack>
            ) : edit ? (
                <Stack>
                    {edit.casualties && (
                        <Text variant="supporting">
                            Fighters and vehicles join this group when they die
                            or are destroyed.
                        </Text>
                    )}
                    <Field htmlFor="card-group-name" label="Group name">
                        <Input
                            id="card-group-name"
                            required
                            maxLength={60}
                            autoFocus
                            value={edit.name}
                            onChange={(event) =>
                                setEdit({ ...edit, name: event.target.value })
                            }
                        />
                    </Field>
                    <ColourPicker
                        name="colour"
                        label="Colour"
                        value={edit.colour}
                        onChange={(colour) => setEdit({ ...edit, colour })}
                    />
                    <Field
                        htmlFor="card-group-outline"
                        variant="toggle"
                        label="Outline this group"
                    >
                        <Checkbox
                            id="card-group-outline"
                            checked={edit.outline}
                            onChange={() =>
                                setEdit({ ...edit, outline: !edit.outline })
                            }
                        />
                    </Field>
                </Stack>
            ) : (
                !discard && (
                    <ManageList
                        key={resetKey}
                        queue={queue}
                        stage={stage}
                        regroup={setRegroup}
                        sheet={sheet}
                        layout={layout}
                        draft={current}
                        disabled={form.frozen || checking}
                        change={setDraft}
                        edit={setEdit}
                    />
                )
            )}
        </Dialog>
    );
}
