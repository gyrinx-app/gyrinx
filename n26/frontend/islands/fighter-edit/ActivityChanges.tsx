import { useEffect, useRef, useState } from "react";
import {
    Button,
    Dialog,
    FieldErrors,
    FormActions,
    InlineGroup,
    Text,
} from "../../ui";
import type { useFighterEdit } from "./useFighterEdit";
import type { FighterActivityData } from "./Activity";

export type Mark = {
    name: string;
    threshold: string;
    href: string;
    requestKey: string;
    target: Record<string, string>;
};

type HistoryRow =
    FighterActivityData["actionHistory"][number]["results"][number];
type Save = {
    url: string;
    key: string;
    label: string;
    fields: Record<string, string>;
};
type Decision = Save & {
    title: string;
    detail: string;
    submit: string;
    returnFocusId?: string;
};
export type ActivityControls = {
    blocked: boolean;
    pending: string;
    recent: string;
    problem: (key: string) => string;
    review: () => void;
    hire: (card: NonNullable<FighterActivityData["hireTime"]>) => void;
    undo: (result: HistoryRow, name: string) => void;
};

function hireTimeSummary(name: string, remaining: number) {
    if (remaining < 0)
        return `${name} has overspent by ${-remaining} TP. Completing the action keeps that spending on record.`;
    if (remaining === 0)
        return `${name} has no unspent hire-time Trade Points.`;
    const amount =
        remaining === 1
            ? "1 unspent Trade Point"
            : remaining + " unspent Trade Points";
    return `${name} has ${amount}. You can reopen this action to spend the remaining points.`;
}

export function useActivityChanges(
    editor: ReturnType<typeof useFighterEdit>,
    blocked: boolean,
) {
    const { page, failed, errors, pending } = editor;
    const { activity } = page;
    const [decision, setDecision] = useState<Decision>();
    const [recent, setRecent] = useState("");

    function problem(key: string) {
        return failed === "activity:" + key ? (errors.__all__?.[0] ?? "") : "";
    }

    async function save({ url, key, fields, label }: Save) {
        if (blocked) return;
        const result = await editor.run({
            url,
            label,
            body: new URLSearchParams({
                ...fields,
                gang_id: activity.gangId,
                request_key: key,
                surface: "fighter-edit",
            }),
            key,
            pending: "activity:" + key,
        });
        if (result.kind === "rejected") return;
        setDecision(undefined);
        if (result.kind === "saved") {
            const current = await editor.readCurrent();
            if (!current) return;
            const personal = url !== activity.commandHref;
            if (!personal) setRecent(result.recordId ?? "");
            requestAnimationFrame(() => {
                const target =
                    (personal
                        ? document.getElementById("n26-hire-time")
                        : document.getElementById("n26-recent-activity")) ??
                    document.getElementById("n26-action-panels") ??
                    document.getElementById("actions");
                target?.focus({ preventScroll: true });
                target?.scrollIntoView?.({ block: "nearest" });
            });
        }
    }

    function mark(item: Mark, returnFocusId?: string) {
        if (blocked) return;
        const source = item.threshold ? " earned at " + item.threshold : "";
        const progress =
            item.target.target_kind === "flow"
                ? " This closes the current flow."
                : "";
        setDecision({
            key: item.requestKey,
            url: activity.commandHref,
            label: item.name,
            title: "Mark " + item.name + " as applied?",
            detail:
                "This records the use" +
                source +
                " for " +
                page.name +
                "." +
                progress +
                " Make any changes to the model yourself. You can undo this from Action history.",
            submit: "Mark as applied",
            fields: item.target,
            returnFocusId,
        });
    }

    const controls: ActivityControls = {
        blocked,
        pending,
        recent,
        problem,
        review: () => void editor.readCurrent(),
        hire(card) {
            if (blocked) return;
            const change = {
                url: card.url,
                key: card.requestKey,
                label: card.title,
                fields: {
                    act: card.act,
                    activity: card.activityId,
                    revision: card.revision,
                },
            };
            if (card.act !== "finish") {
                void save(change);
                return;
            }
            setDecision({
                ...change,
                title: "Complete hire-time spending?",
                detail: hireTimeSummary(page.name, card.remaining),
                submit: "Complete action",
            });
        },
        undo(result, name) {
            void save({
                key: result.commandKey,
                url: activity.commandHref,
                label: name,
                fields: {
                    target_kind: "flow",
                    target_id: result.id,
                    target_step: "reopen",
                    revision: String(result.revision),
                },
            });
        },
    };

    return {
        controls,
        mark,
        dialog: decision && (
            <ActivityDecision
                decision={decision}
                pending={
                    pending === "activity:" + decision.key || !!editor.loading
                }
                blocked={blocked}
                problem={problem(decision.key)}
                onSubmit={() => void save(decision)}
                onDismiss={() => setDecision(undefined)}
                onReview={async () => {
                    await editor.readCurrent();
                    setDecision(undefined);
                }}
            />
        ),
    };
}

function ActivityDecision({
    decision,
    pending,
    blocked,
    problem,
    onDismiss,
    onSubmit,
    onReview,
}: {
    decision: Decision;
    pending: boolean;
    blocked: boolean;
    problem: string;
    onDismiss: () => void;
    onSubmit: () => void;
    onReview: () => void;
}) {
    const submit = useRef<HTMLButtonElement>(null);
    useEffect(() => {
        if (problem && !blocked) submit.current?.focus();
    }, [problem, blocked]);
    return (
        <Dialog
            title={problem ? `Check ${decision.label}` : decision.title}
            returnFocusId={decision.returnFocusId}
            pending={pending}
            onDismiss={onDismiss}
            onSubmit={(event) => {
                event.preventDefault();
                if (!blocked) (problem ? onReview : onSubmit)();
            }}
            footer={
                <FormActions className="border-t border-box-border pt-5">
                    {problem && <FieldErrors errors={[problem]} />}
                    <InlineGroup variant="roomy">
                        <Button
                            type="button"
                            disabled={pending}
                            onClick={onDismiss}
                        >
                            Cancel
                        </Button>
                        <Button
                            ref={submit}
                            type="submit"
                            variant="primary"
                            busy={pending}
                            disabled={blocked}
                        >
                            {problem ? "Refresh actions" : decision.submit}
                        </Button>
                    </InlineGroup>
                </FormActions>
            }
        >
            {!problem && <Text variant="body">{decision.detail}</Text>}
        </Dialog>
    );
}

export function UndoApplied({
    controls,
    name,
    result,
}: {
    controls: ActivityControls;
    name: string;
    result: HistoryRow;
}) {
    const error = controls.problem(result.commandKey);
    return (
        <div className="mt-0.5">
            <Button
                type="button"
                variant="ghost"
                size="xs"
                busy={controls.pending === "activity:" + result.commandKey}
                disabled={controls.blocked}
                onClick={
                    error ? controls.review : () => controls.undo(result, name)
                }
                aria-label={
                    error
                        ? undefined
                        : `Undo marking ${name} as applied by hand`
                }
            >
                {error ? "Refresh actions" : "Undo"}
            </Button>
            {error && <FieldErrors errors={[error]} />}
        </div>
    );
}
