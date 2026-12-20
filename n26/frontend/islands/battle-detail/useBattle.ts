import {
    useEffect,
    useEffectEvent,
    useLayoutEffect,
    useRef,
    useState,
} from "react";
import { fieldErrors } from "../../http/command";
import {
    showSuccessToast,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { currentPage, taskHref, type Action, type BattlePage } from "./battle";

function address(href: string, push = false) {
    const state = { ...history.state, htmx: false };
    // Scenario choices belong to the battle underneath either dialog.
    const url = new URL(href, location.href);
    url.search = location.search;
    if (push) history.pushState({ ...state, battleDialog: true }, "", url);
    else history.replaceState(state, "", url);
}

export function useBattle(
    initial: BattlePage,
    onReview: (latest: BattlePage) => void,
    onEdit?: (page: BattlePage, pop: boolean) => void,
    loading = false,
) {
    const [page, setPage] = useState(initial);
    const [latest, setLatest] = useState<BattlePage | null>(null);
    const [reportPending, setReportPending] = useState(false);
    const [focus, setFocus] = useState("");
    const processing = useRef(false);
    const afterSave = useRef<(() => void) | undefined>(undefined);
    const outcome = initial.outcome;
    const form = useWorkflowForm({
        values: {
            action: initial.task as Action,
            request_key: initial.requestKey,
            result: outcome?.result.value ?? "",
            revision:
                initial.task === "outcome" && outcome
                    ? outcome.revision
                    : initial.revision,
        },
        errors: outcome
            ? {
                  __all__: outcome.errors,
                  result: outcome.result.errors,
                  winners: outcome.winners.errors,
              }
            : {},
        recoveryKey: page.recoveryKey,
        csrfToken: page.csrfToken,
        commandHref: page.href,
        onPending(value) {
            processing.current = value;
            // Recording the first outcome can make its direct address unavailable.
            if (value && location.pathname !== page.href) address(page.href);
        },
        interpret(status, data): WorkflowResult | null {
            const next = data.page;
            const action = submitted.current;
            if (
                data.requestKey !== form.values.request_key ||
                !currentPage(next, page) ||
                next.requestKey === form.values.request_key
            )
                return null;
            if (
                (status === 409 || status === 422) &&
                fieldErrors(data.errors) &&
                Object.values(data.errors).some((group) => group.length)
            ) {
                if (
                    data.recorded !== true &&
                    (form.uncertain || status !== 409)
                )
                    return null;
                if (
                    status === 409 ||
                    form.uncertain ||
                    next.revision !== page.revision
                ) {
                    setLatest(next);
                    return { kind: "conflict", errors: data.errors };
                }
                form.setValues({
                    ...form.values,
                    request_key: next.requestKey,
                });
                const href = taskHref(page, action);
                if (location.pathname !== href) address(href);
                return { kind: "invalid", errors: data.errors };
            }
            if (
                status !== 200 ||
                data.recorded !== true ||
                typeof data.notice !== "string" ||
                typeof data.version !== "number" ||
                data.version > next.revision
            )
                return null;
            afterSave.current?.();
            afterSave.current = undefined;
            setPage(next);
            setTask("");
            setWinners([]);
            form.setValues({
                action: "",
                request_key: next.requestKey,
                result: "",
                revision: String(next.revision),
            });
            if (action === "archive" || action === "outcome") closeAddress();
            setFocus(action);
            showSuccessToast(
                data.version === next.revision
                    ? data.notice
                    : "Saved. The battle has changed again since then.",
            );
            return { kind: "updated" };
        },
    });
    const [action, setTask] = useState<Action>(
        () => form.values.action as Action,
    );
    const [winners, setWinners] = useState(
        () =>
            form.recoveredSubmission?.body.getAll("winners") ??
            outcome?.winners.options
                .filter((o) => o.checked)
                .map((o) => o.value) ??
            [],
    );
    const submitted = useRef(action);
    const dialog =
        (action === "outcome" && page.outcome) ||
        (action === "archive" && page.archiveHref);
    const disabled = form.frozen || reportPending || loading;
    useEffect(() => {
        if (!focus) return;
        const id =
            focus === "archive"
                ? "battle-restore"
                : focus === "restore"
                  ? "battle-edit"
                  : `battle-${focus}`;
        document.getElementById(id)?.focus();
        setFocus("");
    }, [focus]);

    function closeAddress() {
        if (history.state?.battleDialog) {
            address(page.href);
            history.back();
        } else if (location.pathname !== page.href) address(page.href);
    }
    function open(next: "outcome" | "archive") {
        if (disabled || processing.current) return;
        const href = taskHref(page, next);
        if (href === page.href) return;
        form.clearFeedback();
        address(href, true);
        setTask(next);
    }
    function dismiss() {
        if (disabled || processing.current) return;
        closeAddress();
        setTask("");
        form.clearFeedback();
        if (action === "outcome") {
            setWinners([]);
            form.setValues({
                ...form.values,
                result: "",
                revision: String(page.revision),
            });
        }
    }
    const pop = useEffectEvent(() => {
        if (loading) return;
        if (processing.current || disabled) {
            if (location.pathname !== page.href) address(page.href);
            return;
        }
        if (onEdit && location.pathname === page.editHref) {
            onEdit(page, true);
            return;
        }
        form.clearFeedback();
        if (location.pathname === page.outcome?.action) setTask("outcome");
        else if (location.pathname === page.archiveHref) setTask("archive");
        else {
            if (location.pathname !== page.href) address(page.href);
            setTask("");
        }
    });
    useLayoutEffect(() => {
        window.addEventListener("popstate", pop);
        return () => window.removeEventListener("popstate", pop);
    }, []);
    function send(
        next: Action,
        choices = new URLSearchParams(),
        done?: () => void,
    ) {
        if (
            form.pending ||
            reportPending ||
            processing.current ||
            form.conflicted ||
            !next
        )
            return;
        if (form.uncertain) {
            void form.submit(new URLSearchParams());
            return;
        }
        setTask(next);
        form.clearFeedback();
        submitted.current = next;
        afterSave.current = done;
        const body = new URLSearchParams(choices);
        body.set("action", next);
        body.set("request_key", form.values.request_key);
        body.set(
            "revision",
            next === "outcome" ? form.values.revision : String(page.revision),
        );
        body.set("result", next === "outcome" ? form.values.result : "");
        if (next === "outcome" && form.values.result === "winners")
            winners.forEach((id) => body.append("winners", id));
        const labels = new URLSearchParams();
        for (const option of page.outcome?.winners.options ?? []) {
            if (body.getAll("winners").includes(option.value))
                labels.append("winner", option.label);
        }
        void form.submit(body, labels);
    }
    function review() {
        if (!latest) return;
        form.review(() => {
            if (dialog) closeAddress();
            onReview(latest);
        });
    }
    return {
        action,
        dialog: !!dialog,
        page,
        form,
        disabled,
        latest,
        winners,
        setWinners,
        setReportPending,
        open,
        dismiss,
        send,
        review,
    };
}

export type BattleState = ReturnType<typeof useBattle>;
