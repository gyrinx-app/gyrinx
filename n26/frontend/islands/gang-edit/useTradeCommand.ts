import { useState } from "react";
import { fieldErrors } from "../../http/command";
import {
    showSuccessToast,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { cycleReturn, isTradeSettings, type TradeSettings } from "./trade";

export type Kind = "visit" | "founding";
export type TradeControl = {
    page: TradeSettings;
    blocked: boolean;
    busy: () => boolean;
    onPending: (value: boolean) => void;
    replace: (next: TradeSettings) => void;
};

export function useTradeCommand(
    { page, busy, onPending, replace }: TradeControl,
    kind: Kind,
) {
    const [latest, setLatest] = useState<TradeSettings | null>(null);
    const [resume, setResume] = useState("");
    const row = page[kind];
    const command = useWorkflowForm({
        values: {
            request_key: row.requestKey,
            revision: row.revision,
            act:
                kind === "founding"
                    ? page.founding.act
                    : row.activity
                      ? "finish"
                      : "start",
            activity: row.activity,
            brought: "",
        },
        errors: {},
        commandHref: row.href,
        csrfToken: page.csrfToken,
        recoveryKey: "n26:trade:" + page.viewer + ":" + row.href,
        onPending,
        interpret(status, data): WorkflowResult | null {
            if (data.requestKey !== command.values.request_key) return null;
            if (
                status === 200 &&
                data.nextUrl &&
                (kind === "founding" || command.values.act === "finish")
            ) {
                const nextUrl = cycleReturn(data.nextUrl, page.visit.href);
                return nextUrl ? { kind: "saved", nextUrl } : null;
            }
            const errors =
                fieldErrors(data.errors) &&
                Object.values(data.errors).some((list) => list.length)
                    ? data.errors
                    : null;
            if (status === 409 && data.code === "visit_ended" && errors) {
                const next = cycleReturn(data.nextUrl, page.visit.href);
                if (!next) return null;
                setResume(next);
                return { kind: "conflict", errors };
            }
            if (status === 422 && errors) {
                return {
                    kind: "invalid",
                    errors,
                    terminal: data.terminal === true,
                };
            }
            if (
                !isTradeSettings(
                    data.panel,
                    page.action,
                    page.viewer,
                    page.visit.href,
                ) ||
                data.panel[kind].href !== row.href ||
                data.panel[kind].requestKey === command.values.request_key
            )
                return null;
            if (status === 409 && data.code === "activity_conflict" && errors) {
                setLatest(data.panel);
                return { kind: "conflict", errors };
            }
            if (
                status !== 200 ||
                typeof data.message !== "string" ||
                typeof data.replay !== "boolean"
            )
                return null;
            replace(data.panel);
            showSuccessToast(data.message);
            return { kind: "updated" };
        },
    });

    function submit(checked: string[] = []) {
        if (busy()) return;
        const body = new URLSearchParams(command.values);
        const labels = new URLSearchParams();
        for (const id of checked) {
            // Typing a total replaces attendance. Keep the checks for correction.
            labels.append("selected", id);
            if (!command.values.brought.trim()) body.append("visiting", id);
        }
        void command.submit(body, labels);
    }
    return {
        command,
        submit,
        resume,
        latest,
        review: resume
            ? () => command.review(resume)
            : latest
              ? () => command.review(() => replace(latest))
              : undefined,
    };
}
