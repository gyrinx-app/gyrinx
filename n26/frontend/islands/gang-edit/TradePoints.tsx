import { useEffect, useRef, useState } from "react";
import {
    Alert,
    Button,
    Dialog,
    FormActions,
    FormSection,
    Stack,
    Text,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";
import { Grants, VisitPicker, VisitReceipt } from "./TradeFields";
import {
    useTradeCommand,
    type Kind,
    type TradeControl,
} from "./useTradeCommand";
import type { TradeSettings } from "./trade";

function visitDescription(page: TradeSettings) {
    const prefix = page.manual
        ? "This visit is separate from the campaign cycle. "
        : "";
    if (page.visit.receipt)
        return (
            prefix +
            "You can spend these Trade Points on any model in the gang. Completing the visit discards any unspent points."
        );
    return (
        prefix +
        (page.visit.offer.groups.length
            ? "Select models to add their Trade Points, or enter the total yourself."
            : "Enter the Trade Points available for this visit.")
    );
}

function loss(remaining: number) {
    if (remaining < 0)
        return "The gang has spent " + -remaining + " TP more than it brought.";
    if (!remaining) return "There are no unspent Trade Points.";
    return remaining === 1
        ? "The gang will lose 1 unspent Trade Point."
        : "The gang will lose " + remaining + " unspent Trade Points.";
}

function changedVisit(
    before: TradeSettings["visit"],
    after: TradeSettings["visit"],
) {
    if (!after.receipt) return "There is no open visit.";
    if (after.activity !== before.activity)
        return "The gang has started another visit.";
    const previous = before.receipt?.remaining;
    if (previous !== undefined && previous !== after.receipt.remaining)
        return `The balance changed from ${previous} TP to ${after.receipt.remaining} TP.`;
    return "Check the latest receipt before confirming again.";
}

function Visit(control: TradeControl) {
    const { page, blocked } = control;
    const { visit } = page;
    const { command, submit, review, resume, latest } = useTradeCommand(
        control,
        "visit",
    );
    const [confirm, setConfirm] = useState(false);
    const [checked, setChecked] = useState(
        () => command.recoveredSubmission?.labels.getAll("selected") ?? [],
    );
    const picker = visit.offer;
    const label = resume
        ? "Return to action"
        : review
          ? "Review current visit"
          : command.uncertain
            ? "Retry save"
            : picker
              ? "Start visit"
              : "Complete visit";
    const actions = (
        <CommandActions
            workflow={command}
            inlineFields={picker ? ["visiting", "brought"] : []}
            submitDisabled={blocked}
            submitLabel={label}
            onReview={review}
            variant={
                review || command.uncertain || picker ? "primary" : "danger"
            }
            cancelUrl=""
            onDismiss={confirm ? () => setConfirm(false) : undefined}
        />
    );

    return (
        <FormSection
            boxed
            title={
                page.manual ? "Manual Trading Post visit" : "Visit Trading Post"
            }
            description={visitDescription(page)}
        >
            <form
                method="post"
                action={visit.href}
                data-busy="off"
                noValidate
                onSubmit={(event) => {
                    event.preventDefault();
                    if (blocked || command.pending || review) return;
                    if (visit.receipt && !command.uncertain) setConfirm(true);
                    else submit(checked);
                }}
            >
                <Stack spacing="generous">
                    {picker ? (
                        <VisitPicker
                            offer={picker}
                            checked={checked}
                            brought={command.values.brought}
                            errors={command.errors}
                            disabled={blocked || command.frozen}
                            onAmount={(brought) => {
                                command.clearFieldError("brought");
                                command.setValues({
                                    ...command.values,
                                    brought,
                                });
                            }}
                            onChange={(selected) => {
                                command.clearFieldError("visiting");
                                if (selected.length)
                                    command.clearFieldError("brought");
                                setChecked(selected);
                            }}
                        />
                    ) : (
                        <VisitReceipt receipt={visit.receipt} />
                    )}
                    <div className="border-t border-box-border pt-4">
                        {visit.receipt && (confirm || !command.hasErrors) ? (
                            <FormActions>
                                <Button
                                    type="submit"
                                    variant="default"
                                    disabled={blocked}
                                >
                                    Complete visit
                                </Button>
                            </FormActions>
                        ) : (
                            actions
                        )}
                    </div>
                </Stack>
            </form>
            {confirm && visit.receipt && (
                <Dialog
                    title={
                        review
                            ? "Trading Post update"
                            : command.uncertain
                              ? "Check this visit"
                              : "Complete this visit?"
                    }
                    pending={command.pending}
                    onDismiss={() => setConfirm(false)}
                    onSubmit={(event) => {
                        event.preventDefault();
                        if (!review) submit();
                    }}
                    footer={actions}
                >
                    <Text variant="body">
                        {resume
                            ? "Return to the action that brought you here."
                            : latest
                              ? changedVisit(visit, latest.visit)
                              : command.uncertain
                                ? "Retry to check whether this visit was completed."
                                : loss(visit.receipt.remaining)}
                    </Text>
                </Dialog>
            )}
        </FormSection>
    );
}

function FoundingControl(control: TradeControl) {
    const { page, blocked } = control;
    const { founding } = page;
    const { command, submit, review, resume } = useTradeCommand(
        control,
        "founding",
    );
    const { act } = founding;
    if (!act && !command.uncertain) return null;
    const description = {
        start: "Start founding to use personal Trade Points while hiring and equipping the gang.",
        finish: "Complete founding when you have finished hiring and equipping the gang. Unspent founding points become unavailable until you reopen the action.",
        reopen: "Use the original models’ remaining Trade Points. Previous spending still counts.",
        "": "",
    }[act];
    const label = {
        start: "Start founding",
        finish: "Complete founding",
        reopen: "Reopen founding",
        "": "",
    }[act];
    return (
        <FormSection
            boxed
            title="Founding Trade Points"
            description={description}
        >
            <form
                method="post"
                action={founding.href}
                data-busy="off"
                onSubmit={(event) => {
                    event.preventDefault();
                    if (!blocked && !review) submit();
                }}
            >
                <Stack>
                    <Grants founding={founding} />
                    <div className="border-t border-box-border pt-4">
                        <CommandActions
                            workflow={command}
                            submitDisabled={blocked}
                            submitLabel={
                                resume
                                    ? "Return to action"
                                    : review
                                      ? "Review founding"
                                      : command.uncertain
                                        ? "Retry save"
                                        : label
                            }
                            variant="default"
                            cancelUrl=""
                            onReview={review}
                        />
                    </div>
                </Stack>
            </form>
        </FormSection>
    );
}

export function TradePoints({
    initial,
    onPending,
}: {
    initial: TradeSettings;
    onPending: (value: boolean) => void;
}) {
    const [page, setPage] = useState(initial);
    const [pending, setPending] = useState<Kind | null>(null);
    const saving = useRef(false);
    const focus = useRef<Kind | null>(null);
    const visit = useRef<HTMLDivElement>(null);
    const founding = useRef<HTMLDivElement>(null);

    useEffect(() => {
        if (!focus.current) return;
        const target =
            focus.current === "founding" && page.founding.act
                ? founding
                : visit;
        target.current?.focus();
        focus.current = null;
    }, [page]);

    function control(kind: Kind): TradeControl {
        return {
            page,
            blocked: pending !== null && pending !== kind,
            busy: () => saving.current,
            onPending(value) {
                saving.current = value;
                setPending(value ? kind : null);
                onPending(value);
            },
            replace(next) {
                focus.current = kind;
                // Keep an untouched visit picker mounted while founding changes.
                if (
                    kind === "founding" &&
                    page.visit.revision === next.visit.revision
                ) {
                    setPage({
                        ...next,
                        visit: {
                            ...next.visit,
                            requestKey: page.visit.requestKey,
                        },
                    });
                } else setPage(next);
            },
        };
    }

    return (
        <Stack spacing="generous">
            {page.excludedType && (
                <Alert title="Other action" dismissible={false}>
                    {page.excludedType} gangs do not usually visit the Trading
                    Post. You can still use it for house rules or an exception.
                </Alert>
            )}
            <div
                ref={visit}
                role="region"
                aria-label="Trading Post"
                tabIndex={-1}
                className="scroll-mt-20"
            >
                <Visit key={page.visit.requestKey} {...control("visit")} />
            </div>
            <div
                ref={founding}
                role="region"
                aria-label="Founding"
                tabIndex={-1}
                className="empty:hidden scroll-mt-20"
            >
                <FoundingControl
                    key={page.founding.requestKey}
                    {...control("founding")}
                />
            </div>
        </Stack>
    );
}
