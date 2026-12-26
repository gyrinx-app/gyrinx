import { useState, useEffect } from "react";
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
    controls: SaveControls;
    dismiss: () => void;
    groupId?: string;
}) {
    const [key] = useState(() => crypto.randomUUID());
    const initial = initialLayout(layout);
    const [draft, setDraft] = useState<Arrangement | null>(
        layout.custom ? initial : null,
    );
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
        JSON.stringify(draft) !==
        JSON.stringify(layout.custom ? initial : null);
    const form = useWorkflowForm({
        values: { request_key: key },
        recoveryKey: controls.recoveryKey,
        errors: {},
        csrfToken: sheet.csrfToken,
        commandHref: layout.href,
        onComplete: () => controls.onSaved("Card layout saved."),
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
    const { onFrozen } = controls;
    useEffect(() => {
        onFrozen(form.frozen);
    }, [onFrozen, form.frozen]);
    useEffect(() => {
        if (!dirty || form.frozen) return;
        function back(event: PopStateEvent) {
            event.stopImmediatePropagation();
            history.pushState(history.state, "", sheet.href + "?sheet=cards");
            setEdit(undefined);
            setRegroup(undefined);
            setDiscard(true);
        }
        window.addEventListener("popstate", back, true);
        return () => window.removeEventListener("popstate", back, true);
    }, [dirty, form.frozen, sheet.href]);

    function cancel() {
        if (regroup) setRegroup(undefined);
        else if (edit) setEdit(undefined);
        else if (dirty) setDiscard(!discard);
        else dismiss();
    }
    const error = form.notice || Object.values(form.errors).flat()[0];
    return (
        <Dialog
            title={
                regroup
                    ? "Replace groups?"
                    : edit
                      ? "Card group"
                      : discard
                        ? "Discard changes?"
                        : "Manage cards"
            }
            pending={form.frozen}
            onDismiss={cancel}
            formProps={{ action: layout.href, method: "post" }}
            onSubmit={(event) => {
                event.preventDefault();
                if (form.pending || discard || regroup) return;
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
                if (dirty || form.uncertain)
                    void form.submit(
                        new URLSearchParams({
                            request_key: form.values.request_key,
                            revision: layout.revision,
                            layout: JSON.stringify(draft ?? { order: [] }),
                        }),
                        new URLSearchParams({ cards: "1" }),
                    );
            }}
            footer={
                <>
                    {error && <InlineError>{error}</InlineError>}
                    <FormActions>
                        {regroup ? (
                            <>
                                <Button onClick={cancel}>Back</Button>
                                <Button
                                    onClick={() => {
                                        setDraft(regroup.next);
                                        setRegroup(undefined);
                                    }}
                                >
                                    Group by type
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
                                    disabled={form.frozen}
                                    onClick={cancel}
                                >
                                    Cancel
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
                                        variant="success"
                                        busy={form.pending}
                                        disabled={!dirty && !form.frozen}
                                    >
                                        {form.conflicted
                                            ? "Reload roster"
                                            : form.uncertain
                                              ? "Retry save"
                                              : "Save"}
                                    </Button>
                                )}
                            </>
                        )}
                    </FormActions>
                </>
            }
        >
            {regroup ? (
                <Stack>
                    <Text variant="body">
                        Grouping by type will replace these groups.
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
                        regroup={setRegroup}
                        sheet={sheet}
                        layout={layout}
                        draft={current}
                        disabled={form.frozen}
                        change={setDraft}
                        edit={setEdit}
                        reset={() => setDraft(null)}
                    />
                )
            )}
        </Dialog>
    );
}
