import { useEffect, useState } from "react";
import {
    Stack,
    BulkSelection,
    Button,
    ButtonGroup,
    Checkbox,
    Dialog,
    FormActions,
    Icon,
    InlineError,
    Text,
    useWorkflowForm,
} from "../../ui";
import { ReorderDropLine, ReorderItem, ReorderScope } from "../../ui/reorder";
import type { SaveControls } from "./Decision";
import type { Layout, Sheet } from "./sheet";

function move(order: string[], selected: string[], before: string) {
    const moving = new Set(selected);
    const result = order.filter((id) => !moving.has(id));
    const index = before === "end" ? result.length : result.indexOf(before);
    if (index < 0) return order;
    result.splice(index, 0, ...order.filter((id) => moving.has(id)));
    return result;
}

function step(order: string[], selected: string[], down: boolean) {
    const result = down ? [...order].reverse() : [...order];
    const moving = new Set(selected);
    for (let i = 1; i < result.length; i++) {
        if (moving.has(result[i]) && !moving.has(result[i - 1])) {
            [result[i - 1], result[i]] = [result[i], result[i - 1]];
        }
    }
    return down ? result.reverse() : result;
}

export function CardManager({
    sheet,
    layout,
    controls,
    dismiss,
}: {
    sheet: Sheet;
    layout: Layout;
    controls: SaveControls;
    dismiss: () => void;
}) {
    const [key] = useState(() => crypto.randomUUID());
    const [draft, setDraft] = useState<string[] | null>(
        layout.custom ? layout.order : null,
    );
    const [selected, select] = useState<string[]>([]);
    const [discard, setDiscard] = useState(false);
    const order = draft ?? layout.default;
    const dirty =
        JSON.stringify(draft) !==
        JSON.stringify(layout.custom ? layout.order : null);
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
            setDiscard(true);
        }
        window.addEventListener("popstate", back, true);
        return () => window.removeEventListener("popstate", back, true);
    }, [dirty, form.frozen, sheet.href]);
    function cancel() {
        if (dirty) setDiscard(!discard);
        else dismiss();
    }
    const cards = new Map(
        sheet.members.map(({ card }) => [card.stored.id, card]),
    );
    const names = (id: string) => cards.get(id)!.name;
    const targets = [
        ...order.map((id) => ({ id, label: "Before " + names(id) })),
        { id: "end", label: "Last" },
    ];
    function moving(id: string) {
        return selected.includes(id) ? selected : [id];
    }
    const sources = order.map((id, index) => ({
        id,
        label: names(id),
        origin: id,
        targets: targets
            .map((t) => t.id)
            .filter(
                (target) =>
                    !moving(id).includes(target) &&
                    (moving(id).length === 1
                        ? target !== (order[index + 1] ?? "end")
                        : move(order, selected, target).join() !==
                          order.join()),
            ),
    }));
    const up = step(order, selected, false);
    const down = step(order, selected, true);
    const error = form.notice || Object.values(form.errors).flat()[0];
    return (
        <Dialog
            title={discard ? "Discard changes?" : "Manage cards"}
            pending={form.frozen}
            onDismiss={cancel}
            formProps={{ action: layout.href, method: "post" }}
            onSubmit={(event) => {
                event.preventDefault();
                if (form.pending || discard) return;
                if (form.conflicted) {
                    form.review(controls.review);
                    return;
                }
                if (dirty || form.uncertain)
                    void form.submit(
                        new URLSearchParams({
                            request_key: form.values.request_key,
                            revision: layout.revision,
                            layout: JSON.stringify({ order: draft ?? [] }),
                        }),
                        new URLSearchParams({ cards: "1" }),
                    );
            }}
            footer={
                <>
                    {error && <InlineError>{error}</InlineError>}
                    <FormActions>
                        {discard ? (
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
                            </>
                        )}
                    </FormActions>
                </>
            }
        >
            {!discard && (
                <Stack as="fieldset" spacing="compact" disabled={form.frozen}>
                    <div className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-2 bg-surface dark:bg-ink-900 py-1">
                        <BulkSelection
                            label="Select all models"
                            selected={selected.length}
                            total={order.length}
                            onAll={() => select(order)}
                            onNone={() => select([])}
                        />
                        <ButtonGroup>
                            <Button
                                size="sm"
                                aria-label="Move up"
                                title="Move up"
                                disabled={up.join() === order.join()}
                                onClick={() => setDraft(up)}
                            >
                                <Icon name="arrow-up" />
                            </Button>
                            <Button
                                size="sm"
                                aria-label="Move down"
                                title="Move down"
                                disabled={down.join() === order.join()}
                                onClick={() => setDraft(down)}
                            >
                                <Icon name="arrow-down" />
                            </Button>
                        </ButtonGroup>
                        <Button
                            size="sm"
                            variant="ghost"
                            disabled={!draft}
                            onClick={() => setDraft(null)}
                        >
                            Reset
                        </Button>
                    </div>
                    <ReorderScope
                        sources={sources}
                        targets={targets}
                        disabled={form.frozen}
                        onMove={({ itemId, targetId }) =>
                            setDraft(move(order, moving(itemId), targetId))
                        }
                    >
                        <div className="divide-y divide-box-border border-y border-box-border">
                            {order.map((id, index) => {
                                const card = cards.get(id)!;
                                const checked = selected.includes(id);
                                return (
                                    <ReorderItem key={id} id={id}>
                                        {({ ref, handle, active }) => (
                                            <div>
                                                <ReorderDropLine
                                                    id={id}
                                                    align={
                                                        index === 0
                                                            ? "start"
                                                            : "center"
                                                    }
                                                />
                                                <div
                                                    ref={ref}
                                                    className={`flex items-center gap-3 px-2 ${active || checked ? "bg-accent/10" : ""}`}
                                                >
                                                    {handle}
                                                    <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 py-2">
                                                        <Checkbox
                                                            aria-label={
                                                                card.name
                                                            }
                                                            checked={checked}
                                                            onChange={() =>
                                                                select(
                                                                    checked
                                                                        ? selected.filter(
                                                                              (
                                                                                  item,
                                                                              ) =>
                                                                                  item !==
                                                                                  id,
                                                                          )
                                                                        : [
                                                                              ...selected,
                                                                              id,
                                                                          ],
                                                                )
                                                            }
                                                        />
                                                        <span className="flex min-w-0 flex-1 flex-wrap items-baseline justify-between gap-x-2">
                                                            <Text
                                                                as="span"
                                                                variant="small"
                                                                className="min-w-0 break-words"
                                                            >
                                                                {card.name}
                                                            </Text>
                                                            <Text
                                                                as="span"
                                                                variant="caption"
                                                            >
                                                                {
                                                                    card.profileName
                                                                }
                                                            </Text>
                                                            {sheet.members
                                                                .filter(
                                                                    ({
                                                                        card: {
                                                                            stored,
                                                                        },
                                                                    }) =>
                                                                        stored.id !==
                                                                            id &&
                                                                        layout
                                                                            .roots[
                                                                            stored
                                                                                .id
                                                                        ] ===
                                                                            id,
                                                                )
                                                                .map(
                                                                    ({
                                                                        card: pet,
                                                                    }) => (
                                                                        <Text
                                                                            key={
                                                                                pet
                                                                                    .stored
                                                                                    .id
                                                                            }
                                                                            as="span"
                                                                            variant="caption"
                                                                            className="w-full"
                                                                        >
                                                                            +{" "}
                                                                            {
                                                                                pet.name
                                                                            }
                                                                        </Text>
                                                                    ),
                                                                )}
                                                        </span>
                                                    </label>
                                                </div>
                                            </div>
                                        )}
                                    </ReorderItem>
                                );
                            })}
                            <ReorderDropLine id="end" align="end" />
                        </div>
                    </ReorderScope>
                </Stack>
            )}
        </Dialog>
    );
}
